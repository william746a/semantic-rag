from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

import numpy as np
from pydantic import BaseModel, Field

from semrag.model import Chunk, Document, Entity, EntityMention, SearchHit, Span, Vector


class QueryConstraint(BaseModel):
    """One typed categorical constraint from query decomposition (handoff section 5).

    kind='gate' hard-filters the graph on known-presence above confidence_threshold
    (never on absence); kind='preference' becomes a soft scoring term.
    """

    raw: str
    axis: str = "categorical"
    dimension: str = ""  # e.g. Employer | Domain | TechStack
    value: str = ""
    kind: Literal["gate", "preference"] = "preference"
    weight: float = 1.0
    confidence_threshold: float = Field(ge=0.0, le=1.0, default=0.6)
    # --- Composition over bound facets (MISSION section 2, DECISIONS 0011) ---
    # `op="match"` is the original categorical behaviour and leaves everything below
    # unused. The other operators aggregate over FacetBundles, which is the thing
    # similarity search and metadata filtering cannot do.
    op: Literal["match", "sum_at_least", "max", "before"] = "match"
    months: int | None = None  # sum_at_least threshold
    before_month: str | None = None  # "YYYY-MM" for op="before"
    # Group the aggregate before comparing, and take the largest group. "at a single
    # employer" is per_group="Employer"; without it the sum spans all bundles.
    per_group: str | None = None
    # Facets that must sit on the SAME bundle as (dimension, value). This is the
    # binding: ("Domain", "fintech") here means "python AT a fintech employer", not
    # "python somewhere and fintech somewhere".
    bound_with: tuple[tuple[str, str], ...] = ()


class QueryIntent(BaseModel):
    """Output of query-side classification (handoff decision 7)."""

    raw: str
    roles: tuple[str, ...] = ()  # rhetorical roles the query is asking for
    free_text: str = ""  # residual semantic intent for the embedder
    constraints: tuple[QueryConstraint, ...] = ()  # categorical gates/preferences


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

    def embedding_of(self, chunk_id: str) -> np.ndarray | None:
        """First stored embedding for a chunk (edge building / expansion scoring)."""
        ...

    def reset(self) -> None: ...


@runtime_checkable
class QueryClassifier(Protocol):
    """Q1/Q2 (retrieval side): decompose a query into rhetorical roles + free intent."""

    def classify(self, query: str) -> QueryIntent: ...


# --- Pipeline B / query-join seams ---


@runtime_checkable
class EntityExtractor(Protocol):
    """B1/B2: extraction + linking into canonical entities with mention provenance."""

    def extract(self, doc: Document) -> tuple[list[Entity], list[EntityMention]]: ...


@runtime_checkable
class GraphStore(Protocol):
    """B3: property graph for hard filters/facets. Entities once; edges carry payload."""

    def upsert_entities(self, entities: list[Entity]) -> None: ...

    def add_mentions(self, mentions: list[EntityMention]) -> None: ...

    def docs_with(
        self, type_: str, values: set[str], min_confidence: float = 0.0
    ) -> dict[str, float]:
        """doc_id -> best mention confidence, for docs mentioning any of `values`."""
        ...

    def dimensions_known(self, doc_id: str) -> set[str]:
        """Dimensions for which this doc has any extraction (presence of knowledge)."""
        ...


class JoinResult(BaseModel):
    """Joined hits + an audit trail. Every drop carries a reason (DECISIONS 0008)."""

    hits: list[SearchHit]
    audit: list[dict[str, object]] = Field(default_factory=list)


@runtime_checkable
class QueryJoin(Protocol):
    """Q3/Q4: gate/preference join + fusion (DECISIONS 0008)."""

    def join(self, intent: QueryIntent, hits: list[SearchHit], k: int) -> JoinResult: ...
