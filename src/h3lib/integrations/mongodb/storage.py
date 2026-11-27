"""H3 index generation and document storage for MongoDB.

Generates valid H3 indexes at one or more resolutions and writes them onto
MongoDB documents. The canonical representation is the hexadecimal H3 string
(default). BSON 64-bit integer storage is available via ``store_int=True`` using
``h3.str_to_int`` for drivers/deployments that prefer integer cell keys.

No precision is lost: the hex string is the canonical form and the integer form is
a lossless bijection of the same 64-bit index.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import h3

from h3lib.integrations.mongodb import core
from h3lib.integrations.mongodb.errors import SchemaError


@dataclass(frozen=True)
class H3StorageConfig:
    """Configuration for how H3 indexes are stored on documents."""

    field: str = "h3"
    resolutions: tuple[int, ...] = (7, 9, 11)
    store_int: bool = False
    location_field: str = "location"
    stamp_lat_lng: bool = True
    lat_field: str = "lat"
    lng_field: str = "lng"
    max_in_cells: int = 5000
    auto_geo: bool = True

    def __post_init__(self) -> None:
        for res in self.resolutions:
            core.validate_resolution(res)
        if not self.field:
            raise SchemaError("H3 storage field name must be non-empty")
        if self.max_in_cells < 1:
            raise SchemaError("max_in_cells must be >= 1")


def _encode(cell: str, store_int: bool) -> str | int:
    return h3.str_to_int(cell) if store_int else cell


def build_h3_fields(
    lat: float,
    lng: float,
    config: H3StorageConfig,
) -> dict[str, str | int]:
    """Build the ``h3`` sub-document mapping resolution keys to cell indexes."""
    out: dict[str, str | int] = {}
    for res in config.resolutions:
        cell = core.latlng_to_cell(lat, lng, res)
        out[f"r{res}"] = _encode(cell, config.store_int)
    return out


def build_location(lat: float, lng: float) -> dict[str, Any]:
    """Build a GeoJSON Point for the ``location`` field."""
    return {"type": "Point", "coordinates": [float(lng), float(lat)]}


def apply_to_document(
    document: dict[str, Any],
    config: H3StorageConfig,
    *,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    """Return ``document`` with H3 fields and (optionally) location stamped.

    Coordinates are taken from the explicit ``lat``/``lng`` arguments when given,
    otherwise from the configured lat/lng fields on the document.
    """
    if lat is None or lng is None:
        if config.lat_field in document and config.lng_field in document:
            lat = document[config.lat_field]
            lng = document[config.lng_field]
        else:
            raise SchemaError(
                "Cannot generate H3 fields: provide lat/lng or include "
                f"'{config.lat_field}' and '{config.lng_field}' in the document"
            )
    lat_f, lng_f = core.validate_latlng(lat, lng)
    document[config.field] = build_h3_fields(lat_f, lng_f, config)
    if config.stamp_lat_lng:
        document.setdefault(config.lat_field, lat_f)
        document.setdefault(config.lng_field, lng_f)
    document[config.location_field] = build_location(lat_f, lng_f)
    return document


class H3DocumentStore:
    """Persist documents with generated H3 indexes into a MongoDB collection."""

    def __init__(
        self,
        collection: Any,
        config: H3StorageConfig | None = None,
        *,
        chunk_size: int | None = None,
        max_workers: int = 1,
    ) -> None:
        self.collection = collection
        self.config = config or H3StorageConfig()
        # chunk_size=None -> auto-size per batch (see auto_chunk_size).
        self.chunk_size = max(1, int(chunk_size)) if chunk_size else None
        self.max_workers = max(1, int(max_workers))

    def prepare(self, document: Mapping[str, Any], **coords: Any) -> dict[str, Any]:
        return apply_to_document(dict(document), self.config, **coords)

    def _prepare_chunk(self, batch: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Prepare a chunk, optionally in parallel threads (H3 field generation)."""
        if self.max_workers > 1 and len(batch) > 1:
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
                return list(pool.map(self.prepare, batch))
        return [self.prepare(doc) for doc in batch]

    def _size(self, n: int) -> int:
        return self.chunk_size or auto_chunk_size(n)

    def insert_one(self, document: Mapping[str, Any], **coords: Any) -> Any:
        prepared = self.prepare(document, **coords)
        return self.collection.insert_one(prepared)

    def insert_many(self, documents: Sequence[Mapping[str, Any]], *, ordered: bool = False) -> Any:
        result: Any = None
        size = self._size(len(documents))
        for batch in _chunk(documents, size):
            prepared = self._prepare_chunk(batch)
            result = self.collection.insert_many(prepared, ordered=ordered)
        return result

    def update_one(
        self,
        filter_doc: Mapping[str, Any],
        update: Mapping[str, Any],
        *,
        upsert: bool = True,
        lat: float | None = None,
        lng: float | None = None,
    ) -> Any:
        update = dict(update)
        if lat is not None and lng is not None:
            fields = build_h3_fields(*core.validate_latlng(lat, lng), self.config)
            update.setdefault("$set", {})[self.config.field] = fields
            update.setdefault("$set", {})[self.config.location_field] = build_location(lat, lng)
        return self.collection.update_one(filter_doc, update, upsert=upsert)

    def upsert_many(self, documents: Sequence[Mapping[str, Any]], *, key_field: str = "_id") -> Any:
        """Bulk upsert documents keyed by ``key_field`` with generated H3 fields.

        Work is split into ``chunk_size`` batches so memory stays bounded for very
        large inputs; each batch is one ``bulk_write`` round-trip.
        """
        if not documents:
            return None
        from pymongo import UpdateOne  # local import: pymongo is optional

        result: Any = None
        size = self._size(len(documents))
        for batch in _chunk(documents, size):
            ops = []
            for prepared in self._prepare_chunk(batch):
                key = prepared.get(key_field)
                if key is None:
                    raise SchemaError(f"document missing key field '{key_field}' for upsert")
                ops.append(UpdateOne({key_field: key}, {"$set": prepared}, upsert=True))
            result = self.collection.bulk_write(ops, ordered=False)
        return result

    def resolution_keys(self) -> list[str]:
        return [f"r{res}" for res in self.config.resolutions]


def iter_resolutions(config: H3StorageConfig) -> Iterable[int]:
    return iter(config.resolutions)


def _chunk(items: Sequence[Any], size: int) -> Iterable[Sequence[Any]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def auto_chunk_size(n: int) -> int:
    """Pick a batch size from the input size to balance round-trips and memory."""
    if n <= 500:
        return 500
    if n <= 5_000:
        return 1_000
    if n <= 50_000:
        return 2_000
    return 5_000
