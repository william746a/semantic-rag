"""A2 (rhetorical): LLM-backed standoff annotator.

Drop-in replacement for HeuristicAnnotator behind the same Annotator protocol.
The model never emits offsets or rewrites text: leaf structural elements are sent as a
numbered list and the model only assigns a closed-set tag + confidence per index. The
offsets come from the parser-derived skeleton, so annotation stays standoff by
construction (DECISIONS 0001) and a hallucinated index/tag degrades to the default tag
rather than corrupting spans.
"""

from __future__ import annotations

import structlog

from semrag.domains import DomainAdapter
from semrag.llm import LLMClient
from semrag.model import Document, Span, StructuralElement, new_id

log = structlog.get_logger(__name__)

_LEAF_KINDS = {"Paragraph", "ListItem", "CodeBlock"}

_SYSTEM = (
    "You are a rhetorical-role annotator for a retrieval system. For each numbered "
    "passage, decide what the passage is DOING communicatively and assign every tag "
    "from the closed tag set that applies - usually one, at most three. A passage that "
    "both demonstrates a capability and quantifies an outcome carries both tags. "
    "Reply with ONLY a JSON array like "
    '[{"i": 0, "tags": ["<Tag>"], "confidence": 0.9}, ...] covering every index once. '
    "confidence is your 0..1 certainty. Never invent tags outside the set."
)
_MAX_TAGS = 3


class LLMAnnotator:
    def __init__(self, domain: DomainAdapter, llm: LLMClient) -> None:
        self._domain = domain
        self._llm = llm

    def annotate(self, doc: Document) -> list[Span]:
        leaves = [el for el in doc.structural_skeleton if el.kind in _LEAF_KINDS]
        if not leaves:
            return []
        assignments = self._classify(doc, leaves)
        spans: list[Span] = []
        for i, el in enumerate(leaves):
            tagged = assignments.get(i) or [(self._domain.default_tag, 0.3)]
            # One span per assigned tag, all leaf-width: overlapping spans are what
            # produce a multi-role chunk (see annotator_heuristic for why not tiling).
            for tag, confidence in tagged:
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

    def _classify(
        self, doc: Document, leaves: list[StructuralElement]
    ) -> dict[int, list[tuple[str, float]]]:
        tags = ", ".join(self._domain.rhetorical_tags)
        numbered = "\n".join(
            f"[{i}] ({el.kind}) {doc.text_of(el.text_ref).strip()}" for i, el in enumerate(leaves)
        )
        prompt = (
            f"Document type: {self._domain.name}\nClosed tag set: {tags}\n\nPassages:\n{numbered}"
        )
        raw = self._llm.complete_json(prompt, system=_SYSTEM)

        allowed = set(self._domain.rhetorical_tags)
        out: dict[int, list[tuple[str, float]]] = {}
        if not isinstance(raw, list):
            log.warning("llm_annotator_bad_payload", doc_id=doc.doc_id, type=type(raw).__name__)
            return out
        for item in raw:
            if not isinstance(item, dict):
                continue
            i = item.get("i")
            if not isinstance(i, int) or not (0 <= i < len(leaves)):
                continue
            # `tags` is the current contract; `tag` is accepted so cached replies from
            # the single-label prompt still parse.
            raw_tags = item.get("tags", item.get("tag"))
            candidates = raw_tags if isinstance(raw_tags, list) else [raw_tags]
            conf = item.get("confidence", 0.7)
            conf = float(conf) if isinstance(conf, int | float) else 0.7
            conf = min(max(conf, 0.0), 1.0)
            tagged: list[tuple[str, float]] = []
            for tag in candidates[:_MAX_TAGS]:
                if tag not in allowed:
                    log.warning("llm_annotator_unknown_tag", doc_id=doc.doc_id, tag=tag)
                    continue
                if any(tag == t for t, _ in tagged):
                    continue
                tagged.append((str(tag), conf))
            if tagged:
                out[i] = tagged
        return out
