"""A2 (rhetorical): heuristic standoff annotator.

Emits {start, end, tag, confidence} spans over leaf structural elements using the
domain's closed rule set. Rule-based first; an LLM annotator can replace this behind
the same Annotator interface. Annotations are standoff only (DECISIONS 0001).
"""

from __future__ import annotations

from semrag.domains import DomainAdapter
from semrag.model import Document, Span, new_id

_LEAF_KINDS = {"Paragraph", "ListItem", "CodeBlock"}


class HeuristicAnnotator:
    def __init__(self, domain: DomainAdapter) -> None:
        self._domain = domain

    def annotate(self, doc: Document) -> list[Span]:
        spans: list[Span] = []
        for el in doc.structural_skeleton:
            if el.kind not in _LEAF_KINDS:
                continue
            text = doc.text_of(el.text_ref)
            tag, confidence = self._classify(text)
            spans.append(
                Span(
                    span_id=new_id("span"),
                    doc_id=doc.doc_id,
                    axis="rhetorical",
                    start=el.text_ref.start,
                    end=el.text_ref.end,
                    tag=tag,
                    confidence=confidence,
                )
            )
        return spans

    def _classify(self, text: str) -> tuple[str, float]:
        best_tag = self._domain.default_tag
        best_conf = 0.3
        for rule in self._domain.annotation_rules:
            if rule.pattern.search(text) and rule.confidence > best_conf:
                best_tag, best_conf = rule.tag, rule.confidence
        return best_tag, best_conf
