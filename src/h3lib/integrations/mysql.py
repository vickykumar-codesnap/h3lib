"""MySQL H3 facade with the same shape as the other integrations.

A thin, additive adapter over the existing
:class:`h3lib.store.mysql_store.MySQLStore`. MySQL has no native H3 extension, so
H3 math runs in the shared core and the store persists cells (with an optional
centroid POINT + SPATIAL INDEX). Importing this module never connects anywhere
and never imports another integration.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from h3lib.integrations._facade import H3FacadeCore


class MySQLH3(H3FacadeCore):
    """H3 operations over a MySQL store (H3 in Python, optional centroid)."""

    def __init__(self, store: Any = None, **store_options: Any) -> None:
        if store is None:
            from h3lib.store.mysql_store import MySQLStore

            store = MySQLStore(**store_options)
            self._owns_store = True
        else:
            self._owns_store = False
        self.store = store

    # -- CRUD delegated to the existing store ------------------------------
    def put(self, cell: str, payload: Mapping[str, Any] | None = None) -> None:
        self.store.put(cell, payload)

    def get(self, cell: str) -> dict[str, Any] | None:
        return self.store.get(cell)

    def delete(self, cell: str) -> bool:
        return self.store.delete(cell)

    def query_disk(self, cell: str, k: int = 1) -> Any:
        # MySQL store has no native disk; callers fall back to Python h3 + get_many.
        return self.store.query_disk(cell, k)

    def close(self) -> None:
        if self._owns_store:
            self.store.close()
