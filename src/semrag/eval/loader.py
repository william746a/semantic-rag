"""Load a domain's corpus (markdown) and golden query set (YAML).

Golden schema v2 (eval-design sections 4-5), backward compatible with v1:

- query: "..."                      # required
  relevant_docs: [doc_id, ...]      # required
  bucket: A3                        # optional: axis-alignment stratum A0..A5
  gold_roles: [Evidence, Skill]     # optional: roles the query targets (scores the
                                    #   query classifier + role precision/recall)
  relevant_texts:                   # optional: gold evidence spans, given as exact
    - doc: resume_alice             #   substrings of the doc (resolved to offsets at
      text: "reduced p99 latency"   #   load time; robust to corpus reformatting)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

BUCKETS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6")


@dataclass(frozen=True)
class RawDoc:
    doc_id: str
    source_text: str


@dataclass(frozen=True)
class GoldSpan:
    doc_id: str
    text: str


@dataclass(frozen=True)
class GoldenQuery:
    query: str
    relevant_docs: tuple[str, ...]
    bucket: str | None = None  # axis-alignment stratum (A0-A5), None = unlabelled
    gold_roles: tuple[str, ...] = ()
    relevant_texts: tuple[GoldSpan, ...] = field(default=())
    # Temporal design: relevant_docs order is the gold chronological order and the
    # returned order is scored against it (Kendall's tau).
    chronological: bool = False
    # A6 (compositional, MISSION section 2): the query constrains one facet and
    # aggregates another, so the COMPLETE set of contributing spans is the answer and
    # the minimal-proof one-span-per-document policy is deliberately relaxed. Nothing
    # else may set this.
    aggregative: bool = False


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
    # v3 files are a mapping with `queries` (+ optional `duplicate_clusters`);
    # v1/v2 files are a bare list of queries.
    entries = raw.get("queries", []) if isinstance(raw, dict) else raw
    queries: list[GoldenQuery] = []
    for entry in entries:
        bucket = entry.get("bucket")
        if bucket is not None and bucket not in BUCKETS:
            raise ValueError(f"{path}: unknown bucket {bucket!r} (expected one of {BUCKETS})")
        spans = tuple(
            GoldSpan(doc_id=s["doc"], text=s["text"]) for s in entry.get("relevant_texts", [])
        )
        queries.append(
            GoldenQuery(
                query=entry["query"],
                relevant_docs=tuple(entry["relevant_docs"]),
                bucket=bucket,
                gold_roles=tuple(entry.get("gold_roles", [])),
                relevant_texts=spans,
                chronological=bool(entry.get("chronological", False)),
                aggregative=bool(entry.get("aggregative", False)),
            )
        )
    if not queries:
        raise ValueError(f"Golden file {path} has no queries")
    return queries


def load_duplicate_clusters(domain: str) -> list[set[str]]:
    """Known near-duplicate doc groups (redundancy metric); empty if unannotated."""
    path = data_dir() / "golden" / f"{domain}.yaml"
    if not path.is_file():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    if not isinstance(raw, dict):
        return []
    return [set(cluster) for cluster in raw.get("duplicate_clusters", [])]
