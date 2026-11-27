"""Cross-database isolation tests.

Verify the MongoDB integration is fully independent of PostgreSQL and that the
optional-dependency path behaves correctly. These run without any DB server.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from h3lib.exceptions import H3LibError, MissingDependencyError
from h3lib.integrations.mongodb import MongoH3Error
from h3lib.integrations.mongodb._deps import require_pymongo


def test_mongo_error_subclasses_base():
    assert issubclass(MongoH3Error, H3LibError)


def test_import_mongodb_does_not_import_postgres():
    # Run in a clean interpreter so module state is deterministic.
    code = (
        "import sys;"
        "import h3lib.integrations.mongodb;"
        "assert 'h3lib.store.postgres_store' not in sys.modules, 'postgres imported!';"
        "assert 'psycopg' not in sys.modules, 'psycopg imported!';"
        "print('ok')"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_both_integrations_importable_together():
    code = (
        "import h3lib.integrations.mongodb as m;"
        "import h3lib.integrations as i;"
        "assert hasattr(m, 'MongoH3');"
        "print('ok')"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_missing_pymongo_raises_optional_dependency(monkeypatch):
    # Force 'import pymongo' to fail to exercise the optional-dependency path.
    monkeypatch.setitem(sys.modules, "pymongo", None)
    with pytest.raises(MissingDependencyError):
        require_pymongo()


def test_core_import_does_not_require_pymongo(monkeypatch):
    # The H3 core and builders must work even if pymongo is absent.
    monkeypatch.setitem(sys.modules, "pymongo", None)
    from h3lib.integrations.mongodb import core

    cell = core.latlng_to_cell(0.0, 0.0, 5)
    assert core.is_valid_cell(cell)
