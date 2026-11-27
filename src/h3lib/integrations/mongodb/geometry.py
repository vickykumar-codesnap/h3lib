"""GeoJSON and geometry helpers for the MongoDB H3 integration.

Bridges between GeoJSON (MongoDB's native geospatial representation) and H3.
Radius coverage is computed by generating a candidate grid disk and then keeping
only cells whose center lies within the requested radius (exact filtering after
candidate generation).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from typing import Any

from h3lib.integrations.mongodb import core
from h3lib.integrations.mongodb._deps import try_import_numpy

# Mean Earth radius used by h3's great-circle distance; reused here so the
# vectorized and scalar paths produce identical results.
_EARTH_R_KM = 6371.007180918475
# Below this candidate count the scalar loop is cheaper than array setup.
_NUMPY_THRESHOLD = 64


def cell_to_geojson(cell: str) -> dict[str, Any]:
    """Return a GeoJSON Polygon for a single H3 cell (exterior ring, closed)."""
    ring = core.cell_to_boundary(cell)
    # GeoJSON uses [lng, lat] and a closed ring.
    coords = [[lng, lat] for lat, lng in ring]
    if coords and coords[0] != coords[-1]:
        coords.append(coords[0])
    return {"type": "Polygon", "coordinates": [coords]}


def cell_to_center_geojson(cell: str) -> dict[str, Any]:
    """Return a GeoJSON Point at the cell center."""
    lat, lng = core.cell_to_latlng(cell)
    return {"type": "Point", "coordinates": [lng, lat]}


def cells_to_geojson(cells: Iterable[str]) -> dict[str, Any]:
    """Return a GeoJSON Polygon/MultiPolygon covering the given cells."""
    return core.cells_to_geojson(cells)


def polygon_to_cells(geojson: Mapping[str, Any] | Sequence[Any], resolution: int) -> list[str]:
    """Cover a Polygon/MultiPolygon (with holes, antimeridian) with H3 cells."""
    return core.polygon_to_cells(geojson, resolution)


@lru_cache(maxsize=256)
def _cells_in_radius_cached(
    lat: float, lng: float, radius_km: float, resolution: int, exact: bool
) -> tuple[str, ...]:
    center = core.latlng_to_cell(lat, lng, resolution)
    edge_km = core.edge_length(center, "km")
    if edge_km <= 0:
        k = 0
    else:
        k = int(radius_km / edge_km) + 1
    candidates = core.grid_disk(center, k)
    if not exact:
        return tuple(candidates)
    return tuple(_filter_within(candidates, lat, lng, radius_km))


def _filter_within(
    candidates: Sequence[str], lat: float, lng: float, radius_km: float
) -> list[str]:
    """Keep candidate cells whose center is within ``radius_km``.

    Uses NumPy to vectorize the great-circle distance when it is installed and the
    candidate set is large; otherwise falls back to the scalar H3 implementation.
    Both paths use the same Earth radius, so results are identical.
    """
    np = try_import_numpy()
    if np is not None and len(candidates) >= _NUMPY_THRESHOLD:
        centers = np.array([core.cell_to_latlng(c) for c in candidates], dtype=float)
        lat1 = math.radians(lat)
        lng1 = math.radians(lng)
        clat = np.radians(centers[:, 0])
        clng = np.radians(centers[:, 1])
        dlat = clat - lat1
        dlng = clng - lng1
        a = np.sin(dlat / 2.0) ** 2 + math.cos(lat1) * np.cos(clat) * np.sin(dlng / 2.0) ** 2
        dist = 2.0 * _EARTH_R_KM * np.arcsin(np.sqrt(a))
        return [c for c, keep in zip(candidates, dist <= radius_km, strict=False) if keep]

    kept: list[str] = []
    for cell in candidates:
        clat, clng = core.cell_to_latlng(cell)
        if core.great_circle_distance(lat, lng, clat, clng, "km") <= radius_km:
            kept.append(cell)
    return kept


def cells_in_radius(
    lat: float,
    lng: float,
    radius_km: float,
    resolution: int,
    *,
    exact: bool = True,
    use_cache: bool = True,
) -> list[str]:
    """Return H3 cells whose centers fall within ``radius_km`` of a point.

    A grid disk sized from the radius produces candidates; when ``exact`` is True
    the candidates are filtered by great-circle distance from the cell centers.

    Results are cached per ``(lat, lng, radius, resolution, exact)`` so repeated
    radius/heatmap queries reuse the computed coverage. Pass ``use_cache=False``
    to force recomputation.
    """
    if radius_km < 0:
        raise ValueError("radius_km must be >= 0")
    if use_cache:
        return list(_cells_in_radius_cached(lat, lng, radius_km, resolution, exact))
    return list(_cells_in_radius_cached.__wrapped__(lat, lng, radius_km, resolution, exact))
