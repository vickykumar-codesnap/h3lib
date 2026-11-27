"""Unit tests for query and aggregation builders (no server needed)."""

from __future__ import annotations

from h3lib.integrations.mongodb import core
from h3lib.integrations.mongodb.aggregations import AggregationBuilder
from h3lib.integrations.mongodb.queries import QueryBuilder
from h3lib.integrations.mongodb.storage import H3StorageConfig

SF = (37.7749, -122.4194)


def test_in_cell_and_resolution():
    qb = QueryBuilder(H3StorageConfig())
    cell = core.latlng_to_cell(*SF, 9)
    assert qb.in_cell(cell) == {"h3.r9": cell}
    assert qb.in_cell(cell, 7) == {"h3.r7": cell}


def test_in_cells_and_neighbors():
    qb = QueryBuilder(H3StorageConfig())
    cell = core.latlng_to_cell(*SF, 9)
    disk = core.grid_disk(cell, 1)
    flt = qb.in_cells(disk, 9)
    assert flt["h3.r9"]["$in"] == list(disk)
    nflt = qb.neighbors(cell, 1)
    assert set(nflt["h3.r9"]["$in"]) == set(disk)


def test_by_parent_and_any_resolution():
    qb = QueryBuilder(H3StorageConfig())
    cell = core.latlng_to_cell(*SF, 9)
    parent = core.cell_to_parent(cell, 7)
    flt = qb.by_parent(parent, 9)
    assert "h3.r9" in flt and "$in" in flt["h3.r9"]
    anyf = qb.any_resolution({9: [cell]})
    assert anyf == {"h3.r9": {"$in": [cell]}}


def test_radius_filters_h3_and_geo():
    qb = QueryBuilder(H3StorageConfig())
    h3f = qb.radius_h3(*SF, 5, 9)
    assert "h3.r9" in h3f
    geof = qb.radius_geo(*SF, 5)
    assert "$geoWithin" in geof["location"]


def test_polygon_filters():
    qb = QueryBuilder(H3StorageConfig())
    poly = {
        "type": "Polygon",
        "coordinates": [[[77.0, 28.5], [77.2, 28.5], [77.2, 28.7], [77.0, 28.7], [77.0, 28.5]]],
    }
    assert "h3.r9" in qb.polygon_h3(poly, 9)
    assert "$geoWithin" in qb.polygon_geo(poly)["location"]


def test_with_extra_merges():
    qb = QueryBuilder(H3StorageConfig())
    cell = core.latlng_to_cell(*SF, 9)
    merged = qb.with_extra(qb.in_cell(cell), {"category": "cafe", "ts": {"$gte": 1}})
    assert merged["category"] == "cafe"
    assert merged["h3.r9"] == cell


def test_int_encoding_in_filters():
    cfg = H3StorageConfig(store_int=True)
    qb = QueryBuilder(cfg)
    cell = core.latlng_to_cell(*SF, 9)
    flt = qb.in_cell(cell)
    assert isinstance(flt["h3.r9"], int)


def test_count_and_group_pipelines():
    ab = AggregationBuilder(H3StorageConfig())
    p = ab.count_per_cell(9)
    assert p[0]["$group"]["_id"] == "$h3.r9"
    assert p[0]["$group"]["count"] == {"$sum": 1}
    s = ab.sum_per_cell(9, "amount")
    assert s[0]["$group"]["total"] == {"$sum": "$amount"}


def test_density_and_heatmap_and_histogram():
    ab = AggregationBuilder(H3StorageConfig())
    assert any("$group" in st for st in ab.density(9))
    assert ab.heatmap(9)[0]["$group"]["_id"] == "$h3.r9"
    hist = ab.resolution_histogram()
    assert "$facet" in hist[-1]
    assert set(hist[-1]["$facet"]) == {"r7", "r9", "r11"}


def test_time_series_and_hierarchical():
    ab = AggregationBuilder(H3StorageConfig())
    ts = ab.time_series(9, "ts", interval="1 day")
    assert "$dateTrunc" in ts[0]["$group"]["_id"]["bucket"]
    h = ab.hierarchical(7)
    assert h[0]["$group"]["_id"] == "$h3.r7"


def test_filter_by_cell_pipeline():
    ab = AggregationBuilder(H3StorageConfig())
    cell = core.latlng_to_cell(*SF, 9)
    p = ab.filter_by_cell([cell], 9, match={"category": "x"})
    assert "$match" in p[0]


BOX = {
    "type": "Polygon",
    "coordinates": [[[77.0, 28.5], [77.2, 28.5], [77.2, 28.7], [77.0, 28.7], [77.0, 28.5]]],
}


def test_auto_geo_switches_large_coverage():
    qb = QueryBuilder(H3StorageConfig(max_in_cells=1, auto_geo=True))
    rf = qb.radius_h3(*SF, 5, 9)
    assert "$geoWithin" in rf["location"]
    pf = qb.polygon_h3(BOX, 9)
    assert "$geoWithin" in pf["location"]


def test_auto_geo_disabled_keeps_in():
    qb = QueryBuilder(H3StorageConfig(max_in_cells=1, auto_geo=False))
    rf = qb.radius_h3(*SF, 5, 9)
    assert "h3.r9" in rf and "$in" in rf["h3.r9"]


def test_in_cells_chunked():
    qb = QueryBuilder(H3StorageConfig(max_in_cells=2))
    cell = core.latlng_to_cell(*SF, 9)
    parts = qb.in_cells_chunked([cell] * 5, 9)
    assert len(parts) == 3
    assert all("$in" in p["h3.r9"] for p in parts)


def test_encode_list_cached():
    from h3lib.integrations.mongodb.queries import _encode_list_cached

    _encode_list_cached.cache_clear()
    cells = (core.latlng_to_cell(*SF, 9),)
    a = _encode_list_cached(cells, False)
    b = _encode_list_cached(cells, False)
    assert a == b
    assert _encode_list_cached.cache_info().hits >= 1


def test_find_kw_hint_passthrough():
    from h3lib.integrations.mongodb.async_client import MongoH3Async
    from h3lib.integrations.mongodb.client import MongoH3

    assert MongoH3._find_kw({"hint": "h3_r9"})["hint"] == "h3_r9"
    assert MongoH3Async._kw({"hint": "h3_r9"})["hint"] == "h3_r9"
