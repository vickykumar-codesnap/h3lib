"""DuckDB H3 facade with the same shape as the other integrations.

A thin, additive adapter over the existing
:class:`h3lib.store.duckdb_store.DuckDBStore`. When the DuckDB community H3
extension is available the store can expand grid disks in-engine; otherwise H3
math runs in the shared core. Importing this module never connects anywhere and
never imports another integration.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from h3lib.integrations._facade import H3FacadeCore


class DuckDBH3(H3FacadeCore):
    """H3 operations over a DuckDB store (community H3 extension when available)."""

    def __init__(self, store: Any = None, **store_options: Any) -> None:
        if store is None:
            from h3lib.store.duckdb_store import DuckDBStore

            store = DuckDBStore(**store_options)
            self._owns_store = True
        else:
            self._owns_store = False
        self.store = store

    @property
    def supports_native_h3(self) -> bool:
        return bool(getattr(self.store, "supports_native_h3", False))

    # -- CRUD delegated to the existing store ------------------------------
    def put(self, cell: str, payload: Mapping[str, Any] | None = None) -> None:
        self.store.put(cell, payload)

    def get(self, cell: str) -> dict[str, Any] | None:
        return self.store.get(cell)

    def delete(self, cell: str) -> bool:
        return self.store.delete(cell)

    def query_disk(self, cell: str, k: int = 1) -> Any:
        return self.store.query_disk(cell, k)

    def query_cells_sql(self, sql: str, params: list[Any] | None = None) -> list[Any]:
        return self.store.query_cells_sql(sql, params)

    def close(self) -> None:
        if self._owns_store:
            self.store.close()
