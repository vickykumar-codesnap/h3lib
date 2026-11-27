"""Asynchronous MongoDB H3 facade (``pymongo.AsyncMongoClient``).

Mirrors :class:`MongoH3` with ``await``-able database operations. H3 math and the
filter/pipeline builders are shared unchanged with the synchronous client, so the
two never diverge. Requires ``pymongo`` >= 4.9.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from h3lib.integrations.mongodb import core, geometry
from h3lib.integrations.mongodb._deps import has_async_client, require_pymongo
from h3lib.integrations.mongodb.aggregations import AggregationBuilder
from h3lib.integrations.mongodb.indexing import IndexManager
from h3lib.integrations.mongodb.queries import QueryBuilder
from h3lib.integrations.mongodb.storage import (
    H3StorageConfig,
    apply_to_document,
    auto_chunk_size,
)


class MongoH3Async:
    """H3 geospatial integration over an async MongoDB database."""

    _owns_client: bool
    _client: Any

    def __init__(
        self,
        database: Any,
        *,
        collection: str | None = None,
        config: H3StorageConfig | None = None,
        chunk_size: int | None = None,
    ) -> None:
        pymongo = require_pymongo()
        if not has_async_client(pymongo):
            raise RuntimeError(
                "Async MongoDB support requires pymongo>=4.9 (AsyncMongoClient). "
                "Upgrade with: pip install -U 'pymongo>=4.9'"
            )
        self.database = database
        self.config = config or H3StorageConfig()
        self._collection_name = collection
        self.chunk_size = max(1, int(chunk_size)) if chunk_size else None
        self.queries = QueryBuilder(self.config)
        self.aggregations = AggregationBuilder(self.config)

    @classmethod
    def from_uri(
        cls,
        uri: str,
        database: str,
        *,
        collection: str | None = None,
        config: H3StorageConfig | None = None,
        chunk_size: int | None = None,
        compressors: Sequence[str] | None = None,
        max_pool_size: int | None = None,
        min_pool_size: int | None = None,
        max_idle_time_ms: int | None = None,
        wait_queue_timeout_ms: int | None = None,
        retry_writes: bool | None = None,
        read_preference: Any = None,
        **client_kwargs: Any,
    ) -> MongoH3Async:
        pymongo = require_pymongo()
        if compressors is not None:
            client_kwargs.setdefault("compressors", list(compressors))
        if max_pool_size is not None:
            client_kwargs.setdefault("maxPoolSize", max_pool_size)
        if min_pool_size is not None:
            client_kwargs.setdefault("minPoolSize", min_pool_size)
        if max_idle_time_ms is not None:
            client_kwargs.setdefault("maxIdleTimeMS", max_idle_time_ms)
        if wait_queue_timeout_ms is not None:
            client_kwargs.setdefault("waitQueueTimeoutMS", wait_queue_timeout_ms)
        if retry_writes is not None:
            client_kwargs.setdefault("retryWrites", retry_writes)
        if read_preference is not None:
            client_kwargs.setdefault("readPreference", read_preference)
        client = pymongo.AsyncMongoClient(uri, **client_kwargs)
        obj = cls(client[database], collection=collection, config=config, chunk_size=chunk_size)
        obj._owns_client = True
        obj._client = client
        return obj

    def _col(self, name: str | None) -> Any:
        if name is not None:
            return self.database[name]
        if self._collection_name is not None:
            return self.database[self._collection_name]
        raise ValueError("no collection specified; pass collection= or set a default")

    async def close(self) -> None:
        if getattr(self, "_owns_client", False):
            await self._client.close()

    def index_manager(self, collection: str | None = None) -> IndexManager:
        return IndexManager(self._col(collection), self.config)

    def create_indexes(
        self,
        *,
        collection: str | None = None,
        geo: bool = True,
        time_field: str | None = None,
        extra_fields: Sequence[tuple[str, int]] | None = None,
    ) -> list[str]:
        return self.index_manager(collection).ensure_default(
            geo=geo, time_field=time_field, extra_fields=extra_fields
        )

    def create_filtered_index(
        self,
        resolution: int,
        extra_fields: Sequence[tuple[str, int]],
        *,
        collection: str | None = None,
    ) -> str:
        return self.index_manager(collection).filtered_index(resolution, extra_fields)

    async def explain(
        self,
        filter_doc: Mapping[str, Any],
        *,
        collection: str | None = None,
        projection: Mapping[str, Any] | None = None,
    ) -> Any:
        return await self._col(collection).find(filter_doc, projection).explain()

    # -- H3 core (sync, shared) --------------------------------------------
    latlng_to_cell = staticmethod(core.latlng_to_cell)
    cell_to_latlng = staticmethod(core.cell_to_latlng)
    cell_to_boundary = staticmethod(core.cell_to_boundary)
    cell_to_center = staticmethod(core.cell_to_center)
    is_valid_cell = staticmethod(core.is_valid_cell)
    get_resolution = staticmethod(core.get_resolution)
    cell_area = staticmethod(core.cell_area)
    edge_length = staticmethod(core.edge_length)
    cell_to_parent = staticmethod(core.cell_to_parent)
    cell_to_children = staticmethod(core.cell_to_children)
    grid_disk = staticmethod(core.grid_disk)
    grid_ring = staticmethod(core.grid_ring)
    grid_distance = staticmethod(core.grid_distance)
    grid_path = staticmethod(core.grid_path_cells)
    compact_cells = staticmethod(core.compact_cells)
    uncompact_cells = staticmethod(core.uncompact_cells)
    polygon_to_cells = staticmethod(geometry.polygon_to_cells)
    cells_to_geojson = staticmethod(geometry.cells_to_geojson)
    cell_to_geojson = staticmethod(geometry.cell_to_geojson)
    cells_in_radius = staticmethod(geometry.cells_in_radius)

    def neighbors(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_disk(cell, k))

    # -- storage (async) ----------------------------------------------------
    async def insert_one(
        self, document: Mapping[str, Any], *, collection: str | None = None, **coords: Any
    ) -> Any:
        prepared = self._prepare(document, **coords)
        return await self._col(collection).insert_one(prepared)

    async def insert_many(
        self,
        documents: Sequence[Mapping[str, Any]],
        *,
        collection: str | None = None,
        ordered: bool = False,
    ) -> Any:
        docs = list(documents)
        if not docs:
            return None
        size = self.chunk_size or auto_chunk_size(len(docs))
        chunks = [docs[i : i + size] for i in range(0, len(docs), size)]

        async def insert_chunk(chunk: Sequence[Mapping[str, Any]]) -> Any:
            # Prepare (H3 CPU) in a worker thread so it overlaps the I/O of
            # other chunks instead of blocking the event loop.
            prepared = await asyncio.to_thread(lambda: [self._prepare(d) for d in chunk])
            return await self._col(collection).insert_many(prepared, ordered=ordered)

        results = await asyncio.gather(*(insert_chunk(chunk) for chunk in chunks))
        return results[-1] if results else None

    async def upsert_many(
        self,
        documents: Sequence[Mapping[str, Any]],
        *,
        collection: str | None = None,
        key_field: str = "_id",
    ) -> Any:
        docs = list(documents)
        if not docs:
            return None
        from pymongo import UpdateOne

        size = self.chunk_size or auto_chunk_size(len(docs))
        chunks = [docs[i : i + size] for i in range(0, len(docs), size)]

        def build_ops(chunk: Sequence[Mapping[str, Any]]) -> list[Any]:
            ops = []
            for doc in chunk:
                prepared = self._prepare(doc)
                ops.append(
                    UpdateOne({key_field: prepared[key_field]}, {"$set": prepared}, upsert=True)
                )
            return ops

        async def upsert_chunk(chunk: Sequence[Mapping[str, Any]]) -> Any:
            ops = await asyncio.to_thread(build_ops, chunk)
            return await self._col(collection).bulk_write(ops, ordered=False)

        results = await asyncio.gather(*(upsert_chunk(chunk) for chunk in chunks))
        return results[-1] if results else None

    def _prepare(
        self, document: Mapping[str, Any], *, lat: float | None = None, lng: float | None = None
    ) -> dict[str, Any]:
        return apply_to_document(dict(document), self.config, lat=lat, lng=lng)

    # -- queries (async) ----------------------------------------------------
    async def _find(
        self,
        filter_doc: Mapping[str, Any],
        *,
        collection: str | None,
        limit: int | None,
        skip: int,
        projection: Mapping[str, Any] | None,
        sort: Sequence[tuple[str, int]] | None,
        hint: Any = None,
    ) -> list[dict[str, Any]]:
        cur = self._col(collection).find(filter_doc, projection)
        if hint is not None:
            cur = cur.hint(hint)
        if skip:
            cur = cur.skip(skip)
        if sort:
            cur = cur.sort(list(sort))
        if limit is not None:
            cur = cur.limit(limit)
        return [doc async for doc in cur]

    def find_iter(
        self,
        filter_doc: Mapping[str, Any],
        *,
        collection: str | None = None,
        projection: Mapping[str, Any] | None = None,
        sort: Sequence[tuple[str, int]] | None = None,
        batch_size: int = 1000,
    ) -> Any:
        """Return an async cursor for streaming; use ``async for doc in ...``."""
        cur = self._col(collection).find(filter_doc, projection)
        if sort:
            cur = cur.sort(list(sort))
        if batch_size:
            cur = cur.batch_size(batch_size)
        return cur

    async def find_in_cell(
        self, cell: str, *, collection: str | None = None, resolution: int | None = None, **kw: Any
    ) -> list[dict[str, Any]]:
        return await self._find(
            self.queries.in_cell(cell, resolution), collection=collection, **self._kw(kw)
        )

    async def find_in_cells(
        self, cells: Iterable[str], resolution: int, *, collection: str | None = None, **kw: Any
    ) -> list[dict[str, Any]]:
        return await self._find_cells(list(cells), resolution, collection=collection, kw=kw)

    async def _find_cells(
        self,
        cells: Sequence[str],
        resolution: int,
        *,
        collection: str | None,
        kw: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        find_kw = self._kw(kw)
        size = self.config.max_in_cells
        if len(cells) <= size or find_kw["limit"] is not None or find_kw["skip"]:
            return await self._find(
                self.queries.in_cells(cells, resolution), collection=collection, **find_kw
            )
        chunks = [cells[i : i + size] for i in range(0, len(cells), size)]
        # Run chunk queries concurrently; MongoDB's async client multiplexes them.
        results = await asyncio.gather(
            *(
                self._find(
                    self.queries.in_cells(chunk, resolution),
                    collection=collection,
                    **find_kw,
                )
                for chunk in chunks
            )
        )
        return [doc for result in results for doc in result]

    async def find_nearby(
        self,
        lat: float,
        lng: float,
        radius_km: float,
        resolution: int,
        *,
        collection: str | None = None,
        use_geo: bool = False,
        limit: int | None = None,
        skip: int = 0,
        projection: Mapping[str, Any] | None = None,
        hint: Any = None,
    ) -> list[dict[str, Any]]:
        flt = (
            self.queries.radius_geo(lat, lng, radius_km)
            if use_geo
            else self.queries.radius_h3(lat, lng, radius_km, resolution)
        )
        return await self._find(
            flt,
            collection=collection,
            limit=limit,
            skip=skip,
            projection=projection,
            sort=None,
            hint=hint,
        )

    async def find_nearest(
        self,
        lat: float,
        lng: float,
        *,
        collection: str | None = None,
        limit: int = 10,
        max_distance_km: float | None = None,
        projection: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """True nearest documents via server-side ``$near`` (requires 2dsphere)."""
        near: dict[str, Any] = {
            "$geometry": {"type": "Point", "coordinates": [float(lng), float(lat)]}
        }
        if max_distance_km is not None:
            near["$maxDistance"] = max_distance_km * 1000.0
        flt = {self.config.location_field: {"$near": near}}
        return await self._find(
            flt, collection=collection, limit=limit, skip=0, projection=projection, sort=None
        )

    async def find_in_polygon(
        self,
        geojson: Mapping[str, Any],
        resolution: int,
        *,
        collection: str | None = None,
        use_geo: bool = False,
        **kw: Any,
    ) -> list[dict[str, Any]]:
        flt = (
            self.queries.polygon_geo(geojson)
            if use_geo
            else self.queries.polygon_h3(geojson, resolution)
        )
        return await self._find(flt, collection=collection, **self._kw(kw))

    async def find_by_parent(
        self, parent_cell: str, resolution: int, *, collection: str | None = None, **kw: Any
    ) -> list[dict[str, Any]]:
        children = core.cell_to_children(parent_cell, resolution)
        return await self._find_cells(children, resolution, collection=collection, kw=kw)

    # -- aggregations (async) ----------------------------------------------
    async def _agg(
        self, pipeline: Sequence[Mapping[str, Any]], collection: str | None
    ) -> list[dict[str, Any]]:
        return [doc async for doc in self._col(collection).aggregate(list(pipeline))]

    async def aggregate_by_cell(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
        extra_group: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._agg(
            self.aggregations.group_by_cell(resolution, match=match, extra_group=extra_group),
            collection,
        )

    async def count_per_cell(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return await self._agg(
            self.aggregations.count_per_cell(resolution, match=match), collection
        )

    async def heatmap(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        rows = await self._agg(self.aggregations.heatmap(resolution, match=match), collection)
        out = []
        for row in rows:
            cell = row.get("_id")
            if cell is None:
                continue
            lat, lng = core.cell_to_latlng(cell)
            out.append({"cell": cell, "lat": lat, "lng": lng, "weight": row.get("count", 0)})
        return out

    @staticmethod
    def _kw(kw: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "limit": kw.get("limit"),
            "skip": kw.get("skip", 0),
            "projection": kw.get("projection"),
            "sort": kw.get("sort"),
            "hint": kw.get("hint"),
        }
