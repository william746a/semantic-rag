"""Load a domain's corpus (markdown) and golden query set (YAML)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class RawDoc:
    doc_id: str
    source_text: str


@dataclass(frozen=True)
class GoldenQuery:
    query: str
    relevant_docs: tuple[str, ...]


def _repo_root() -> Path:
    # src/semrag/eval/loader.py -> repo root is three parents up from src/semrag.
    return Path(__file__).resolve().parents[3]


def data_dir() -> Path:
    return _repo_root() / "data"


def load_corpus(domain: str) -> list[RawDoc]:
    corpus_dir = data_dir() / "corpus" / domain
    if not corpus_dir.is_dir():
        raise FileNotFoundError(f"No corpus directory for domain {domain!r}: {corpus_dir}")
    docs: list[RawDoc] = []
    for path in sorted(corpus_dir.glob("*.md")):
        docs.append(RawDoc(doc_id=path.stem, source_text=path.read_text(encoding="utf-8")))
    if not docs:
        raise FileNotFoundError(f"No .md documents found in {corpus_dir}")
    return docs


def load_golden(domain: str) -> list[GoldenQuery]:
    path = data_dir() / "golden" / f"{domain}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"No golden file for domain {domain!r}: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    queries: list[GoldenQuery] = []
    for entry in raw:
        queries.append(
            GoldenQuery(
                query=entry["query"],
                relevant_docs=tuple(entry["relevant_docs"]),
            )
        )
    if not queries:
        raise ValueError(f"Golden file {path} has no queries")
    return queries
