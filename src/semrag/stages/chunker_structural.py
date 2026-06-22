"""A3 baseline: structural-only chunker (one chunk per leaf element, no roles).

This is the handoff step-2 baseline: parse -> chunk on structure -> embed, with no
rhetorical roles. Chunk text is stored once via text_ref (DECISIONS 0003).
"""

from __future__ import annotations

from semrag.model import Chunk, Document, Span, TextRef, new_id
from semrag.stages._paths import leaf_elements, structural_path


class StructuralChunker:
    def chunk(self, doc: Document, spans: list[Span]) -> list[Chunk]:
        chunks: list[Chunk] = []
        for el in leaf_elements(doc):
            chunks.append(
                Chunk(
                    chunk_id=new_id("chunk"),
                    doc_id=doc.doc_id,
                    text_ref=TextRef(start=el.text_ref.start, end=el.text_ref.end),
                    structural_path=structural_path(doc, el),
                    rhetorical_roles=(),
                )
            )
        return chunks
