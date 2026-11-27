"""Cross-integration isolation and consistency for the H3 facades.

Runs without any database server. Verifies that importing one facade never
imports another integration's driver, that all facades share the same H3 method
surface, and that the DuckDB facade works end-to-end in-memory.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from h3lib.integrations._facade import H3FacadeCore
from h3lib.integrations.duckdb import DuckDBH3
from h3lib.integrations.mysql import MySQLH3
from h3lib.integrations.postgres import PostgresH3

SHARED_METHODS = [
    "latlng_to_cell",
    "cell_to_latlng",
    "cell_to_boundary",
    "cell_to_center",
    "is_valid_cell",
    "get_resolution",
    "cell_to_parent",
    "cell_to_children",
    "grid_disk",
    "grid_ring",
    "grid_distance",
    "grid_path",
    "polygon_to_cells",
    "cells_to_geojson",
    "cells_in_radius",
    "put",
    "get",
    "delete",
    "close",
]


@pytest.mark.parametrize("facade", [PostgresH3, MySQLH3, DuckDBH3])
def test_facade_consistent_surface(facade):
    for method in SHARED_METHODS:
        assert hasattr(facade, method), f"{facade.__name__} missing {method}"
    # Mixin provides the shared H3 ops.
    assert issubclass(facade, H3FacadeCore)


@pytest.mark.parametrize(
    "module",
    [
        "h3lib.integrations.postgres",
        "h3lib.integrations.mysql",
        "h3lib.integrations.duckdb",
    ],
)
def test_import_does_not_pull_other_drivers(module):
    code = (
        f"import sys; import {module}; "
        "assert 'pymongo' not in sys.modules, 'pymongo imported'; "
        "assert 'psycopg' not in sys.modules, 'psycopg imported'; "
        "assert 'pymysql' not in sys.modules, 'pymysql imported'; "
        "print('ok')"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_duckdb_facade_inmemory():
    # DuckDB is in-process; no server needed. Disable community H3 (avoids network).
    h3 = DuckDBH3(path=":memory:", enable_h3=False)
    try:
        cell = h3.latlng_to_cell(37.7749, -122.4194, 9)
        assert h3.is_valid_cell(cell)
        h3.put(cell, {"name": "SF"})
        assert h3.get(cell)["name"] == "SF"
        assert h3.query_disk(cell, 1) is None  # no native H3 -> fall back in Python
        assert h3.delete(cell) is True
        assert h3.get(cell) is None
    finally:
        h3.close()
