"""MongoDB H3 integration for h3lib.

A client-side H3 geospatial layer for MongoDB, comparable in capability to pg-h3
/ DuckDB H3, built on the official ``h3`` library. MongoDB has no native
loadable H3 extension, so this integration stores H3 cell indexes on documents
and uses standard MongoDB indexes, queries, and aggregation - no server fork and
no fictional aggregation operators.

Optional dependency: ``pip install h3lib[mongodb]``.

Example::

    from h3lib.integrations.mongodb import MongoH3, H3StorageConfig

    h3 = MongoH3.from_uri("mongodb://localhost:27017", "geo", collection="places")
    h3.create_indexes()
    h3.insert_one({"name": "A"}, lat=28.6139, lng=77.2090)
    near = h3.find_nearby(28.6139, 77.2090, radius_km=5, resolution=9)
"""

from __future__ import annotations

from h3lib.integrations.mongodb.async_client import MongoH3Async
from h3lib.integrations.mongodb.client import MongoH3
from h3lib.integrations.mongodb.errors import (
    InvalidCoordinateError,
    InvalidH3IndexError,
    MongoH3Error,
    ResolutionError,
    SchemaError,
)
from h3lib.integrations.mongodb.storage import H3StorageConfig

__all__ = [
    "MongoH3",
    "MongoH3Async",
    "H3StorageConfig",
    "MongoH3Error",
    "InvalidCoordinateError",
    "InvalidH3IndexError",
    "ResolutionError",
    "SchemaError",
]
