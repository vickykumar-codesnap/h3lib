# MongoDB H3 Integration

h3lib ships a **client-side H3 geospatial layer for MongoDB**, comparable in
capability to `pg-h3` (PostgreSQL) and the DuckDB H3 extension. It is built on the
official Uber `h3` library and works with ordinary MongoDB collections, indexes,
queries, and aggregation — no server fork and no fictional aggregation operators.

The MongoDB integration is completely independent of the PostgreSQL integration.
Installing or importing one never pulls in or connects to the other.

## Install

```bash
pip install "h3lib[mongodb]"      # core + pymongo
pip install "h3lib[postgres]"     # PostgreSQL integration (independent)
pip install "h3lib[all]"          # everything
```

Core `pip install h3lib` does **not** install any database driver.

## Why client-side (feasibility)

MongoDB has **no loadable native extension API** like PostgreSQL
(`CREATE EXTENSION h3`) or DuckDB (`LOAD h3`). There is no supported way to load
a C/C++ H3 function into the server, and aggregation operators such as
`$h3ToCell` do not exist. The supported, maintainable approach is therefore a
client-side integration that:

- computes H3 indexes with the official `h3` library,
- stores them on documents as canonical hexadecimal strings (optionally BSON
  int64), and
- uses **standard** MongoDB indexes, query operators, and aggregation stages.

H3 cell lookups use ordinary B-tree indexes. True proximity and polygon
containment can use MongoDB's native `2dsphere` index. The two are complementary,
not interchangeable.

## Quick start

```python
from h3lib.integrations.mongodb import MongoH3, H3StorageConfig

h3 = MongoH3.from_uri(
    "mongodb://localhost:27017", "geo", collection="places",
    config=H3StorageConfig(resolutions=(7, 9, 11)),
)
h3.create_indexes()                       # resolution + 2dsphere indexes
h3.insert_one({"name": "A"}, lat=28.6139, lng=77.2090)

cell = h3.latlng_to_cell(28.6139, 77.2090, 9)
near = h3.find_nearby(28.6139, 77.2090, radius_km=5, resolution=9)
by_cell = h3.aggregate_by_cell(9)
h3.close()
```

Pass an existing `pymongo` database instead of a URI to keep connection
management in your application:

```python
from pymongo import MongoClient
from h3lib.integrations.mongodb import MongoH3

h3 = MongoH3(MongoClient()["geo"], collection="places")
```

## Document model

H3 indexes are stored under a configurable field (default `h3`) keyed by
resolution:

```json
{
  "_id": "location-001",
  "name": "Location A",
  "lat": 25.5941,
  "lng": 85.1376,
  "location": { "type": "Point", "coordinates": [85.1376, 25.5941] },
  "h3": { "r7": "87200000003ffffff", "r9": "8928308280fffff", "r11": "8c2830828052ffff" }
}
```

Set `store_int=True` in `H3StorageConfig` to store the same indexes as lossless
BSON int64 values instead of hex strings. The hex string is the canonical form;
`h3.str_to_int` / `h3.int_to_str` convert between them without precision loss.

## Indexing: H3 B-tree vs 2dsphere

| Index | Use for | Notes |
|-------|---------|-------|
| H3 single/compound (`h3.r9`, `h3.r9`+`category`) | exact cell, grid-disk `$in`, multi-resolution, category/time filters | very selective; composes with extra filters |
| `2dsphere` (`location`) | native `$near`, `$geoWithin` radius/polygon | MongoDB-native proximity and containment |

H3 B-tree indexes are **not** native spatial indexes — they are ordinary indexes
on cell keys. Use `2dsphere` when you need server-side proximity or arbitrary
polygon containment.

```python
h3.create_indexes(geo=True, time_field="created_at")
# or build custom compound indexes:
h3.index_manager().compound_index([("category", 1), ("created_at", -1)])
```

## Queries

All query helpers return standard filters and are also exposed as builders in
`h3lib.integrations.mongodb.queries.QueryBuilder`.

```python
h3.find_in_cell(cell) &                       # documents in one cell
h3.find_in_cells(cells, resolution=9)         # any of several cells
h3.find_nearby(lat, lng, radius_km=5, resolution=9)        # H3 coverage
h3.find_nearby(lat, lng, radius_km=5, resolution=9, use_geo=True)  # 2dsphere
h3.find_in_polygon(geojson, resolution=9)     # H3 coverage of a polygon
h3.find_by_parent(parent_cell, resolution=9)  # descendants of a parent cell
```

## Aggregation

Reusable native pipelines (builders in `...aggregations.AggregationBuilder`):

```python
h3.aggregate_by_cell(9)                 # count per cell
h3.count_per_cell(9)
h3.sum_per_cell(9, "amount")            # sum a numeric field per cell
h3.avg_per_cell(9, "amount")            # average per cell
h3.density(9)                           # per-cell share of the total
h3.heatmap(9)                           # [{cell, lat, lng, weight}], centers resolved client-side
h3.hierarchical(7)                      # group by coarse-resolution ancestor
h3.time_series(9, "created_at", interval="1 day")
```

MongoDB cannot compute H3 cell centers server-side, so `heatmap` resolves centers
in Python after the pipeline returns.

## Async

`MongoH3Async` mirrors `MongoH3` with `await`-able I/O (requires `pymongo`>=4.9).
H3 math and the filter/pipeline builders are shared, so sync and async never
diverge.

```python
from h3lib.integrations.mongodb import MongoH3Async

h3 = MongoH3Async.from_uri("mongodb://localhost:27017", "geo", collection="places")
await h3.insert_one({"name": "A"}, lat=28.6139, lng=77.2090)
rows = await h3.find_nearby(28.6139, 77.2090, 5, 9)
await h3.close()
```

## Isolation guarantees

- Importing `h3lib.integrations.mongodb` does not import `psycopg` or the
  PostgreSQL store, and never connects to any database.
- Importing `h3lib.integrations.postgres` does not import `pymongo`.
- Both can be imported and used in the same process independently.
- The shared H3 core (`h3lib.integrations.mongodb.core`) holds all
  database-independent algorithms; neither integration mutates global H3 state.

## Performance options

`H3StorageConfig` exposes two query-planning knobs:

- `max_in_cells` (default `5000`): when an H3 coverage (radius/polygon) or a cell
  set exceeds this, the integration avoids an oversized `$in`. Radius/polygon
  queries automatically switch to the native `2dsphere` filter when
  `auto_geo=True`; cell-set queries (`find_in_cells`, `find_by_parent`) are split
  into chunked `$in` queries and merged.
- `auto_geo` (default `True`): enable the automatic switch to `2dsphere` above.

```python
from h3lib.integrations.mongodb import H3StorageConfig

cfg = H3StorageConfig(max_in_cells=2000, auto_geo=True)
```

If `numpy` is installed it is used to vectorize the exact distance filter for
large radius coverages (pure-Python fallback otherwise, identical results).
Install it with `pip install numpy` for large-radius workloads.

Bulk writes (`insert_many`, `upsert_many`) are chunked (`chunk_size`, default
auto-sized 500–5000 by input size) to bound memory, and `find_iter` streams large
result sets via a cursor. Async bulk writes prepare documents in worker threads
(`asyncio.to_thread`) so H3 CPU overlaps I/O, and chunk queries run concurrently.

### Query-planning knobs (`H3StorageConfig`)

- `max_in_cells` (default `5000`): cap on `$in` size; above it, radius/polygon
  queries switch to `2dsphere` (`auto_geo=True`) and cell-set queries chunk.
- `auto_geo` (default `True`): enable the automatic `2dsphere` switch.
- `store_int` (default `False`): store cells as int64 (8 bytes) instead of hex
  strings for a more compact wire format on large results/`$in`.

### Client options (`from_uri`)

```python
h3 = MongoH3.from_uri(
    "mongodb://host:27017", "geo", collection="places",
    compressors=["zlib"],      # wire compression for remote/high-latency links
    max_pool_size=50, min_pool_size=5,
    max_idle_time_ms=60000, wait_queue_timeout_ms=5000,
    retry_writes=True, read_preference="secondaryPreferred",
)
```

### Indexes for filtered queries

```python
h3.create_indexes(extra_fields=[("category", 1), ("created_at", -1)])
# or a specific resolution:
h3.create_filtered_index(9, [("category", 1), ("created_at", -1)])
```

Compound `(h3.rN, category, created_at)` indexes let radius/cell queries that also
filter by category/time be fully covered.

### Nearest and query plans

```python
h3.find_nearest(lat, lng, limit=10, max_distance_km=5)   # server-side $near
plan = h3.explain({h3.config.field + ".r9": {"$exists": True}})  # verify index use
```

### Caching

The H3 core caches pure operations (grid disk/ring, children/parent, cell center,
boundary, resolution, area, grid path, radius coverage) with bounded LRU caches, so
repeated spatial queries skip recomputation. If `numpy` is installed it vectorizes
the exact distance filter for large radius coverages (identical results).

## Limitations

- No server-side H3 execution (MongoDB does not support it). H3 math runs in the
  application process.
- Polygon coverage and radius candidate generation run client-side; large
  coverages are computed in memory. Exact distance filtering is applied after
  candidate retrieval.
- `2dsphere` is MongoDB's native spatial index; H3 cell indexes are ordinary
  B-tree indexes.

## Testing

```bash
docker compose up -d mongo          # or point H3LIB_MONGO_URI at any MongoDB
pip install -e ".[mongodb,dev]"
pytest tests/mongodb -q -m "not integration"   # unit (no server)
pytest tests/mongodb -q -m integration          # real MongoDB (skips if absent)
```