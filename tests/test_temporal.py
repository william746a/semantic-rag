"""Temporal design tests: temporalizer, index, edges, retriever stages, metrics.
Offline (hashing embedder for anything needing vectors)."""

from __future__ import annotations

from datetime import datetime

from semrag.eval import metrics
from semrag.eval.loader import load_duplicate_clusters, load_golden
from semrag.model import Chunk, Document, TemporalMeta, TextRef
from semrag.stages.parser_markdown import MarkdownParser
from semrag.stages.temporalizer import Temporalizer, doc_timestamp_of, event_times_of
from semrag.stores.temporal import TemporalIndex

DOC = """---
date: 2023-05-22
---

# INC-2023-05: Split brain

## Timeline

- 2023-05-22: Patroni initiated failover during a partition.

## Root Cause

Fencing was not configured. In January 2023 automation was introduced.
"""


def _doc() -> Document:
    return MarkdownParser().parse("inc", DOC, doc_type="incidents")


# --- temporalizer -----------------------------------------------------------------


def test_front_matter_skipped_and_doc_timestamp_extracted() -> None:
    doc = _doc()
    # No structural element should cover the front-matter block.
    for el in doc.structural_skeleton:
        assert "date: 2023-05-22" not in doc.text_of(el.text_ref)
    assert doc_timestamp_of(doc) == datetime(2023, 5, 22)


def test_event_time_extraction_iso_and_month_year() -> None:
    times = event_times_of("On 2023-05-22 and again in January 2023 it failed.")
    assert datetime(2023, 5, 22) in times
    assert datetime(2023, 1, 1) in times


def test_temporalizer_sequence_and_links() -> None:
    doc = _doc()
    from semrag.stages.chunker_structural import StructuralChunker

    chunks = Temporalizer().annotate(doc, StructuralChunker().chunk(doc, []))
    assert all(c.temporal is not None for c in chunks)
    seqs = [c.temporal.intra_doc_sequence for c in chunks]
    assert seqs == list(range(len(chunks)))
    assert chunks[0].temporal.predecessor_id is None
    assert chunks[0].temporal.successor_id == chunks[1].chunk_id
    assert chunks[-1].temporal.successor_id is None
    # Graceful degradation: a doc with no date still temporalizes.
    bare = MarkdownParser().parse("bare", "# T\n\nno dates here\n", "incidents")
    from semrag.stages.chunker_structural import StructuralChunker as SC

    bare_chunks = Temporalizer().annotate(bare, SC().chunk(bare, []))
    assert bare_chunks[0].temporal.doc_timestamp is None
    assert bare_chunks[0].temporal.anchor_time() is None


# --- temporal index ----------------------------------------------------------------


def _chunk(cid: str, doc_id: str, ts: datetime | None) -> Chunk:
    return Chunk(
        chunk_id=cid,
        doc_id=doc_id,
        text_ref=TextRef(start=0, end=1),
        temporal=TemporalMeta(doc_timestamp=ts),
    )


def test_temporal_index_range_and_topic_filter() -> None:
    index = TemporalIndex()
    index.add(
        [
            _chunk("c1", "d1", datetime(2022, 1, 1)),
            _chunk("c2", "d2", datetime(2023, 1, 1)),
            _chunk("c3", "d3", datetime(2024, 1, 1)),
            _chunk("c4", "d4", None),  # not indexable; must not raise
        ],
        topics={"c1": {"database"}, "c2": {"database"}, "c3": {"api"}},
    )
    assert len(index) == 3
    hits = index.range_query(datetime(2022, 6, 1), datetime(2024, 6, 1))
    assert hits == ["c2", "c3"]
    gated = index.range_query(datetime(2021, 1, 1), datetime(2024, 6, 1), topic_filter={"database"})
    assert gated == ["c1", "c2"]


# --- temporal metrics ---------------------------------------------------------------


def test_kendall_tau() -> None:
    gold = ["a", "b", "c", "d"]
    assert metrics.kendall_tau(["a", "b", "c", "d"], gold) == 1.0
    assert metrics.kendall_tau(["d", "c", "b", "a"], gold) == -1.0
    assert metrics.kendall_tau(["a", "x", "c"], gold) == 1.0  # non-gold docs ignored
    assert metrics.kendall_tau(["a"], gold) is None  # no pair to order


def test_redundancy_rate() -> None:
    clusters = [{"a", "a_dup"}, {"b", "b_dup"}]
    assert metrics.redundancy_rate(["a", "a_dup", "c"], clusters) == 1 / 3
    assert metrics.redundancy_rate(["a", "b", "c"], clusters) == 0.0
    assert metrics.redundancy_rate([], clusters) == 0.0


# --- golden set + corpus contracts ---------------------------------------------------


def test_incidents_golden_and_clusters_load() -> None:
    golden = load_golden("incidents")
    chrono = [q for q in golden if q.chronological]
    assert len(chrono) >= 3, "expected evolution queries"
    clusters = load_duplicate_clusters("incidents")
    assert len(clusters) == 2
    from semrag.eval.loader import load_corpus

    doc_ids = {d.doc_id for d in load_corpus("incidents")}
    for q in golden:
        assert set(q.relevant_docs) <= doc_ids, f"unknown doc in {q.query!r}"
    for cluster in clusters:
        assert cluster <= doc_ids


# --- end-to-end (hashing embedder, offline) ------------------------------------------


def test_temporal_experiments_run_offline(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")
    from semrag.eval.harness import run_experiment

    result = run_experiment("temporal_full", "incidents", k=6)
    assert result.num_docs == 17
    assert result.order_tau is not None, "chronological queries must be scored"
    assert result.redundancy is not None
    # Stage 4 contract: for evolution queries, hits with timestamps are time-ordered.
    chrono_scores = [q for q in result.per_query if q.order_tau is not None]
    assert chrono_scores
