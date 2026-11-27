"""MongoDB integration tests against a real MongoDB instance.

Requires a running MongoDB (e.g. ``docker compose up -d mongo``) and pymongo.
Skips cleanly when the server or driver is unavailable. Uses an isolated
database/collection and cleans up afterwards.

Async tests require pymongo>=4.9 (AsyncMongoClient) and a reachable server.
"""

from __future__ import annotations

import os

import pytest

from h3lib import create_store  # noqa: F401 - ensures core import path works
from h3lib.integrations.mongodb import H3StorageConfig, MongoH3, MongoH3Async

pytestmark = pytest.mark.integration

MONGO_URI = os.getenv("H3LIB_MONGO_URI", "mongodb://127.0.0.1:27017/?directConnection=true")
DB = "h3lib_mongo_it"
COLL = "places"

SF = (37.7749, -122.4194)


def _mongo_available() -> bool:
    pymongo = pytest.importorskip("pymongo")
    try:
        client = pymongo.MongoClient(MONGO_URI, serverSelectionTimeoutMS=800)
        client.admin.command("ping")
        client.close()
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def h3():
    if not _mongo_available():
        pytest.skip(f"MongoDB not reachable at {MONGO_URI}")
    client = MongoH3.from_uri(MONGO_URI, DB, collection=COLL)
    client.database[COLL].drop()
    yield client
    client.database[COLL].drop()
    client.close()


def test_crud_with_h3_fields(h3):
    cfg = h3.config
    res = cfg.resolutions[0]
    doc_id = h3.insert_one({"name": "A"}, lat=SF[0], lng=SF[1]).inserted_id
    doc = h3.database[COLL].find_one({"_id": doc_id})
    assert doc["h3"][f"r{res}"] == h3.latlng_to_cell(*SF, res)
    assert doc["location"]["type"] == "Point"

    cell = h3.latlng_to_cell(*SF, res)
    assert h3.find_in_cell(cell) and h3.find_in_cell(cell)[0]["name"] == "A"

    h3.collection(COLL).delete_many({})


def test_find_nearby_and_polygon(h3):
    res = h3.config.resolutions[0]
    h3.insert_one({"name": "near"}, collection=COLL, lat=SF[0], lng=SF[1])
    h3.insert_one({"name": "far"}, collection=COLL, lat=SF[0] + 5, lng=SF[1] + 5)
    near = h3.find_nearby(SF[0], SF[1], 2.0, res)
    assert any(d["name"] == "near" for d in near)
    assert all(d["name"] != "far" for d in near)
    h3.collection(COLL).delete_many({})


def test_bulk_upsert_and_aggregate(h3):
    res = h3.config.resolutions[0]
    docs = [
        {"_id": f"p{i}", "lat": SF[0] + i * 0.01, "lng": SF[1], "category": "x", "amount": i}
        for i in range(5)
    ]
    h3.upsert_many(docs, collection=COLL)
    assert h3.database[COLL].count_documents({}) == 5
    by_cell = h3.aggregate_by_cell(res, collection=COLL)
    assert sum(row["count"] for row in by_cell) == 5
    summed = h3.sum_per_cell(res, "amount", collection=COLL)
    assert sum(row["total"] for row in summed) == sum(range(5))
    heat = h3.heatmap(res, collection=COLL)
    assert heat and all("lat" in row and "weight" in row for row in heat)
    h3.collection(COLL).delete_many({})


def test_indexes_created(h3):
    names = h3.create_indexes(collection=COLL, geo=True)
    assert names
    existing = {ix["name"] for ix in h3.index_manager(COLL).list_indexes()}
    assert any("r" in n for n in existing)


def test_find_nearest_explain_filtered_index():
    if not _mongo_available():
        pytest.skip(f"MongoDB not reachable at {MONGO_URI}")
    client = MongoH3.from_uri(MONGO_URI, DB, collection=COLL + "_near")
    try:
        client.collection().drop()
        client.create_indexes(geo=True)
        client.create_filtered_index(9, [("category", 1)])
        client.insert_one({"name": "near", "category": "x"}, lat=SF[0], lng=SF[1])
        client.insert_one({"name": "far", "category": "y"}, lat=SF[0] + 5, lng=SF[1] + 5)
        near = client.find_nearest(SF[0], SF[1], limit=3)
        assert any(d["name"] == "near" for d in near)
        plan = client.explain({f"{client.config.field}.r9": {"$exists": True}})
        assert "queryPlanner" in plan or "executionStats" in plan
    finally:
        client.collection().drop()
        client.close()


def test_auto_geo_and_chunked_cells():
    if not _mongo_available():
        pytest.skip(f"MongoDB not reachable at {MONGO_URI}")
    cfg = H3StorageConfig(resolutions=(9,), max_in_cells=1, auto_geo=True)
    client = MongoH3.from_uri(MONGO_URI, DB, collection=COLL + "_chunk", config=cfg)
    try:
        client.collection().drop()
        client.create_indexes(geo=True)
        cells = []
        for i in range(3):
            lat = SF[0] + i * 0.005
            lng = SF[1]
            client.insert_one({"name": f"p{i}"}, lat=lat, lng=lng)
            cells.append(client.latlng_to_cell(lat, lng, 9))
        # auto_geo: huge coverage switches to 2dsphere but still returns the point
        near = client.find_nearby(SF[0], SF[1], 1.0, 9)
        assert any(d["name"] == "p0" for d in near)
        # chunked $in: 3 cells with max_in_cells=1 -> 3 chunk queries, all merged
        found = client.find_in_cells(cells, 9)
        assert len(found) == 3
    finally:
        client.collection().drop()
        client.close()


def test_async_crud():
    import asyncio

    if not _mongo_available():
        pytest.skip(f"MongoDB not reachable at {MONGO_URI}")

    async def run():
        client = MongoH3Async.from_uri(MONGO_URI, DB, collection=COLL + "_async", chunk_size=2)
        try:
            await client.database[COLL + "_async"].drop()
            # chunk_size=2 -> 3 docs exercise the parallel chunked insert path
            await client.insert_many(
                [
                    {"name": "A", "lat": SF[0], "lng": SF[1]},
                    {"name": "B", "lat": SF[0] + 0.01, "lng": SF[1]},
                    {"name": "C", "lat": SF[0] + 0.02, "lng": SF[1]},
                ]
            )
            res = client.config.resolutions[0]
            cell = client.latlng_to_cell(*SF, res)
            found = await client.find_in_cell(cell)
            assert any(d["name"] == "A" for d in found)
            all_docs = await client.find_in_cells(
                [client.latlng_to_cell(SF[0] + i * 0.01, SF[1], res) for i in range(3)],
                res,
            )
            assert len(all_docs) == 3  # chunked parallel find merges all
            await client.database[COLL + "_async"].drop()
        finally:
            await client.close()

    asyncio.run(run())
