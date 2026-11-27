"""Distance and proximity operations built on the H3 core.

These are database-independent helpers; the MongoDB client applies them to
candidate cells before/after querying so exact distance filtering happens in
Python without loading whole collections.
"""

from __future__ import annotations

from collections.abc import Iterable

from h3lib.integrations.mongodb import core, geometry


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    return core.great_circle_distance(lat1, lng1, lat2, lng2, "km")


def cell_distance_km(cell_a: str, cell_b: str) -> float:
    return core.cell_center_distance(cell_a, cell_b, "km")


def cells_within_radius(
    lat: float,
    lng: float,
    radius_km: float,
    resolution: int,
    *,
    exact: bool = True,
) -> list[str]:
    return geometry.cells_in_radius(lat, lng, radius_km, resolution, exact=exact)


def sorted_by_distance(cells: Iterable[str], lat: float, lng: float) -> list[tuple[str, float]]:
    """Return ``(cell, distance_km)`` sorted nearest-first."""
    measured = []
    for cell in cells:
        clat, clng = core.cell_to_latlng(cell)
        measured.append((cell, core.great_circle_distance(lat, lng, clat, clng, "km")))
    measured.sort(key=lambda item: item[1])
    return measured


def grid_disk_with_distance(cell: str, k: int) -> list[tuple[str, int]]:
    """Return ``(cell, grid_distance)`` for the disk around ``cell``."""
    return [(c, core.grid_distance(cell, c)) for c in core.grid_disk(cell, k)]
