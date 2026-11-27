"""PostgreSQL H3 facade with the same shape as :class:`MongoH3`.

This is a thin, additive adapter over the existing
:class:`h3lib.store.postgres_store.PostgresStore`. It changes nothing in the
existing PostgreSQL implementation: it accepts an already-constructed store (or
a DSN to build one) and exposes the shared H3 core operations plus the store's
CRUD. Importing it never connects anywhere and never imports the MongoDB
integration.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from h3lib.integrations.mongodb import core, geometry


class PostgresH3:
    """H3 operations over a PostgreSQL store (PostGIS / h3-pg aware)."""

    def __init__(self, store: Any = None, *, dsn: str | None = None, **store_options: Any) -> None:
        if store is None:
            if dsn is None:
                raise ValueError("provide an existing store or a dsn to create one")
            from h3lib.store.postgres_store import PostgresStore

            store = PostgresStore(dsn, **store_options)
            self._owns_store = True
        else:
            self._owns_store = False
        self.store = store

    # -- shared H3 core -----------------------------------------------------
    def latlng_to_cell(self, lat: float, lng: float, resolution: int) -> str:
        return core.latlng_to_cell(lat, lng, resolution)

    def cell_to_latlng(self, cell: str) -> tuple[float, float]:
        return core.cell_to_latlng(cell)

    def cell_to_boundary(self, cell: str) -> list[tuple[float, float]]:
        return core.cell_to_boundary(cell)

    def cell_to_center(self, cell: str) -> tuple[float, float]:
        return core.cell_to_center(cell)

    def is_valid_cell(self, cell: str) -> bool:
        return core.is_valid_cell(cell)

    def get_resolution(self, cell: str) -> int:
        return core.get_resolution(cell)

    def cell_to_parent(self, cell: str, parent_res: int) -> str:
        return core.cell_to_parent(cell, parent_res)

    def cell_to_children(self, cell: str, child_res: int) -> list[str]:
        return core.cell_to_children(cell, child_res)

    def grid_disk(self, cell: str, k: int = 1) -> list[str]:
        return core.grid_disk(cell, k)

    def grid_ring(self, cell: str, k: int = 1) -> list[str]:
        return core.grid_ring(cell, k)

    def grid_distance(self, origin: str, target: str) -> int:
        return core.grid_distance(origin, target)

    def polygon_to_cells(
        self, geojson: Mapping[str, Any] | Sequence[Any], resolution: int
    ) -> list[str]:
        return geometry.polygon_to_cells(geojson, resolution)

    def cells_to_geojson(self, cells: Iterable[str]) -> dict[str, Any]:
        return geometry.cells_to_geojson(cells)

    # -- CRUD delegated to the existing store ------------------------------
    def put(self, cell: str, payload: Mapping[str, Any] | None = None) -> None:
        self.store.put(cell, payload)

    def get(self, cell: str) -> dict[str, Any] | None:
        return self.store.get(cell)

    def delete(self, cell: str) -> bool:
        return self.store.delete(cell)

    def query_disk(self, cell: str, k: int = 1) -> Any:
        return self.store.query_disk(cell, k)

    def close(self) -> None:
        if self._owns_store:
            self.store.close()
