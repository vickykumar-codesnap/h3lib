"""Benchmark the MongoDB H3 integration against native 2dsphere queries.

Measures, on a real MongoDB instance:
  * H3 index generation throughput (client-side, per document).
  * Bulk insert throughput with generated H3 fields.
  * Query latency: H3 coverage ($in on an indexed cell field) vs native 2dsphere
    ($geoWithin) radius search.

Run (needs a reachable MongoDB, e.g. ``docker compose up -d mongo``)::

    python scripts/benchmark_mongodb_h3.py --n 3000 --runs 20

Numbers are printed as measured; no claims are made beyond this run.
"""

from __future__ import annotations

import argparse
import os
import random
import statistics
import time

from h3lib.integrations.mongodb import H3StorageConfig, MongoH3
from h3lib.integrations.mongodb.storage import build_h3_fields

URI = os.getenv("H3LIB_MONGO_URI", "mongodb://127.0.0.1:27017/?directConnection=true")
CENTER = (28.6139, 77.2090)


def _gen_docs(n: int, cfg: H3StorageConfig) -> list[dict]:
    random.seed(42)
    docs = []
    for i in range(n):
        lat = CENTER[0] + random.uniform(-0.3, 0.3)
        lng = CENTER[1] + random.uniform(-0.3, 0.3)
        docs.append({"_id": f"d{i}", "lat": lat, "lng": lng, "category": i % 5})
    return docs


def _timed(fn, runs: int) -> tuple[float, float]:
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        times.append(time.perf_counter() - start)
    return statistics.mean(times) * 1000, statistics.pstdev(times) * 1000


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--radius-km", type=float, default=2.0)
    args = ap.parse_args()

    cfg = H3StorageConfig(resolutions=(8, 9))
    res = 9

    # 1) H3 index generation throughput (pure client-side).
    docs = _gen_docs(args.n, cfg)
    start = time.perf_counter()
    for d in docs:
        d[cfg.field] = build_h3_fields(d["lat"], d["lng"], cfg)
    gen_s = time.perf_counter() - start
    gen_rate = args.n / gen_s if gen_s else float("inf")

    h3 = MongoH3.from_uri(URI, "h3lib_bench", collection="places", config=cfg)
    try:
        h3.collection().drop()
        h3.create_indexes(geo=True)

        # 2) Bulk insert throughput.
        start = time.perf_counter()
        h3.insert_many(docs)
        insert_s = time.perf_counter() - start
        insert_rate = args.n / insert_s if insert_s else float("inf")

        # Warm up.
        h3.find_nearby(*CENTER, args.radius_km, res)
        h3.find_nearby(*CENTER, args.radius_km, res, use_geo=True)

        # 3) Query latency: H3 coverage vs 2dsphere.
        h3_mean, h3_sd = _timed(lambda: h3.find_nearby(*CENTER, args.radius_km, res), args.runs)
        geo_mean, geo_sd = _timed(
            lambda: h3.find_nearby(*CENTER, args.radius_km, res, use_geo=True), args.runs
        )
        h3_n = len(h3.find_nearby(*CENTER, args.radius_km, res))
        geo_n = len(h3.find_nearby(*CENTER, args.radius_km, res, use_geo=True))

        # 4) Lean path: projection (only _id) + explicit index hint -> data-flow
        #    compression; approaches the round-trip floor.
        lean = dict(projection={"_id": 1}, hint=f"h3_r{res}")
        lean_mean, lean_sd = _timed(
            lambda: h3.find_nearby(*CENTER, args.radius_km, res, **lean), args.runs
        )
        lean_n = len(h3.find_nearby(*CENTER, args.radius_km, res, **lean))
    finally:
        h3.collection().drop()
        h3.close()

    print(f"dataset size            : {args.n}")
    print(f"radius / resolution     : {args.radius_km} km @ r{res}")
    print(f"H3 index generation     : {gen_rate:,.0f} docs/s ({gen_s * 1000:.1f} ms total)")
    print(f"bulk insert (with H3)   : {insert_rate:,.0f} docs/s ({insert_s * 1000:.1f} ms total)")
    print(f"H3 coverage query       : {h3_mean:.2f} ms +/- {h3_sd:.2f} (hits={h3_n})")
    print(f"2dsphere radius query   : {geo_mean:.2f} ms +/- {geo_sd:.2f} (hits={geo_n})")
    print(f"lean (projection+hint)  : {lean_mean:.2f} ms +/- {lean_sd:.2f} (hits={lean_n})")


if __name__ == "__main__":
    main()
