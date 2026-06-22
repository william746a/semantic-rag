"""Immutable core data model. All offsets reference Document.source_text."""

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
    "SearchHit",
    "Span",
    "StructuralElement",
    "TextRef",
    "Vector",
    "new_id",
]
