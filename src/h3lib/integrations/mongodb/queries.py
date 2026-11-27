"""MongoDB query builders for H3 spatial workflows.

Every method returns a plain MongoDB filter ``dict`` (no I/O), so the same
builders are reused unchanged by the synchronous and asynchronous clients. The
facade executes the filters against a collection.

H3 filters are ordinary indexed equality / ``$in`` filters on the stored cell
fields. Native radius/polygon options using ``2dsphere`` are offered alongside
the H3 coverage approach so callers can pick per query shape.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from typing import Any

from h3lib.integrations.mongodb import core, geometry
from h3lib.integrations.mongodb.storage import H3StorageConfig
from h3lib.integrations.mongodb.storage import _encode as _encode_cell


@lru_cache(maxsize=8192)
def _encode_list_cached(cells: tuple[str, ...], store_int: bool) -> tuple[str | int, ...]:
    """Encode a tuple of cells once and reuse it for repeated identical filters."""
    return tuple(_encode_cell(c, store_int) for c in cells)


class QueryBuilder:
    """Build MongoDB filters from H3 operations."""

    def __init__(self, config: H3StorageConfig | None = None) -> None:
        self.config = config or H3StorageConfig()

    def _field(self, res: int) -> str:
        return f"{self.config.field}.r{res}"

    def base(self) -> dict[str, Any]:
        return {}

    def in_cell(self, cell: str, resolution: int | None = None) -> dict[str, Any]:
        res = resolution if resolution is not None else core.get_resolution(cell)
        return {self._field(res): self._encode(cell)}

    def in_cells(self, cells: Iterable[str], resolution: int) -> dict[str, Any]:
        encoded = self._encode_list(core.validate_cell(c) for c in cells)
        return {self._field(resolution): {"$in": encoded}}

    def in_cells_chunked(self, cells: Iterable[str], resolution: int) -> list[dict[str, Any]]:
        """Split a large cell set into several ``$in`` filters (bounded BSON size)."""
        encoded = self._encode_list(core.validate_cell(c) for c in cells)
        size = self.config.max_in_cells
        return [
            {self._field(resolution): {"$in": encoded[i : i + size]}}
            for i in range(0, len(encoded), size)
        ]

    def neighbors(self, cell: str, k: int = 1, resolution: int | None = None) -> dict[str, Any]:
        res = resolution if resolution is not None else core.get_resolution(cell)
        disk = core.grid_disk(cell, k)
        return {self._field(res): {"$in": self._encode_list(disk)}}

    def by_parent(self, parent_cell: str, resolution: int) -> dict[str, Any]:
        """Documents whose cell at ``resolution`` is a descendant of ``parent_cell``."""
        core.validate_cell(parent_cell)
        core.validate_resolution(resolution)
        children = core.cell_to_children(parent_cell, resolution)
        return {self._field(resolution): {"$in": self._encode_list(children)}}

    def any_resolution(self, cells_by_res: Mapping[int, Iterable[str]]) -> dict[str, Any]:
        """Match documents on any of several resolution-specific cell sets ($or)."""
        clauses = [
            {self._field(res): {"$in": self._encode_list(cells)}}
            for res, cells in cells_by_res.items()
        ]
        if not clauses:
            return {}
        return {"$or": clauses} if len(clauses) > 1 else clauses[0]

    def radius_h3(
        self,
        lat: float,
        lng: float,
        radius_km: float,
        resolution: int,
        *,
        exact: bool = True,
    ) -> dict[str, Any]:
        """Radius filter via H3 coverage (cells whose center is within radius).

        When the coverage exceeds ``config.max_in_cells`` and ``config.auto_geo``
        is enabled, this automatically switches to the native ``2dsphere`` filter
        to avoid an oversized ``$in``.
        """
        cells = geometry.cells_in_radius(lat, lng, radius_km, resolution, exact=exact)
        if self.config.auto_geo and len(cells) > self.config.max_in_cells:
            return self.radius_geo(lat, lng, radius_km)
        return {self._field(resolution): {"$in": self._encode_list(cells)}}

    def radius_geo(self, lat: float, lng: float, radius_km: float) -> dict[str, Any]:
        """Native ``2dsphere`` radius filter using ``$geoWithin`` + ``$centerSphere``."""
        radius_rad = radius_km / 6378.1
        return {
            self.config.location_field: {
                "$geoWithin": {"$centerSphere": [[float(lng), float(lat)], radius_rad]}
            }
        }

    def polygon_h3(self, geojson: Mapping[str, Any], resolution: int) -> dict[str, Any]:
        cells = core.polygon_to_cells(dict(geojson), resolution)
        if self.config.auto_geo and len(cells) > self.config.max_in_cells:
            return self.polygon_geo(geojson)
        return {self._field(resolution): {"$in": self._encode_list(cells)}}

    def polygon_geo(self, geojson: Mapping[str, Any]) -> dict[str, Any]:
        return {self.config.location_field: {"$geoWithin": {"$geometry": dict(geojson)}}}

    def with_extra(
        self, filter_doc: Mapping[str, Any], extra: Mapping[str, Any] | None
    ) -> dict[str, Any]:
        """Merge an H3 filter with extra field filters (category, time range, ...)."""
        if not extra:
            return dict(filter_doc)
        merged = dict(filter_doc)
        for key, value in extra.items():
            if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
                merged[key] = {**merged[key], **value}
            else:
                merged[key] = value
        return merged

    def _encode(self, cell: str) -> str | int:
        # Cells passed here are assumed valid; user-supplied sets are validated by
        # the caller (in_cells/any_resolution) before encoding.
        return _encode_cell(cell, self.config.store_int)

    def _encode_list(self, cells: Iterable[str]) -> list[str | int]:
        """Encode a cell set, reusing a cached encoding for repeated filters."""
        return list(_encode_list_cached(tuple(cells), self.config.store_int))


def matches_resolution(
    filter_doc: Mapping[str, Any], resolution: int, config: H3StorageConfig
) -> bool:
    """True when a filter dict constrains the given resolution field."""
    return f"{config.field}.r{resolution}" in filter_doc


def first_resolution(config: H3StorageConfig) -> int:
    return config.resolutions[0]


def resolution_list(config: H3StorageConfig) -> Sequence[int]:
    return config.resolutions
