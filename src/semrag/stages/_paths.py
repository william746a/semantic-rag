"""Shared helpers for deriving structural paths and leaf elements."""

from __future__ import annotations

from semrag.model import Document, StructuralElement

LEAF_KINDS = {"Paragraph", "ListItem", "CodeBlock"}


def structural_path(doc: Document, el: StructuralElement) -> tuple[str, ...]:
    """Root-to-node labels, e.g. ("Title: Resume", "Section: Experience", "ListItem")."""
    by_id = {e.element_id: e for e in doc.structural_skeleton}
    ancestors: list[str] = []
    cursor = by_id.get(el.parent_id) if el.parent_id else None
    while cursor is not None:
        label = doc.text_of(cursor.text_ref).strip().lstrip("#").strip()
        ancestors.append(f"{cursor.kind}: {_truncate(label)}")
        cursor = by_id.get(cursor.parent_id) if cursor.parent_id else None
    ancestors.reverse()
    ancestors.append(el.kind)
    return tuple(ancestors)


def leaf_elements(doc: Document) -> list[StructuralElement]:
    return [e for e in doc.structural_skeleton if e.kind in LEAF_KINDS]


def _truncate(text: str, limit: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"
