"""Database-independent H3 core operations.

This module wraps the official Uber ``h3`` library (the shared H3 core used by
every h3lib integration). It contains no MongoDB or PostgreSQL code, so both
integrations reuse exactly the same algorithms without coupling to each other.

All functions validate inputs and raise the integration's typed errors instead of
leaking low-level ``h3`` exceptions.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from functools import lru_cache
from typing import Any

import h3

from h3lib.integrations.mongodb.errors import (
    InvalidCoordinateError,
    InvalidH3IndexError,
    ResolutionError,
)

MIN_RESOLUTION = 0
MAX_RESOLUTION = 15


def validate_resolution(resolution: int) -> int:
    if not isinstance(resolution, int) or isinstance(resolution, bool):
        raise ResolutionError(f"resolution must be an int, got {resolution!r}")
    if resolution < MIN_RESOLUTION or resolution > MAX_RESOLUTION:
        raise ResolutionError(
            f"resolution must be between {MIN_RESOLUTION} and {MAX_RESOLUTION}, got {resolution}"
        )
    return resolution


def validate_latlng(lat: float, lng: float) -> tuple[float, float]:
    try:
        lat_f = float(lat)
        lng_f = float(lng)
    except (TypeError, ValueError) as exc:
        raise InvalidCoordinateError(f"lat/lng must be numeric, got {(lat, lng)!r}") from exc
    if not (-90.0 <= lat_f <= 90.0):
        raise InvalidCoordinateError(f"latitude out of range [-90, 90]: {lat_f}")
    if not (-180.0 <= lng_f <= 180.0):
        raise InvalidCoordinateError(f"longitude out of range [-180, 180]: {lng_f}")
    return lat_f, lng_f


def validate_cell(cell: str) -> str:
    if not isinstance(cell, str) or not cell:
        raise InvalidH3IndexError(f"H3 index must be a non-empty string, got {cell!r}")
    try:
        valid = h3.is_valid_cell(cell)
    except Exception as exc:  # noqa: BLE001 - normalize any h3 parse failure
        raise InvalidH3IndexError(f"Invalid H3 index: {cell!r}") from exc
    if not valid:
        raise InvalidH3IndexError(f"Invalid H3 index: {cell!r}")
    return cell


def is_valid_cell(cell: str) -> bool:
    try:
        return bool(h3.is_valid_cell(cell))
    except Exception:  # noqa: BLE001 - invalid input is simply "not valid"
        return False


def latlng_to_cell(lat: float, lng: float, resolution: int) -> str:
    lat_f, lng_f = validate_latlng(lat, lng)
    validate_resolution(resolution)
    return str(h3.latlng_to_cell(lat_f, lng_f, resolution))


@lru_cache(maxsize=8192)
def cell_to_latlng(cell: str) -> tuple[float, float]:
    validate_cell(cell)
    lat, lng = h3.cell_to_latlng(cell)
    return float(lat), float(lng)


@lru_cache(maxsize=4096)
def _cell_to_boundary_cached(cell: str) -> tuple[tuple[float, float], ...]:
    validate_cell(cell)
    return tuple((float(lat), float(lng)) for lat, lng in h3.cell_to_boundary(cell))


def cell_to_boundary(cell: str) -> tuple[tuple[float, float], ...]:
    """Return the cell boundary vertices (cached; immutable tuple)."""
    return _cell_to_boundary_cached(cell)


def cell_to_center(cell: str) -> tuple[float, float]:
    """Alias of :func:`cell_to_latlng` (the cell center)."""
    return cell_to_latlng(cell)


@lru_cache(maxsize=8192)
def get_resolution(cell: str) -> int:
    validate_cell(cell)
    return int(h3.get_resolution(cell))


@lru_cache(maxsize=4096)
def cell_area(cell: str, unit: str = "km^2") -> float:
    validate_cell(cell)
    return float(h3.cell_area(cell, unit))


@lru_cache(maxsize=64)
def _avg_edge_length(resolution: int, unit: str) -> float:
    return float(h3.average_hexagon_edge_length(resolution, unit))


def edge_length(cell: str, unit: str = "km") -> float:
    """Mean edge length for the cell's resolution (H3 cells are not directed edges).

    Cached per ``(resolution, unit)`` because the value is constant for a
    resolution; this avoids recomputing it on every radius/coverage call.
    """
    validate_cell(cell)
    res = int(h3.get_resolution(cell))
    return _avg_edge_length(res, unit)


@lru_cache(maxsize=4096)
def cell_to_parent(cell: str, parent_res: int) -> str:
    validate_cell(cell)
    validate_resolution(parent_res)
    return str(h3.cell_to_parent(cell, parent_res))


@lru_cache(maxsize=2048)
def _cell_to_children_cached(cell: str, child_res: int) -> tuple[str, ...]:
    validate_cell(cell)
    validate_resolution(child_res)
    return tuple(str(c) for c in h3.cell_to_children(cell, child_res))


def cell_to_children(cell: str, child_res: int) -> tuple[str, ...]:
    return _cell_to_children_cached(cell, child_res)


@lru_cache(maxsize=4096)
def cell_to_center_child(cell: str, child_res: int) -> str:
    validate_cell(cell)
    validate_resolution(child_res)
    return str(h3.cell_to_center_child(cell, child_res))


@lru_cache(maxsize=2048)
def _grid_disk_cached(cell: str, k: int) -> tuple[str, ...]:
    validate_cell(cell)
    if k < 0:
        raise ResolutionError(f"grid disk radius k must be >= 0, got {k}")
    return tuple(str(c) for c in h3.grid_disk(cell, int(k)))


def grid_disk(cell: str, k: int) -> tuple[str, ...]:
    return _grid_disk_cached(cell, k)


@lru_cache(maxsize=2048)
def _grid_ring_cached(cell: str, k: int) -> tuple[str, ...]:
    validate_cell(cell)
    if k < 0:
        raise ResolutionError(f"grid ring radius k must be >= 0, got {k}")
    return tuple(str(c) for c in h3.grid_ring(cell, int(k)))


def grid_ring(cell: str, k: int) -> tuple[str, ...]:
    return _grid_ring_cached(cell, k)


def grid_distance(origin: str, target: str) -> int:
    validate_cell(origin)
    validate_cell(target)
    return int(h3.grid_distance(origin, target))


@lru_cache(maxsize=2048)
def _grid_path_cached(origin: str, target: str) -> tuple[str, ...]:
    validate_cell(origin)
    validate_cell(target)
    return tuple(str(c) for c in h3.grid_path_cells(origin, target))


def grid_path_cells(origin: str, target: str) -> tuple[str, ...]:
    return _grid_path_cached(origin, target)


def are_neighbor_cells(a: str, b: str) -> bool:
    validate_cell(a)
    validate_cell(b)
    return bool(h3.are_neighbor_cells(a, b))


def compact_cells(cells: Iterable[str]) -> list[str]:
    validated = [validate_cell(c) for c in cells]
    if not validated:
        return []
    return [str(c) for c in h3.compact_cells(validated)]


def uncompact_cells(cells: Iterable[str], resolution: int) -> list[str]:
    validate_resolution(resolution)
    validated = [validate_cell(c) for c in cells]
    if not validated:
        return []
    return [str(c) for c in h3.uncompact_cells(validated, resolution)]


def great_circle_distance(
    lat1: float, lng1: float, lat2: float, lng2: float, unit: str = "km"
) -> float:
    """Distance between two points using the H3 great-circle implementation."""
    a = validate_latlng(lat1, lng1)
    b = validate_latlng(lat2, lng2)
    return float(h3.great_circle_distance(a, b, unit))


def cell_center_distance(cell_a: str, cell_b: str, unit: str = "km") -> float:
    """Distance between the centers of two cells."""
    lat1, lng1 = cell_to_latlng(cell_a)
    lat2, lng2 = cell_to_latlng(cell_b)
    return great_circle_distance(lat1, lng1, lat2, lng2, unit)


def resolution_range() -> range:
    return range(MIN_RESOLUTION, MAX_RESOLUTION + 1)


def polygon_to_cells(geojson: Mapping[str, Any] | Sequence[Any], resolution: int) -> list[str]:
    """Cover a GeoJSON Polygon/MultiPolygon (or ring list) with H3 cells.

    Supports Polygon and MultiPolygon, holes, and antimeridian-crossing rings via
    the official ``h3.geo_to_h3shape`` path.
    """
    validate_resolution(resolution)
    shape = _to_h3shape(geojson)
    return [str(c) for c in h3.h3shape_to_cells(shape, resolution)]


def cells_to_geojson(cells: Iterable[str]) -> dict[str, Any]:
    """Return a GeoJSON Polygon/MultiPolygon covering the given cells."""
    validated = [validate_cell(c) for c in cells]
    if not validated:
        return {"type": "Polygon", "coordinates": []}
    return h3.cells_to_geo(validated)


def _to_h3shape(geojson: Mapping[str, Any] | Sequence[Any]) -> Any:
    """Normalize supported geometry inputs into an ``h3`` shape object."""
    if isinstance(geojson, Mapping):
        return h3.geo_to_h3shape(dict(geojson))
    # Sequence of (lat, lng) rings -> LatLngPoly (outer ring only).
    coords = [(float(lat), float(lng)) for lat, lng in geojson]
    if coords and coords[0] != coords[-1]:
        coords.append(coords[0])
    return h3.LatLngPoly(coords)
