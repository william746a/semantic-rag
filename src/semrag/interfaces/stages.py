from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from pydantic import BaseModel

from semrag.model import Chunk, Document, Entity, SearchHit, Span, Vector


class QueryIntent(BaseModel):
    """Output of query-side classification (handoff decision 7)."""

    raw: str
    roles: tuple[str, ...] = ()  # rhetorical roles the query is asking for
    free_text: str = ""  # residual semantic intent for the embedder


@runtime_checkable
class EmbeddingModel(Protocol):
    """A text -> vector model. Shared by ingest embedders and the query retriever."""

    @property
    def dim(self) -> int: ...

    @property
    def name(self) -> str: ...

    def encode(self, texts: list[str]) -> np.ndarray:
        """Return an (len(texts), dim) float32 array of L2-normalized vectors."""
        ...


@runtime_checkable
class SourceParser(Protocol):
    """A1: derive the structural skeleton from raw text (no model)."""

    def parse(self, doc_id: str, source_text: str, doc_type: str) -> Document: ...


@runtime_checkable
class Annotator(Protocol):
    """A2: emit standoff rhetorical spans over the structural frame."""

    def annotate(self, doc: Document) -> list[Span]: ...


@runtime_checkable
class Chunker(Protocol):
    """A3: produce chunks; may honor spans as hard boundary constraints."""

    def chunk(self, doc: Document, spans: list[Span]) -> list[Chunk]: ...


@runtime_checkable
class RoleEmbedder(Protocol):
    """A4: emit one Vector per (chunk x role), optionally path-prefixed."""

    def embed(self, doc: Document, chunks: list[Chunk], model: EmbeddingModel) -> list[Vector]: ...


@runtime_checkable
class VectorStore(Protocol):
    """Swappable vector store. Local numpy first; Qdrant/Weaviate later."""

    def add(self, vectors: list[Vector]) -> None: ...

    def search(
        self,
        query_embedding: np.ndarray,
        k: int,
        role_filter: tuple[str, ...] | None = None,
    ) -> list[SearchHit]: ...

    def reset(self) -> None: ...


@runtime_checkable
class QueryClassifier(Protocol):
    """Q1/Q2 (retrieval side): decompose a query into rhetorical roles + free intent."""

    def classify(self, query: str) -> QueryIntent: ...


# --- Deferred Pipeline B / query-join seams (declared, not implemented yet) ---


@runtime_checkable
class EntityExtractor(Protocol):
    """B1/B2 (deferred): NER + linking into canonical entities. Seam reserved."""

    def extract(self, doc: Document) -> list[Entity]: ...


@runtime_checkable
class GraphStore(Protocol):
    """B3 (deferred): property graph for hard filters/facets. Seam reserved."""

    def upsert_entities(self, entities: list[Entity]) -> None: ...


@runtime_checkable
class QueryJoin(Protocol):
    """Q3/Q4 (deferred): gate/preference join + fusion. Seam reserved (DECISIONS 0008)."""

    def join(self, intent: QueryIntent, hits: list[SearchHit]) -> list[SearchHit]: ...
