"""PostgreSQL H3 facade with the same shape as the other integrations.

A thin, additive adapter over the existing
:class:`h3lib.store.postgres_store.PostgresStore`. It changes nothing in the
existing PostgreSQL implementation: it accepts an already-constructed store (or a
DSN to build one) and exposes the shared H3 operations plus the store's CRUD.
Importing it never connects anywhere and never imports another integration.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from h3lib.integrations._facade import H3FacadeCore


class PostgresH3(H3FacadeCore):
    """H3 operations over a PostgreSQL store (PostGIS / h3-pg aware)."""

    def __init__(self, store: Any = None, *, dsn: str | None = None, **store_options: Any) -> None:
        if store is None:
            if dsn is None:
                raise ValueError("provide an existing store or a dsn to create one")
            from h3lib.store.postgres_store import PostgresStore

            store = PostgresStore(dsn, **store_options)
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
        return self.store.query_disk(cell, k)

    def close(self) -> None:
        if self._owns_store:
            self.store.close()
