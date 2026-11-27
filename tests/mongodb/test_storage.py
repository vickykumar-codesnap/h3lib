"""Unit tests for H3 field generation and storage config (no server needed)."""

from __future__ import annotations

import h3
import pytest

from h3lib.integrations.mongodb import core
from h3lib.integrations.mongodb.errors import ResolutionError, SchemaError
from h3lib.integrations.mongodb.storage import (
    H3StorageConfig,
    apply_to_document,
    build_h3_fields,
    build_location,
)

SF = (37.7749, -122.4194)


def test_build_h3_fields_multiple_resolutions():
    cfg = H3StorageConfig(resolutions=(7, 9, 11))
    fields = build_h3_fields(*SF, cfg)
    assert set(fields) == {"r7", "r9", "r11"}
    assert core.get_resolution(fields["r9"]) == 9


def test_build_h3_fields_int_encoding_lossless():
    cfg = H3StorageConfig(resolutions=(9,), store_int=True)
    fields = build_h3_fields(*SF, cfg)
    assert isinstance(fields["r9"], int)
    assert h3.int_to_str(fields["r9"]) == core.latlng_to_cell(*SF, 9)


def test_build_location_is_geojson_point():
    loc = build_location(*SF)
    assert loc["type"] == "Point"
    lng, lat = loc["coordinates"]
    assert abs(lat - SF[0]) < 1e-9 and abs(lng - SF[1]) < 1e-9


def test_apply_to_document_with_explicit_coords():
    cfg = H3StorageConfig()
    doc = apply_to_document({"name": "A"}, cfg, lat=SF[0], lng=SF[1])
    assert doc["name"] == "A"
    assert "r9" in doc["h3"]
    assert doc["location"]["type"] == "Point"


def test_apply_to_document_from_fields():
    cfg = H3StorageConfig()
    doc = apply_to_document({"lat": SF[0], "lng": SF[1]}, cfg)
    assert "r9" in doc["h3"]


def test_apply_to_document_missing_coords_raises():
    cfg = H3StorageConfig()
    with pytest.raises(SchemaError):
        apply_to_document({"name": "no coords"}, cfg)


def test_invalid_resolution_in_config():
    with pytest.raises(ResolutionError):
        H3StorageConfig(resolutions=(99,))


def test_chunk_helper():
    from h3lib.integrations.mongodb.storage import _chunk

    batches = list(_chunk([1, 2, 3, 4, 5], 2))
    assert batches == [[1, 2], [3, 4], [5]]


def test_facade_exposes_find_iter():
    from h3lib.integrations.mongodb import MongoH3, MongoH3Async

    assert hasattr(MongoH3, "find_iter")
    assert hasattr(MongoH3Async, "find_iter")
