"""Unit tests for GeoJSON / geometry helpers (no server needed)."""

from __future__ import annotations

from h3lib.integrations.mongodb import core, geometry

SF = (37.7749, -122.4194)

# A simple box polygon around San Francisco (GeoJSON lng/lat order).
BOX = {
    "type": "Polygon",
    "coordinates": [
        [
            [-122.5, 37.7],
            [-122.3, 37.7],
            [-122.3, 37.85],
            [-122.5, 37.85],
            [-122.5, 37.7],
        ]
    ],
}

# Polygon with a hole (donut).
DONUT = {
    "type": "Polygon",
    "coordinates": [
        [[-122.6, 37.6], [-122.2, 37.6], [-122.2, 37.9], [-122.6, 37.9], [-122.6, 37.6]],
        [[-122.45, 37.7], [-122.35, 37.7], [-122.35, 37.8], [-122.45, 37.8], [-122.45, 37.7]],
    ],
}

# MultiPolygon.
MULTI = {
    "type": "MultiPolygon",
    "coordinates": [
        [[[-122.5, 37.7], [-122.4, 37.7], [-122.4, 37.8], [-122.5, 37.8], [-122.5, 37.7]]],
        [[[-122.3, 37.7], [-122.2, 37.7], [-122.2, 37.8], [-122.3, 37.8], [-122.3, 37.7]]],
    ],
}


def test_cell_to_geojson_is_closed_polygon():
    cell = core.latlng_to_cell(*SF, 9)
    gj = geometry.cell_to_geojson(cell)
    assert gj["type"] == "Polygon"
    ring = gj["coordinates"][0]
    assert ring[0] == ring[-1]  # closed
    assert all(len(pt) == 2 for pt in ring)


def test_cell_center_geojson():
    cell = core.latlng_to_cell(*SF, 9)
    gj = geometry.cell_to_center_geojson(cell)
    assert gj["type"] == "Point"
    lng, lat = gj["coordinates"]
    assert abs(lat - SF[0]) < 1e-2 and abs(lng - SF[1]) < 1e-2


def test_polygon_coverage_box():
    cells = geometry.polygon_to_cells(BOX, 9)
    assert cells
    assert all(core.is_valid_cell(c) for c in cells)
    assert all(core.get_resolution(c) == 9 for c in cells)


def test_polygon_with_hole():
    cells = geometry.polygon_to_cells(DONUT, 9)
    assert cells
    assert all(core.is_valid_cell(c) for c in cells)


def test_multipolygon_coverage():
    cells = geometry.polygon_to_cells(MULTI, 8)
    assert cells
    assert all(core.is_valid_cell(c) for c in cells)


def test_cells_to_geojson_roundtrip():
    cell = core.latlng_to_cell(*SF, 9)
    gj = geometry.cells_to_geojson([cell])
    assert gj["type"] in ("Polygon", "MultiPolygon")
    covered = geometry.polygon_to_cells(gj, 9)
    assert cell in covered


def test_cells_in_radius_exact_and_candidates():
    exact = geometry.cells_in_radius(*SF, 3.0, 9, exact=True)
    approx = geometry.cells_in_radius(*SF, 3.0, 9, exact=False)
    assert set(exact).issubset(set(approx))
    center = core.latlng_to_cell(*SF, 9)
    assert center in exact
    # every exact cell center is within the radius
    for c in exact:
        lat, lng = core.cell_to_latlng(c)
        assert core.great_circle_distance(SF[0], SF[1], lat, lng, "km") <= 3.0 + 1e-6


def test_radius_cache_reuses_and_matches():
    from h3lib.integrations.mongodb import geometry

    geometry._cells_in_radius_cached.cache_clear()
    first = geometry.cells_in_radius(*SF, 3.0, 9, use_cache=True)
    second = geometry.cells_in_radius(*SF, 3.0, 9, use_cache=True)
    uncached = geometry.cells_in_radius(*SF, 3.0, 9, use_cache=False)
    assert first == second == uncached
    info = geometry._cells_in_radius_cached.cache_info()
    assert info.hits >= 1  # second call served from cache


def test_numpy_and_scalar_paths_match(monkeypatch):
    from h3lib.integrations.mongodb import geometry

    geometry._cells_in_radius_cached.cache_clear()
    monkeypatch.setattr(geometry, "_NUMPY_THRESHOLD", 0)  # force vectorized branch
    np_result = geometry.cells_in_radius(*SF, 3.0, 9, use_cache=False)
    monkeypatch.setattr(geometry, "try_import_numpy", lambda: None)  # force scalar
    scalar_result = geometry.cells_in_radius(*SF, 3.0, 9, use_cache=False)
    assert np_result == scalar_result
    center = core.latlng_to_cell(*SF, 9)
    assert center in np_result
