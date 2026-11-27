"""MongoDB index creation and management for H3 fields.

H3 cell indexes are ordinary MongoDB B-tree indexes on the hex/integer cell
fields. They make ``{"h3.r9": cell}`` and ``{"h3.r9": {"$in": [...]}}`` lookups
fast, but they are *not* native H3 spatial indexes. MongoDB's only native
spatial index is ``2dsphere`` over GeoJSON. Use both together:

* H3 B-tree index  - exact cell / neighbor (``$in``) / multi-resolution lookups.
* 2dsphere index   - native ``$geoWithin`` / ``$near`` radius and polygon queries.

Trade-off: H3 B-tree queries are extremely selective for cell and grid-disk
lookups and compose with compound filters (category, time). 2dsphere handles
true proximity (``$near``) and arbitrary polygon containment natively but does
not understand H3 cells. Choose per query shape; this module can create either.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from h3lib.integrations.mongodb.storage import H3StorageConfig


class IndexManager:
    """Create and inspect indexes for H3-enabled collections."""

    def __init__(self, collection: Any, config: H3StorageConfig | None = None) -> None:
        self.collection = collection
        self.config = config or H3StorageConfig()

    def cell_index(self) -> str:
        """Single-field index on the whole H3 sub-document (all resolutions)."""
        return self.collection.create_index(f"{self.config.field}.r{self._first_res()}")

    def resolution_indexes(self) -> list[str]:
        """One single-field index per configured resolution (e.g. ``h3.r9``)."""
        names = []
        for res in self.config.resolutions:
            names.append(
                self.collection.create_index(f"{self.config.field}.r{res}", name=f"h3_r{res}")
            )
        return names

    def compound_index(self, extra_fields: Sequence[tuple[str, int]]) -> str:
        """Compound index: H3 resolution field first, then extra sort/filter fields.

        ``extra_fields`` is a sequence of ``(field, direction)`` (1 asc, -1 desc).
        Putting the H3 cell field first lets equality/``$in`` on the cell use the
        index prefix while the trailing fields satisfy category/time filters.
        """
        keys: list[tuple[str, int]] = [(f"{self.config.field}.r{self._first_res()}", 1)]
        keys.extend(extra_fields)
        return self.collection.create_index(keys)

    def filtered_index(self, resolution: int, extra_fields: Sequence[tuple[str, int]]) -> str:
        """Compound index at a specific resolution for filtered spatial queries.

        Example: ``filtered_index(9, [("category", 1), ("created_at", -1)])``
        creates ``{h3.r9: 1, category: 1, created_at: -1}`` so radius/cell queries
        that also filter by category/time are fully covered by the index.
        """
        keys: list[tuple[str, int]] = [(f"{self.config.field}.r{resolution}", 1)]
        keys.extend(extra_fields)
        return self.collection.create_index(keys)

    def geo_index(self) -> str:
        """Native ``2dsphere`` index on the GeoJSON location field."""
        return self.collection.create_index(
            [(self.config.location_field, "2dsphere")], name="loc_2dsphere"
        )

    def time_compound_index(self, time_field: str) -> str:
        """Compound index on H3 cell + time field for time-series spatial queries."""
        return self.collection.create_index(
            [(f"{self.config.field}.r{self._first_res()}", 1), (time_field, 1)],
            name=f"h3_{time_field}",
        )

    def ensure_default(
        self,
        *,
        geo: bool = True,
        time_field: str | None = None,
        extra_fields: Sequence[tuple[str, int]] | None = None,
    ) -> list[str]:
        """Create the recommended default index set. Returns created index names.

        When ``extra_fields`` is given, a compound ``(h3.rN, *extra_fields)``
        index is added for filtered spatial queries.
        """
        created = self.resolution_indexes()
        if geo:
            created.append(self.geo_index())
        if time_field:
            created.append(self.time_compound_index(time_field))
        if extra_fields:
            created.append(self.compound_index(extra_fields))
        return created

    def list_indexes(self) -> list[dict[str, Any]]:
        return list(self.collection.list_indexes())

    def _first_res(self) -> int:
        return self.config.resolutions[0]
