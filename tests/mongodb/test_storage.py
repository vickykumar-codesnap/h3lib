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


def test_auto_chunk_size():
    from h3lib.integrations.mongodb.storage import auto_chunk_size

    assert auto_chunk_size(100) == 500
    assert auto_chunk_size(3000) == 1000
    assert auto_chunk_size(20000) == 2000
    assert auto_chunk_size(100000) == 5000


class _FakeCollection:
    def __init__(self):
        self.insert_calls = []
        self.bulk_calls = []

    def insert_many(self, docs, ordered=False):
        self.insert_calls.append(len(docs))
        return type("R", (), {"inserted_count": len(docs)})()

    def bulk_write(self, ops, ordered=False):
        self.bulk_calls.append(len(ops))
        return type("R", (), {"upserted_count": len(ops)})()


def test_store_auto_chunk_and_parallel_prepare():
    pytest.importorskip("pymongo")  # upsert_many uses pymongo.UpdateOne
    from h3lib.integrations.mongodb.storage import H3DocumentStore

    fake = _FakeCollection()
    store = H3DocumentStore(fake, chunk_size=None, max_workers=2)
    docs = [{"_id": f"d{i}", "lat": SF[0] + i * 0.001, "lng": SF[1]} for i in range(1200)]
    store.insert_many(docs)
    # auto_chunk_size(1200) == 1000 -> two batches
    assert fake.insert_calls == [1000, 200]

    fake2 = _FakeCollection()
    store2 = H3DocumentStore(fake2, chunk_size=2, max_workers=2)
    store2.upsert_many([{"_id": f"x{i}", "lat": SF[0], "lng": SF[1]} for i in range(3)])
    assert fake2.bulk_calls == [2, 1]


def test_from_uri_accepts_pool_and_compression_options():
    pytest.importorskip("pymongo")
    from h3lib.integrations.mongodb import MongoH3

    client = MongoH3.from_uri(
        "mongodb://127.0.0.1:27017",
        "h3lib_opt_test",
        collection="c",
        compressors=["zlib"],
        max_pool_size=10,
        min_pool_size=1,
        max_idle_time_ms=60000,
        wait_queue_timeout_ms=5000,
        retry_writes=False,
    )
    try:
        assert client.config is not None
    finally:
        client.close()


def test_facade_exposes_find_iter():
    from h3lib.integrations.mongodb import MongoH3, MongoH3Async

    assert hasattr(MongoH3, "find_iter")
    assert hasattr(MongoH3Async, "find_iter")
