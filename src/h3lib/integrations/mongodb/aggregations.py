"""Reusable MongoDB aggregation pipeline builders for H3 analytics.

All builders return a list of native aggregation stages (plain dicts) and perform
no I/O, so the sync and async clients share them. They use only real MongoDB
operators - no fictional ``$h3*`` server operators are assumed. H3 cell math that
MongoDB cannot do server-side (e.g. cell centers for heatmaps) is applied by the
client after the pipeline returns.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from h3lib.integrations.mongodb.storage import H3StorageConfig


class AggregationBuilder:
    """Build aggregation pipelines grouped by stored H3 cell fields."""

    def __init__(self, config: H3StorageConfig | None = None) -> None:
        self.config = config or H3StorageConfig()

    def _field(self, res: int) -> str:
        return f"{self.config.field}.r{res}"

    def _match(self, match: Mapping[str, Any] | None) -> list[dict[str, Any]]:
        return [{"$match": dict(match)}] if match else []

    def group_by_cell(
        self,
        resolution: int,
        *,
        match: Mapping[str, Any] | None = None,
        extra_group: Mapping[str, Any] | None = None,
        sort: bool = True,
    ) -> list[dict[str, Any]]:
        """Count documents per H3 cell at ``resolution`` (optionally with accumulators)."""
        group: dict[str, Any] = {"_id": f"${self._field(resolution)}", "count": {"$sum": 1}}
        if extra_group:
            group.update(extra_group)
        pipeline = self._match(match)
        pipeline.append({"$group": group})
        if sort:
            pipeline.append({"$sort": {"count": -1, "_id": 1}})
        return pipeline

    def count_per_cell(
        self, resolution: int, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return self.group_by_cell(resolution, match=match)

    def sum_per_cell(
        self, resolution: int, field: str, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return self.group_by_cell(
            resolution, match=match, extra_group={"total": {"$sum": f"${field}"}}
        )

    def avg_per_cell(
        self, resolution: int, field: str, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        return self.group_by_cell(
            resolution, match=match, extra_group={"average": {"$avg": f"${field}"}}
        )

    def resolution_histogram(
        self, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Count how many documents carry an index at each resolution.

        Uses a single ``$facet`` so one round-trip returns per-resolution counts.
        """
        facet: dict[str, Any] = {}
        for res in self.config.resolutions:
            facet[f"r{res}"] = [
                {"$match": {self._field(res): {"$exists": True}}},
                {"$count": "count"},
            ]
        pipeline = self._match(match)
        pipeline.append({"$facet": facet})
        return pipeline

    def density(
        self, resolution: int, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Per-cell counts plus each cell's share of the matched total."""
        field = self._field(resolution)
        return [
            *self._match(match),
            {"$group": {"_id": f"${field}", "count": {"$sum": 1}}},
            {"$group": {"_id": None, "total": {"$sum": "$count"}, "cells": {"$push": "$$ROOT"}}},
            {"$unwind": "$cells"},
            {
                "$project": {
                    "_id": "$cells._id",
                    "count": "$cells.count",
                    "share": {"$divide": ["$cells.count", "$total"]},
                }
            },
            {"$sort": {"count": -1}},
        ]

    def heatmap(
        self, resolution: int, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Per-cell weight series; the client converts cell ids to center points."""
        return self.group_by_cell(resolution, match=match)

    def hierarchical(
        self, coarse_resolution: int, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Group documents by their coarse-resolution ancestor cell."""
        return self.group_by_cell(coarse_resolution, match=match)

    def time_series(
        self,
        resolution: int,
        time_field: str,
        *,
        match: Mapping[str, Any] | None = None,
        interval: str = "1 hour",
    ) -> list[dict[str, Any]]:
        """Group by H3 cell and a date bucket (default hourly)."""
        field = self._field(resolution)
        return [
            *self._match(match),
            {
                "$group": {
                    "_id": {
                        "cell": f"${field}",
                        "bucket": {
                            "$dateTrunc": {"date": f"${time_field}", "unit": _unit(interval)}
                        },
                    },
                    "count": {"$sum": 1},
                }
            },
            {"$sort": {"_id.bucket": 1}},
        ]

    def filter_by_cell(
        self, cells: Sequence[str], resolution: int, *, match: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Aggregate only over a set of H3 cells at ``resolution``."""
        from h3lib.integrations.mongodb.storage import _encode

        encoded = [_encode(c, self.config.store_int) for c in cells]
        cell_match: dict[str, Any] = {self._field(resolution): {"$in": encoded}}
        if match:
            cell_match = {"$and": [dict(match), cell_match]}
        return self._match(cell_match)


def _unit(interval: str) -> str:
    mapping = {
        "1 minute": "minute",
        "1 hour": "hour",
        "1 day": "day",
        "1 month": "month",
        "1 year": "year",
    }
    return mapping.get(interval, "hour")
