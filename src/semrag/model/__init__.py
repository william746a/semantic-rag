"""Immutable core data model. All offsets reference Document.source_text."""

from semrag.model.artifacts import IngestArtifacts
from semrag.model.core import (
    Chunk,
    Document,
    Entity,
    EntityMention,
    FacetBundle,
    SearchHit,
    Span,
    StructuralElement,
    TemporalMeta,
    TextRef,
    Vector,
    new_id,
)

__all__ = [
    "Chunk",
    "Document",
    "Entity",
    "EntityMention",
    "FacetBundle",
    "IngestArtifacts",
    "SearchHit",
    "Span",
    "StructuralElement",
    "TemporalMeta",
    "TextRef",
    "Vector",
    "new_id",
]
