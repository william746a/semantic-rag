"""Immutable core data model. All offsets reference Document.source_text."""

from semrag.model.artifacts import IngestArtifacts
from semrag.model.core import (
    Chunk,
    Document,
    Entity,
    SearchHit,
    Span,
    StructuralElement,
    TextRef,
    Vector,
    new_id,
)

__all__ = [
    "Chunk",
    "Document",
    "Entity",
    "IngestArtifacts",
    "SearchHit",
    "Span",
    "StructuralElement",
    "TextRef",
    "Vector",
    "new_id",
]
