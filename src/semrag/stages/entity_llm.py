"""B1/B2 LLM: entity extractor + linker via OpenRouter (cached, DECISIONS T004).

The model proposes (value, dimension, quote) triples for the domain's categorical
dimensions; linking normalizes each value against the controlled vocabulary and
offsets come from locating the model's quote in the source text - so mentions stay
standoff and a hallucinated quote is dropped, never invented.
"""

from __future__ import annotations

import structlog

from semrag.domains import DomainAdapter
from semrag.domains.vocab import Vocabulary
from semrag.llm import LLMClient
from semrag.model import Document, Entity, EntityMention, new_id

log = structlog.get_logger(__name__)

_SYSTEM = (
    "You are a categorical entity extractor for a retrieval system. Given a document "
    "and a list of dimensions, extract every entity mention. Reply with ONLY a JSON "
    'array like [{"value": "PayRail", "dimension": "Employer", '
    '"quote": "at PayRail (payments)", "confidence": 0.9}, ...]. '
    "The quote must be a short verbatim substring of the document containing the "
    "mention. Only use the given dimensions. confidence is your 0..1 certainty."
)


class LLMEntityExtractor:
    def __init__(self, domain: DomainAdapter, vocab: Vocabulary, llm: LLMClient) -> None:
        self._domain = domain
        self._vocab = vocab
        self._llm = llm

    def extract(self, doc: Document) -> tuple[list[Entity], list[EntityMention]]:
        dims = ", ".join(self._domain.categorical_dimensions)
        prompt = f"Dimensions: {dims}\n\nDocument ({doc.doc_id}):\n{doc.source_text}"
        raw = self._llm.complete_json(prompt, system=_SYSTEM)

        entities: dict[tuple[str, str], Entity] = {}
        mentions: list[EntityMention] = []
        if not isinstance(raw, list):
            log.warning("llm_extractor_bad_payload", doc_id=doc.doc_id, type=type(raw).__name__)
            return [], []

        allowed = set(self._domain.categorical_dimensions)
        for item in raw:
            if not isinstance(item, dict):
                continue
            value, dimension = item.get("value"), item.get("dimension")
            quote = item.get("quote")
            if not isinstance(value, str) or dimension not in allowed:
                continue
            if not isinstance(quote, str) or not quote:
                continue
            start = doc.source_text.find(quote)
            if start < 0:
                log.warning("llm_extractor_quote_missing", doc_id=doc.doc_id, quote=quote[:60])
                continue
            conf = item.get("confidence", 0.7)
            conf = min(max(float(conf), 0.0), 1.0) if isinstance(conf, int | float) else 0.7

            # Linking: normalize against the controlled vocab; unlinked values stay
            # as-is (categorical values are open) at reduced confidence.
            term = self._vocab.normalize(value, str(dimension))
            canonical = term.canonical if term else value.strip()
            if term is None and dimension != "Employer":
                conf = min(conf, 0.6)

            key = (canonical, str(dimension))
            if key not in entities:
                entities[key] = Entity(
                    entity_id=new_id("ent"),
                    canonical_name=canonical,
                    type=str(dimension),
                    confidence=conf,
                )
            mentions.append(
                EntityMention(
                    doc_id=doc.doc_id,
                    canonical_name=canonical,
                    type=str(dimension),
                    start=start,
                    end=start + len(quote),
                    confidence=conf,
                )
            )
        return list(entities.values()), mentions
