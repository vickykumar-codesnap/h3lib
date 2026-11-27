"""Database-specific integrations for h3lib.

Each integration is isolated: importing one never imports or connects to another.
The shared, database-independent H3 algorithms live in :mod:`h3lib` (the ``h3``
package wrappers) and are reused by every integration.
"""

from __future__ import annotations

from typing import Any

__all__ = ["PostgresH3", "MySQLH3", "DuckDBH3", "MongoH3", "MongoH3Async"]


def __getattr__(name: str) -> Any:
    # Lazy, isolated imports so that requesting one backend never pulls in another.
    if name == "MongoH3":
        from h3lib.integrations.mongodb import MongoH3

        return MongoH3
    if name == "MongoH3Async":
        from h3lib.integrations.mongodb import MongoH3Async

        return MongoH3Async
    if name == "PostgresH3":
        from h3lib.integrations.postgres import PostgresH3

        return PostgresH3
    if name == "MySQLH3":
        from h3lib.integrations.mysql import MySQLH3

        return MySQLH3
    if name == "DuckDBH3":
        from h3lib.integrations.duckdb import DuckDBH3

        return DuckDBH3
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
