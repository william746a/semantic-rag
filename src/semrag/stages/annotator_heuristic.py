"""A2 (rhetorical): heuristic standoff annotator.

Emits {start, end, tag, confidence} spans over leaf structural elements using the
domain's closed rule set. Rule-based first; an LLM annotator can replace this behind
the same Annotator interface. Annotations are standoff only (DECISIONS 0001).

Multi-label by default (DECISIONS 0009). A passage routinely does more than one thing
- "led the migration to a sharded Postgres design, reducing p99 latency by 42%" is
Evidence *and* Skill - and the whole multi-vector-per-role design assumes a chunk can
carry several roles. Every matching rule therefore emits its own leaf-width span, and
the spans deliberately OVERLAP rather than tile: RoleAwareChunker splits leaves at span
boundaries, so tiling spans would yield more single-role chunks, the opposite of the
intent. `multi_label=False` restores the old argmax behaviour as an ablation rung.
"""

from __future__ import annotations

from semrag.domains import DomainAdapter
from semrag.domains.vocab import Vocabulary
from semrag.model import Document, Span, new_id

_LEAF_KINDS = {"Paragraph", "ListItem", "CodeBlock"}

# Confidence for a role inferred from an entity mention rather than a lexical rule.
# Below every declaration rule: demonstrating a role is weaker evidence than stating it.
MENTION_CONFIDENCE = 0.6


class HeuristicAnnotator:
    def __init__(
        self,
        domain: DomainAdapter,
        *,
        multi_label: bool = True,
        vocab: Vocabulary | None = None,
    ) -> None:
        self._domain = domain
        self._multi_label = multi_label
        # Only used when the domain declares a mention_role/mention_dimension pair.
        self._mention_forms: tuple[str, ...] = ()
        if vocab is not None and domain.mention_role and domain.mention_dimension:
            forms: set[str] = set()
            for term in vocab.for_dimension(domain.mention_dimension):
                forms.update(f.lower() for f in term.all_forms() if f)
            self._mention_forms = tuple(sorted(forms, key=len, reverse=True))

    def annotate(self, doc: Document) -> list[Span]:
        spans: list[Span] = []
        for el in doc.structural_skeleton:
            if el.kind not in _LEAF_KINDS:
                continue
            text = doc.text_of(el.text_ref)
            for tag, confidence in self._classify(text):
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

    def _classify(self, text: str) -> list[tuple[str, float]]:
        """All roles this passage plays, strongest first. Never empty."""
        best: dict[str, float] = {}
        for rule in self._domain.annotation_rules:
            if rule.pattern.search(text):
                best[rule.tag] = max(best.get(rule.tag, 0.0), rule.confidence)
        mention_role = self._domain.mention_role
        if mention_role and self._mention_forms and self._mentions_entity(text):
            best[mention_role] = max(best.get(mention_role, 0.0), MENTION_CONFIDENCE)
        if not best:
            return [(self._domain.default_tag, 0.3)]
        ranked = sorted(best.items(), key=lambda kv: (-kv[1], kv[0]))
        return ranked if self._multi_label else ranked[:1]

    def _mentions_entity(self, text: str) -> bool:
        padded = f" {' '.join(text.lower().split())} "
        return any(f" {form} " in padded or f" {form}," in padded for form in self._mention_forms)
