"""End-to-end example for the MongoDB H3 integration.

Run against a local MongoDB (e.g. ``docker compose up -d mongo``):

    python examples/mongodb_h3_example.py

Point at another server with H3LIB_MONGO_URI.
"""

from __future__ import annotations

import os

from h3lib.integrations.mongodb import H3StorageConfig, MongoH3

URI = os.getenv("H3LIB_MONGO_URI", "mongodb://127.0.0.1:27017/?directConnection=true")


def main() -> None:
    h3 = MongoH3.from_uri(
        URI,
        database="h3lib_demo",
        collection="places",
        config=H3StorageConfig(resolutions=(7, 9, 11)),
    )
    try:
        h3.collection().drop()
        h3.create_indexes(geo=True)

        # Insert documents; H3 indexes at r7/r9/r11 are generated automatically.
        places = [
            {"name": "India Gate", "category": "landmark", "lat": 28.6129, "lng": 77.2295},
            {"name": "Connaught Place", "category": "market", "lat": 28.6315, "lng": 77.2167},
            {"name": "Lodhi Garden", "category": "park", "lat": 28.5915, "lng": 77.2197},
        ]
        h3.insert_many(places)

        # Cell conversion + grid.
        cell = h3.latlng_to_cell(28.6139, 77.2090, 9)
        print("cell:", cell, "center:", h3.cell_to_center(cell))
        print("neighbors:", len(h3.grid_disk(cell, 1)))

        # Radius search (H3 coverage) and native 2dsphere search.
        near = h3.find_nearby(28.6139, 77.2090, radius_km=5, resolution=9)
        print("nearby (h3):", [d["name"] for d in near])
        near_geo = h3.find_nearby(28.6139, 77.2090, radius_km=5, resolution=9, use_geo=True)
        print("nearby (2dsphere):", sorted(d["name"] for d in near_geo))

        # Polygon coverage.
        polygon = {
            "type": "Polygon",
            "coordinates": [[[77.0, 28.5], [77.4, 28.5], [77.4, 28.8], [77.0, 28.8], [77.0, 28.5]]],
        }
        in_poly = h3.find_in_polygon(polygon, resolution=9)
        print("in polygon:", sorted(d["name"] for d in in_poly))

        # Aggregation: count per cell + heatmap.
        print("by cell:", h3.aggregate_by_cell(9))
        print("heatmap sample:", h3.heatmap(9)[:2])
    finally:
        h3.collection().drop()
        h3.close()


if __name__ == "__main__":
    main()