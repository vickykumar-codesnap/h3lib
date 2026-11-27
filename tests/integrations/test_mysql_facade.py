"""MySQL H3 facade integration test against a real MySQL instance.

Requires a running MySQL (e.g. ``docker compose up -d mysql``) and pymysql.
Skips cleanly when the server or driver is unavailable. Uses an isolated table.
"""

from __future__ import annotations

import os

import pytest

from h3lib.integrations.mysql import MySQLH3

pytestmark = pytest.mark.integration

MYSQL_KWARGS = {
    "host": os.getenv("H3LIB_MYSQL_HOST", "127.0.0.1"),
    "port": int(os.getenv("H3LIB_MYSQL_PORT", "3306")),
    "user": os.getenv("H3LIB_MYSQL_USER", "h3lib"),
    "password": os.getenv("H3LIB_MYSQL_PASSWORD", "h3lib"),
    "database": os.getenv("H3LIB_MYSQL_DATABASE", "h3lib"),
    "table": "h3_cells_facade_it",
}

SF = (37.7749, -122.4194)


def _mysql_available() -> bool:
    pytest.importorskip("pymysql")
    try:
        h3 = MySQLH3(**MYSQL_KWARGS)
        h3.close()
        return True
    except Exception:
        return False


def test_mysql_facade_crud():
    if not _mysql_available():
        pytest.skip("MySQL not reachable")
    h3 = MySQLH3(**MYSQL_KWARGS)
    try:
        cell = h3.latlng_to_cell(*SF, 9)
        h3.put(cell, {"backend": "mysql"})
        got = h3.get(cell)
        assert got and got["backend"] == "mysql"
        assert h3.delete(cell) is True
        assert h3.get(cell) is None
    finally:
        h3.close()
