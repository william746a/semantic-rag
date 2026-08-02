"""IngestArtifacts: the in-memory output of an ingest pass.

Retrievers that need more than the vector store (tree expansion to child chunks,
role lookups for metrics, temporal predecessor/successor walks) receive this next to
the store. It only holds references (Documents + Chunks); chunk text stays addressed
by offset per DECISIONS 0002/0003.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from semrag.model.core import Chunk, Document, Span


@dataclass
class IngestArtifacts:
    docs: dict[str, Document] = field(default_factory=dict)
    chunks: dict[str, Chunk] = field(default_factory=dict)
    spans: dict[str, list[Span]] = field(default_factory=dict)  # doc_id -> spans
    _children: dict[str, list[str]] | None = field(default=None, repr=False)

    def add(self, doc: Document, spans: list[Span], chunks: list[Chunk]) -> None:
        self.docs[doc.doc_id] = doc
        self.spans[doc.doc_id] = spans
        for c in chunks:
            self.chunks[c.chunk_id] = c
        self._children = None  # invalidate the lazy parent->children map

    def text_of_chunk(self, chunk_id: str) -> str:
        chunk = self.chunks[chunk_id]
        return self.docs[chunk.doc_id].text_of(chunk.text_ref)

    def roles_of_chunk(self, chunk_id: str) -> tuple[str, ...]:
        return self.chunks[chunk_id].rhetorical_roles

    def chunk_covering(self, doc_id: str, start: int, end: int) -> str | None:
        """The chunk with the largest overlap of (start, end) in `doc_id`; None if any.

        Standoff annotations address the source by offset, so anything that starts from a
        span - a facet bundle, a gold evidence text - needs this to get back to a
        retrieval unit. Largest overlap rather than "contains", because chunk boundaries
        and annotation boundaries are set by different rules and need not nest.
        """
        best: str | None = None
        best_overlap = 0
        for chunk_id, chunk in self.chunks.items():
            if chunk.doc_id != doc_id:
                continue
            overlap = min(end, chunk.text_ref.end) - max(start, chunk.text_ref.start)
            if overlap > best_overlap:
                best, best_overlap = chunk_id, overlap
        return best

    def children_of(self, chunk_id: str) -> list[Chunk]:
        if self._children is None:
            children: dict[str, list[str]] = {}
            for c in self.chunks.values():
                if c.parent_chunk_id is not None:
                    children.setdefault(c.parent_chunk_id, []).append(c.chunk_id)
            self._children = children
        return [self.chunks[cid] for cid in self._children.get(chunk_id, [])]
