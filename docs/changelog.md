# Changelog

## 0.2.1

- MongoDB H3 performance and tuning: filtered compound indexes
  (`create_filtered_index`), compact int64 cell storage (`store_int`), server-side
  `$near` (`find_nearest`), `explain()` helper, async `to_thread` bulk prepare,
  auto chunk sizing, and flow-control/pool/compression options on `from_uri`.
- More cached H3 core ops (resolution, area, center-child, grid path) and
  tuple-returning cached helpers (no list copies internally).
- Consistent `PostgresH3` / `MySQLH3` / `DuckDBH3` facades share the H3 core.

## 0.2.0

- MongoDB H3 integration (`h3lib[mongodb]`): client-side H3 layer with
  multi-resolution indexes, radius/polygon/neighbor/parent queries, native
  aggregation builders, and sync/async facades (`MongoH3`, `MongoH3Async`).
  Independent of the PostgreSQL integration. See the MongoDB H3 guide.
- Consistent `PostgresH3` facade over the existing PostgreSQL store.
- MongoDB H3 benchmark script (`scripts/benchmark_mongodb_h3.py`).

## 0.1.0

Initial public release.

- Pluggable stores: SQLite, DuckDB, Postgres (PostGIS + h3-pg), MySQL, MongoDB
- Optional Redis / in-memory cache
- Index modes: `h3_index`, `cell`, `directed_edge`, `vertex`
- Hierarchy, traversal, measures, analytics helpers
- Docker Compose integration stack
- CI on Ubuntu / macOS / Windows × Python 3.10–3.14
- Docs site: https://vickykumar7125.github.io/h3lib/
