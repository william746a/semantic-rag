"""B1/B2 heuristic: vocabulary-scan entity extractor + linker.

Scans source text for controlled-vocab surface forms (canonical + aliases) and for
the corpus's `... at Employer (domain):` pattern, emitting canonical entities plus
standoff mention edges. Offline fallback and ablation rung for the LLM extractor,
mirroring how HeuristicAnnotator backs LLMAnnotator (DECISIONS T004).
"""

from __future__ import annotations

import re

from semrag.domains.vocab import Vocabulary
from semrag.model import Document, Entity, EntityMention, new_id

# "Staff Engineer at PayRail (payments):" -> employer=PayRail, domain hint=payments
_EMPLOYER = re.compile(r"\bat\s+([A-Z][A-Za-z0-9]+)\s+\(([a-z][a-z\- ]*)\)")

_CANONICAL_CONF = 0.9
_ALIAS_CONF = 0.7
_EMPLOYER_CONF = 0.85


class VocabEntityExtractor:
    def __init__(self, vocab: Vocabulary) -> None:
        self._vocab = vocab

    def extract(self, doc: Document) -> tuple[list[Entity], list[EntityMention]]:
        text = doc.source_text
        entities: dict[tuple[str, str], Entity] = {}  # (canonical, type) -> Entity
        mentions: list[EntityMention] = []

        def record(canonical: str, type_: str, start: int, end: int, conf: float) -> None:
            key = (canonical, type_)
            if key not in entities:
                entities[key] = Entity(
                    entity_id=new_id("ent"),
                    canonical_name=canonical,
                    type=type_,
                    confidence=conf,
                )
            mentions.append(
                EntityMention(
                    doc_id=doc.doc_id,
                    canonical_name=canonical,
                    type=type_,
                    start=start,
                    end=end,
                    confidence=conf,
                )
            )

        # Controlled-vocab surface forms, word-boundary matched.
        for term in self._vocab.terms:
            for form, conf in [(term.canonical, _CANONICAL_CONF)] + [
                (a, _ALIAS_CONF) for a in term.aliases
            ]:
                pattern = re.compile(rf"(?<![\w.]){re.escape(form)}(?![\w-])", re.IGNORECASE)
                for m in pattern.finditer(text):
                    record(term.canonical, term.dimension, m.start(), m.end(), conf)

        # Open-valued employers, with the parenthetical as a Domain-linking hint.
        for m in _EMPLOYER.finditer(text):
            record(m.group(1), "Employer", m.start(1), m.end(1), _EMPLOYER_CONF)
            hint = self._vocab.normalize(m.group(2), "Domain")
            if hint is not None:
                record(hint.canonical, "Domain", m.start(2), m.end(2), _ALIAS_CONF)

        return list(entities.values()), mentions
