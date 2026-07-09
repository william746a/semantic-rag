"""A3 role-aware: chunk on structure, honoring rhetorical spans as boundary
constraints, and attach the rhetorical role(s) overlapping each chunk.

The heuristic annotator emits one span per leaf, so here boundaries coincide with
structural leaves; the span boundaries still take precedence where they fall inside
a block (the override path is exercised when a richer annotator splits a block).
"""

from __future__ import annotations

from semrag.model import Chunk, Document, Span, TextRef, new_id
from semrag.stages._paths import leaf_elements, structural_path


class RoleAwareChunker:
    def __init__(self, *, single_role: bool = False, min_confidence: float = 0.0) -> None:
        # Ablation toggles (eval-design section 6): `single_role` forces a
        # single-parent labeling (tests the multi-label data-model claim);
        # `min_confidence` gates which spans the chunker honors at all.
        self._single_role = single_role
        self._min_confidence = min_confidence

    def chunk(self, doc: Document, spans: list[Span]) -> list[Chunk]:
        if self._min_confidence > 0.0:
            spans = [s for s in spans if s.confidence >= self._min_confidence]
        chunks: list[Chunk] = []
        for el in leaf_elements(doc):
            boundaries = _boundaries_within(el.text_ref.start, el.text_ref.end, spans)
            for seg_start, seg_end in boundaries:
                roles = _roles_overlapping(seg_start, seg_end, spans)
                if self._single_role and len(roles) > 1:
                    roles = roles[:1]
                chunks.append(
                    Chunk(
                        chunk_id=new_id("chunk"),
                        doc_id=doc.doc_id,
                        text_ref=TextRef(start=seg_start, end=seg_end),
                        structural_path=structural_path(doc, el),
                        rhetorical_roles=roles,
                    )
                )
        return chunks


def _boundaries_within(start: int, end: int, spans: list[Span]) -> list[tuple[int, int]]:
    """Split [start, end) at any span boundary that falls strictly inside it."""
    cuts = {start, end}
    for s in spans:
        if start < s.start < end:
            cuts.add(s.start)
        if start < s.end < end:
            cuts.add(s.end)
    ordered = sorted(cuts)
    return [(a, b) for a, b in zip(ordered, ordered[1:], strict=False) if b > a]


def _roles_overlapping(start: int, end: int, spans: list[Span]) -> tuple[str, ...]:
    roles: list[str] = []
    for s in spans:
        if s.start < end and s.end > start and s.tag not in roles:
            roles.append(s.tag)
    return tuple(roles)
