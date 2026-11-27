"""Shared H3 method surface for the thin SQL-store facades.

``PostgresH3``, ``MySQLH3``, and ``DuckDBH3`` are thin adapters over the existing
h3lib stores. They share this mixin so every facade exposes the same
database-independent H3 operations (sourced from the shared core) and only differ
in how they delegate CRUD to their store. This keeps the four integrations
(Postgres, MySQL, DuckDB, MongoDB) consistent without coupling them.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from h3lib.integrations.mongodb import core, geometry


class H3FacadeCore:
    """Database-independent H3 operations shared by the SQL-store facades."""

    def latlng_to_cell(self, lat: float, lng: float, resolution: int) -> str:
        return core.latlng_to_cell(lat, lng, resolution)

    def cell_to_latlng(self, cell: str) -> tuple[float, float]:
        return core.cell_to_latlng(cell)

    def cell_to_boundary(self, cell: str) -> list[tuple[float, float]]:
        return list(core.cell_to_boundary(cell))

    def cell_to_center(self, cell: str) -> tuple[float, float]:
        return core.cell_to_center(cell)

    def is_valid_cell(self, cell: str) -> bool:
        return core.is_valid_cell(cell)

    def get_resolution(self, cell: str) -> int:
        return core.get_resolution(cell)

    def cell_area(self, cell: str, unit: str = "km^2") -> float:
        return core.cell_area(cell, unit)

    def edge_length(self, cell: str, unit: str = "km") -> float:
        return core.edge_length(cell, unit)

    def cell_to_parent(self, cell: str, parent_res: int) -> str:
        return core.cell_to_parent(cell, parent_res)

    def cell_to_children(self, cell: str, child_res: int) -> list[str]:
        return list(core.cell_to_children(cell, child_res))

    def grid_disk(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_disk(cell, k))

    def grid_ring(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_ring(cell, k))

    def grid_distance(self, origin: str, target: str) -> int:
        return core.grid_distance(origin, target)

    def grid_path(self, origin: str, target: str) -> list[str]:
        return list(core.grid_path_cells(origin, target))

    def neighbors(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_disk(cell, k))

    def compact_cells(self, cells: Iterable[str]) -> list[str]:
        return core.compact_cells(cells)

    def uncompact_cells(self, cells: Iterable[str], resolution: int) -> list[str]:
        return core.uncompact_cells(cells, resolution)

    def polygon_to_cells(
        self, geojson: Mapping[str, Any] | Sequence[Any], resolution: int
    ) -> list[str]:
        return geometry.polygon_to_cells(geojson, resolution)

    def cells_to_geojson(self, cells: Iterable[str]) -> dict[str, Any]:
        return geometry.cells_to_geojson(cells)

    def cell_to_geojson(self, cell: str) -> dict[str, Any]:
        return geometry.cell_to_geojson(cell)

    def cells_in_radius(
        self,
        lat: float,
        lng: float,
        radius_km: float,
        resolution: int,
        *,
        exact: bool = True,
    ) -> list[str]:
        return geometry.cells_in_radius(lat, lng, radius_km, resolution, exact=exact)
