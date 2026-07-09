"""Controlled vocabulary: canonical categorical values + aliases per dimension.

Backs entity linking (normalize a raw mention to its canonical value) and fuzzy
categorical expansion at query time ("fintech" -> payments/banking/trading), per
handoff section 5. Loaded from data/vocab/<domain>.yaml.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class VocabTerm:
    canonical: str
    dimension: str
    aliases: tuple[str, ...] = ()

    def all_forms(self) -> tuple[str, ...]:
        return (self.canonical, *self.aliases)


@dataclass(frozen=True)
class Vocabulary:
    domain: str
    terms: tuple[VocabTerm, ...]

    def for_dimension(self, dimension: str) -> list[VocabTerm]:
        return [t for t in self.terms if t.dimension == dimension]

    def normalize(self, raw: str, dimension: str | None = None) -> VocabTerm | None:
        """Link a raw mention to its canonical term (case-insensitive form match)."""
        needle = raw.strip().lower()
        for term in self.terms:
            if dimension is not None and term.dimension != dimension:
                continue
            if any(needle == form.lower() for form in term.all_forms()):
                return term
        return None

    def expand(self, value: str, dimension: str | None = None) -> set[str]:
        """All surface forms matching a value: canonical + aliases if linked,
        else the value itself (degrades to a near-miss, never a silent zero)."""
        term = self.normalize(value, dimension)
        if term is None:
            return {value.strip().lower()}
        return {form.lower() for form in term.all_forms()}


def load_vocab(domain: str, path: Path | None = None) -> Vocabulary:
    vocab_path = path or _default_path(domain)
    if not vocab_path.is_file():
        return Vocabulary(domain=domain, terms=())
    raw = yaml.safe_load(vocab_path.read_text(encoding="utf-8")) or {}
    terms: list[VocabTerm] = []
    for dimension, entries in raw.items():
        for entry in entries or []:
            terms.append(
                VocabTerm(
                    canonical=entry["canonical"],
                    dimension=dimension,
                    aliases=tuple(entry.get("aliases", [])),
                )
            )
    return Vocabulary(domain=domain, terms=tuple(terms))


def _default_path(domain: str) -> Path:
    # src/semrag/domains/vocab.py -> repo root is three parents up from src/semrag.
    return Path(__file__).resolve().parents[3] / "data" / "vocab" / f"{domain}.yaml"
