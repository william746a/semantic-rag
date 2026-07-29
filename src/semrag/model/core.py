"""Core data contracts.

Design invariants (see DECISIONS.md):
- Source text is immutable and stored once (Document is frozen).
- Annotations are standoff spans (offsets), never inline markup (Span has no text).
- Chunk text is stored once: Chunk carries a text_ref, never a text copy.
- Only vectors multiply by role (one Vector per chunk x role).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Role key used by the baseline (no rhetorical roles): a single vector per chunk.
PLAIN_ROLE = "_plain"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class TextRef(BaseModel):
    """A half-open interval [start, end) over Document.source_text."""

    model_config = ConfigDict(frozen=True)

    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _check_order(self) -> TextRef:
        if self.end < self.start:
            raise ValueError(f"TextRef end ({self.end}) < start ({self.start})")
        return self


class StructuralElement(BaseModel):
    """A parser-derived structural node (axis: structural). No model involved."""

    model_config = ConfigDict(frozen=True)

    element_id: str
    kind: str  # Title | Section | Paragraph | ListItem | Table | CodeBlock | ...
    text_ref: TextRef
    parent_id: str | None = None
    depth: int = 0


class Document(BaseModel):
    """Canonical, immutable record. Everything else references source_text by offset."""

    model_config = ConfigDict(frozen=True)

    doc_id: str
    source_text: str
    doc_type: str
    structural_skeleton: tuple[StructuralElement, ...] = ()

    def text_of(self, ref: TextRef) -> str:
        return self.source_text[ref.start : ref.end]


class Span(BaseModel):
    """A standoff rhetorical annotation. Carries offsets and a tag, never text."""

    span_id: str
    doc_id: str
    axis: str = "rhetorical"
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    tag: str
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    parent_id: str | None = None  # nesting by communicative scope

    @model_validator(mode="after")
    def _check_order(self) -> Span:
        if self.end < self.start:
            raise ValueError(f"Span end ({self.end}) < start ({self.start})")
        return self


class TemporalMeta(BaseModel):
    """Temporal + sequence anchors for a chunk (temporal design section 4.1).

    Optional on Chunk: the system degrades gracefully on documents without
    temporal metadata (temporal design section 10).
    """

    model_config = ConfigDict(frozen=True)

    doc_timestamp: datetime | None = None  # when the document was authored
    event_timestamps: tuple[datetime, ...] = ()  # times referenced inside the chunk
    intra_doc_sequence: int = 0  # position within document (0-indexed)
    intra_doc_total: int = 1  # total chunks in document
    predecessor_id: str | None = None
    successor_id: str | None = None

    def anchor_time(self) -> datetime | None:
        """Event time if referenced, else authoring time (temporal design stage 4)."""
        return self.event_timestamps[0] if self.event_timestamps else self.doc_timestamp


class Chunk(BaseModel):
    """A retrieval unit. text_ref references source_text; the chunk stores NO text copy."""

    chunk_id: str
    doc_id: str
    text_ref: TextRef
    structural_path: tuple[str, ...] = ()  # e.g. ("Section: Experience", "ListItem")
    rhetorical_roles: tuple[str, ...] = ()  # may be multiple (overlap)
    parent_chunk_id: str | None = None
    # "leaf" is a normal retrieval unit; "node" is a tree internal node (B2 rung)
    # covering its subtree's text region and retrievable only via subtree expansion.
    granularity: str = "leaf"
    temporal: TemporalMeta | None = None


class Vector:
    """One embedded (chunk x role) entry. Not a Pydantic model: holds a raw np array."""

    __slots__ = (
        "vector_id",
        "chunk_id",
        "doc_id",
        "role",
        "context_prefix",
        "embedding",
        "metadata",
    )

    def __init__(
        self,
        *,
        chunk_id: str,
        doc_id: str,
        role: str,
        context_prefix: str,
        embedding: object,  # numpy.ndarray; kept loose to avoid hard import here
        metadata: dict[str, object] | None = None,
        vector_id: str | None = None,
    ) -> None:
        self.vector_id = vector_id or new_id("vec")
        self.chunk_id = chunk_id
        self.doc_id = doc_id
        self.role = role
        self.context_prefix = context_prefix
        self.embedding = embedding
        self.metadata = metadata or {}


class SearchHit(BaseModel):
    """A scored vector-store result, mapped back to its chunk/doc/role."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    doc_id: str
    role: str
    score: float
    context_prefix: str = ""


class Entity(BaseModel):
    """Pipeline B: canonicalized categorical entity. Stored once; edges carry the
    provenance/quantitative payload (DECISIONS 0006)."""

    entity_id: str
    canonical_name: str
    type: str  # Employer | Domain | TechStack | ...
    aliases: tuple[str, ...] = ()
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)


class EntityMention(BaseModel):
    """One doc's mention of a canonical entity: a provenance edge, standoff offsets."""

    doc_id: str
    canonical_name: str
    type: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)


class FacetBundle(BaseModel):
    """A span whose facets are BOUND to one another (MISSION section 2, DECISIONS 0011).

    An `EntityMention` says a document mentions Python somewhere and that it mentions
    PayRail somewhere. That is co-presence, and it cannot distinguish five years *of
    Python* from five years at PayRail during which Python was touched once. A bundle is
    the tuple: one span, several typed facet values, and the quantity that span measures.

    Standoff like everything else - offsets into the immutable source, never a copy
    (DECISIONS 0001/0002). `facets` holds (dimension, canonical_value) pairs; a dimension
    may repeat, since one employment can name several technologies.
    """

    bundle_id: str
    doc_id: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    facets: tuple[tuple[str, str], ...] = ()
    # The measured quantity of this span. `months` is the only unit the recruiting
    # domain needs; `start_month`/`end_month` are "YYYY-MM" and support before/after
    # comparisons without re-parsing the text.
    months: int | None = None
    start_month: str | None = None
    end_month: str | None = None
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)

    @model_validator(mode="after")
    def _check_order(self) -> FacetBundle:
        if self.end < self.start:
            raise ValueError(f"FacetBundle end ({self.end}) < start ({self.start})")
        return self

    def values_of(self, dimension: str) -> tuple[str, ...]:
        return tuple(v for d, v in self.facets if d == dimension)
