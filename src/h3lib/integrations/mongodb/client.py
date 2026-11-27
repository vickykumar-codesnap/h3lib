"""Synchronous MongoDB H3 facade.

``MongoH3`` gives MongoDB developers a single, natural entry point for H3 spatial
work. Connection management stays under the application's control: pass an
existing ``pymongo.database.Database`` (or use :meth:`MongoH3.from_uri` to own a
client). Importing this module never connects to anything and never imports the
PostgreSQL integration.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from h3lib.integrations.mongodb import core, geometry
from h3lib.integrations.mongodb._deps import require_pymongo
from h3lib.integrations.mongodb.aggregations import AggregationBuilder
from h3lib.integrations.mongodb.indexing import IndexManager
from h3lib.integrations.mongodb.queries import QueryBuilder
from h3lib.integrations.mongodb.storage import H3DocumentStore, H3StorageConfig


class MongoH3:
    """H3 geospatial integration over a MongoDB database (synchronous)."""

    _owns_client: bool
    _client: Any

    def __init__(
        self,
        database: Any,
        *,
        collection: str | None = None,
        config: H3StorageConfig | None = None,
        chunk_size: int | None = None,
        max_workers: int = 1,
    ) -> None:
        require_pymongo()
        self.database = database
        self.config = config or H3StorageConfig()
        self._collection_name = collection
        self._chunk_size = chunk_size
        self._max_workers = max_workers
        self.store = (
            H3DocumentStore(
                self._col(collection),
                self.config,
                chunk_size=chunk_size,
                max_workers=max_workers,
            )
            if collection
            else None
        )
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
        max_workers: int = 1,
        compressors: Sequence[str] | None = None,
        max_pool_size: int | None = None,
        min_pool_size: int | None = None,
        max_idle_time_ms: int | None = None,
        wait_queue_timeout_ms: int | None = None,
        retry_writes: bool | None = None,
        read_preference: Any = None,
        **client_kwargs: Any,
    ) -> MongoH3:
        """Construct with an owned client. Call :meth:`close` when done.

        ``compressors`` enables wire compression (e.g. ``["zlib"]``) for
        high-latency remote clusters; default ``None`` (off) to avoid local CPU
        overhead. ``max_pool_size``/``min_pool_size`` tune the connection pool;
        ``max_idle_time_ms``/``wait_queue_timeout_ms``/``retry_writes``/
        ``read_preference`` tune flow control and read routing.
        """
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
        client = pymongo.MongoClient(uri, **client_kwargs)
        obj = cls(
            client[database],
            collection=collection,
            config=config,
            chunk_size=chunk_size,
            max_workers=max_workers,
        )
        obj._owns_client = True
        obj._client = client
        return obj

    # -- collection helpers -------------------------------------------------
    def _col(self, name: str | None) -> Any:
        if name is not None:
            return self.database[name]
        if self._collection_name is not None:
            return self.database[self._collection_name]
        raise ValueError("no collection specified; pass collection= or set a default")

    def collection(self, name: str | None = None) -> Any:
        return self._col(name)

    def _store(self, name: str | None = None) -> H3DocumentStore:
        if name is None and self.store is not None:
            return self.store
        return H3DocumentStore(
            self._col(name),
            self.config,
            chunk_size=self._chunk_size,
            max_workers=self._max_workers,
        )

    def close(self) -> None:
        if getattr(self, "_owns_client", False):
            self._client.close()

    # -- H3 core (database-independent) ------------------------------------
    def latlng_to_cell(self, lat: float, lng: float, resolution: int) -> str:
        return core.latlng_to_cell(lat, lng, resolution)

    def cell_to_latlng(self, cell: str) -> tuple[float, float]:
        return core.cell_to_latlng(cell)

    def cell_to_boundary(self, cell: str) -> list[tuple[float, float]]:
        return list(core.cell_to_boundary(cell))

    def cell_to_center(self, cell: str) -> tuple[float, float]:
        return core.cell_to_center(cell)

    def is_valid_cell(self, cell: str) -> bool:
        return core.is_valid_cell(cell)

    def get_resolution(self, cell: str) -> int:
        return core.get_resolution(cell)

    def cell_area(self, cell: str, unit: str = "km^2") -> float:
        return core.cell_area(cell, unit)

    def edge_length(self, cell: str, unit: str = "km") -> float:
        return core.edge_length(cell, unit)

    def cell_to_parent(self, cell: str, parent_res: int) -> str:
        return core.cell_to_parent(cell, parent_res)

    def cell_to_children(self, cell: str, child_res: int) -> list[str]:
        return list(core.cell_to_children(cell, child_res))

    def grid_disk(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_disk(cell, k))

    def grid_ring(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_ring(cell, k))

    def grid_distance(self, origin: str, target: str) -> int:
        return core.grid_distance(origin, target)

    def grid_path(self, origin: str, target: str) -> list[str]:
        return list(core.grid_path_cells(origin, target))

    def neighbors(self, cell: str, k: int = 1) -> list[str]:
        return list(core.grid_disk(cell, k))

    def compact_cells(self, cells: Iterable[str]) -> list[str]:
        return core.compact_cells(cells)

    def uncompact_cells(self, cells: Iterable[str], resolution: int) -> list[str]:
        return core.uncompact_cells(cells, resolution)

    # -- geometry -----------------------------------------------------------
    def polygon_to_cells(
        self, geojson: Mapping[str, Any] | Sequence[Any], resolution: int
    ) -> list[str]:
        return geometry.polygon_to_cells(geojson, resolution)

    def cells_to_geojson(self, cells: Iterable[str]) -> dict[str, Any]:
        return geometry.cells_to_geojson(cells)

    def cell_to_geojson(self, cell: str) -> dict[str, Any]:
        return geometry.cell_to_geojson(cell)

    def cells_in_radius(
        self, lat: float, lng: float, radius_km: float, resolution: int, *, exact: bool = True
    ) -> list[str]:
        return geometry.cells_in_radius(lat, lng, radius_km, resolution, exact=exact)

    # -- storage ------------------------------------------------------------
    def insert_one(
        self, document: Mapping[str, Any], *, collection: str | None = None, **coords: Any
    ) -> Any:
        return self._store(collection).insert_one(document, **coords)

    def insert_many(
        self,
        documents: Sequence[Mapping[str, Any]],
        *,
        collection: str | None = None,
        ordered: bool = False,
    ) -> Any:
        return self._store(collection).insert_many(documents, ordered=ordered)

    def upsert_many(
        self,
        documents: Sequence[Mapping[str, Any]],
        *,
        collection: str | None = None,
        key_field: str = "_id",
    ) -> Any:
        return self._store(collection).upsert_many(documents, key_field=key_field)

    def update_one(
        self,
        filter_doc: Mapping[str, Any],
        update: Mapping[str, Any],
        *,
        collection: str | None = None,
        upsert: bool = True,
        lat: float | None = None,
        lng: float | None = None,
    ) -> Any:
        return self._store(collection).update_one(
            filter_doc, update, upsert=upsert, lat=lat, lng=lng
        )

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
        """Create a compound ``(h3.rN, *extra_fields)`` index for filtered queries."""
        return self.index_manager(collection).filtered_index(resolution, extra_fields)

    def explain(
        self,
        filter_doc: Mapping[str, Any],
        *,
        collection: str | None = None,
        projection: Mapping[str, Any] | None = None,
    ) -> Any:
        """Return the query plan for a filter (verify index usage in production)."""
        return self._col(collection).find(filter_doc, projection).explain()

    # -- queries ------------------------------------------------------------
    def _find(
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
        return list(cur)

    def find_iter(
        self,
        filter_doc: Mapping[str, Any],
        *,
        collection: str | None = None,
        projection: Mapping[str, Any] | None = None,
        sort: Sequence[tuple[str, int]] | None = None,
        batch_size: int = 1000,
    ) -> Any:
        """Return a cursor for streaming large result sets without materializing."""
        cur = self._col(collection).find(filter_doc, projection)
        if sort:
            cur = cur.sort(list(sort))
        if batch_size:
            cur = cur.batch_size(batch_size)
        return cur

    def find_in_cell(
        self, cell: str, *, collection: str | None = None, resolution: int | None = None, **kw: Any
    ) -> list[dict[str, Any]]:
        return self._find(
            self.queries.in_cell(cell, resolution), collection=collection, **self._find_kw(kw)
        )

    def find_in_cells(
        self, cells: Iterable[str], resolution: int, *, collection: str | None = None, **kw: Any
    ) -> list[dict[str, Any]]:
        return self._find_cells(list(cells), resolution, collection=collection, kw=kw)

    def _find_cells(
        self,
        cells: Sequence[str],
        resolution: int,
        *,
        collection: str | None,
        kw: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        """Find docs for a cell set, chunking large sets to bound ``$in`` size.

        Chunking is skipped when a ``limit``/``skip`` is supplied so pagination
        semantics stay exact.
        """
        find_kw = self._find_kw(kw)
        size = self.config.max_in_cells
        if len(cells) <= size or find_kw["limit"] is not None or find_kw["skip"]:
            return self._find(
                self.queries.in_cells(cells, resolution), collection=collection, **find_kw
            )
        out: list[dict[str, Any]] = []
        for i in range(0, len(cells), size):
            chunk = cells[i : i + size]
            out.extend(
                self._find(
                    self.queries.in_cells(chunk, resolution), collection=collection, **find_kw
                )
            )
        return out

    def find_nearby(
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
        if use_geo:
            flt = self.queries.radius_geo(lat, lng, radius_km)
        else:
            flt = self.queries.radius_h3(lat, lng, radius_km, resolution)
        return self._find(
            flt,
            collection=collection,
            limit=limit,
            skip=skip,
            projection=projection,
            sort=None,
            hint=hint,
        )

    def find_nearest(
        self,
        lat: float,
        lng: float,
        *,
        collection: str | None = None,
        limit: int = 10,
        max_distance_km: float | None = None,
        projection: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """True nearest documents via server-side ``$near`` (requires 2dsphere).

        Ranking and optional ``$maxDistance`` are done by MongoDB, not client-side.
        """
        near: dict[str, Any] = {
            "$geometry": {"type": "Point", "coordinates": [float(lng), float(lat)]}
        }
        if max_distance_km is not None:
            near["$maxDistance"] = max_distance_km * 1000.0
        flt = {self.config.location_field: {"$near": near}}
        return self._find(
            flt, collection=collection, limit=limit, skip=0, projection=projection, sort=None
        )

    def find_in_polygon(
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
        return self._find(flt, collection=collection, **self._find_kw(kw))

    def find_by_parent(
        self, parent_cell: str, resolution: int, *, collection: str | None = None, **kw: Any
    ) -> list[dict[str, Any]]:
        children = core.cell_to_children(parent_cell, resolution)
        return self._find_cells(children, resolution, collection=collection, kw=kw)

    # -- aggregations -------------------------------------------------------
    def _agg(
        self, pipeline: Sequence[Mapping[str, Any]], collection: str | None
    ) -> list[dict[str, Any]]:
        return list(self._col(collection).aggregate(list(pipeline)))

    def aggregate_by_cell(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
        extra_group: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return self._agg(
            self.aggregations.group_by_cell(resolution, match=match, extra_group=extra_group),
            collection,
        )

    def count_per_cell(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return self._agg(self.aggregations.count_per_cell(resolution, match=match), collection)

    def sum_per_cell(
        self,
        resolution: int,
        field: str,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return self._agg(self.aggregations.sum_per_cell(resolution, field, match=match), collection)

    def avg_per_cell(
        self,
        resolution: int,
        field: str,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return self._agg(self.aggregations.avg_per_cell(resolution, field, match=match), collection)

    def density(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return self._agg(self.aggregations.density(resolution, match=match), collection)

    def heatmap(
        self,
        resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return ``[{cell, lat, lng, weight}]`` (cell centers resolved client-side)."""
        rows = self._agg(self.aggregations.heatmap(resolution, match=match), collection)
        out = []
        for row in rows:
            cell = row.get("_id")
            if cell is None:
                continue
            lat, lng = core.cell_to_latlng(cell)
            out.append({"cell": cell, "lat": lat, "lng": lng, "weight": row.get("count", 0)})
        return out

    def hierarchical(
        self,
        coarse_resolution: int,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return self._agg(self.aggregations.hierarchical(coarse_resolution, match=match), collection)

    def time_series(
        self,
        resolution: int,
        time_field: str,
        *,
        collection: str | None = None,
        match: Mapping[str, Any] | None = None,
        interval: str = "1 hour",
    ) -> list[dict[str, Any]]:
        return self._agg(
            self.aggregations.time_series(resolution, time_field, match=match, interval=interval),
            collection,
        )

    @staticmethod
    def _find_kw(kw: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "limit": kw.get("limit"),
            "skip": kw.get("skip", 0),
            "projection": kw.get("projection"),
            "sort": kw.get("sort"),
            "hint": kw.get("hint"),
        }
