"""Optional-dependency handling for the MongoDB integration.

MongoDB support requires ``pymongo``. It is an optional extra so that the core
install and the PostgreSQL integration never pull in MongoDB drivers.
"""

from __future__ import annotations

from types import ModuleType

from h3lib.exceptions import MissingDependencyError

_INSTALL_HINT = "pip install h3lib[mongodb]"


def require_pymongo() -> ModuleType:
    """Import and return ``pymongo`` or raise a clear optional-dependency error."""
    try:
        import pymongo  # noqa: PLC0415 - intentional lazy import
    except ImportError as exc:  # pragma: no cover - exercised only without pymongo
        raise MissingDependencyError(
            f"The MongoDB H3 integration requires 'pymongo'. Install it with: {_INSTALL_HINT}"
        ) from exc
    return pymongo


def has_async_client(pymongo: ModuleType) -> bool:
    """Return True when the installed pymongo exposes ``AsyncMongoClient`` (>=4.9)."""
    return hasattr(pymongo, "AsyncMongoClient")


def try_import_numpy():
    """Return the ``numpy`` module if available, else ``None``.

    NumPy is an optional accelerator for vectorized distance filtering; the
    integration works fully without it.
    """
    try:
        import numpy  # noqa: PLC0415 - optional accelerator
    except ImportError:
        return None
    return numpy
