"""Deferred store adapters. Seams reserved behind the interfaces (DECISIONS T002, 0005).

These intentionally raise NotImplementedError; they exist so the swap target is
obvious and the interface contract is pinned before the dependency is added.
"""

from __future__ import annotations

import numpy as np

from semrag.model import Entity, SearchHit, Vector


class QdrantVectorStore:
    """TODO: multi-vector-per-payload + metadata filter via Qdrant."""

    def __init__(self, *_: object, **__: object) -> None:
        raise NotImplementedError("Qdrant adapter not implemented yet; use LocalVectorStore.")

    def add(self, vectors: list[Vector]) -> None:  # pragma: no cover
        raise NotImplementedError

    def search(
        self,
        query_embedding: np.ndarray,
        k: int,
        role_filter: tuple[str, ...] | None = None,
    ) -> list[SearchHit]:  # pragma: no cover
        raise NotImplementedError

    def reset(self) -> None:  # pragma: no cover
        raise NotImplementedError


class Neo4jGraphStore:
    """TODO: Pipeline B property graph (entities + edges). Seam for DECISIONS 0006."""

    def __init__(self, *_: object, **__: object) -> None:
        raise NotImplementedError("Neo4j graph store not implemented yet (Pipeline B deferred).")

    def upsert_entities(self, entities: list[Entity]) -> None:  # pragma: no cover
        raise NotImplementedError
