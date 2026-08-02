"""End-to-end smoke test of the eval harness (hashing backend, no downloads)."""

from __future__ import annotations

import pytest

from semrag.eval import render_comparison, run_many


@pytest.fixture(autouse=True)
def _hashing_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")


def test_compare_runs_both_experiments() -> None:
    results = run_many(["baseline", "role_aware"], "recruiting", k=5)
    assert len(results) == 2
    names = {r.name for r in results}
    assert names == {"baseline", "role_aware"}

    role_aware = next(r for r in results if r.name == "role_aware")
    baseline = next(r for r in results if r.name == "baseline")

    assert baseline.num_docs == role_aware.num_docs > 0
    # Multi-vector-per-role means role_aware has at least as many vectors as baseline.
    assert role_aware.num_vectors >= baseline.num_vectors
    # Both produce metrics in range.
    for r in results:
        assert 0.0 <= r.recall_at_k <= 1.0
        assert 0.0 <= r.mrr <= 1.0
        assert 0.0 <= r.ndcg_at_k <= 1.0


def test_report_renders() -> None:
    results = run_many(["baseline", "role_aware"], "general", k=5)
    text = render_comparison(results)
    assert "recall@k" in text
    assert "baseline" in text
    # ROADMAP section 3.4: a table that can mix chunkers must print chunk size.
    assert "chunk_words" in text


# --- DECISIONS 0012 on the real corpus ------------------------------------------


def test_coverage_grading_removes_the_chunk_size_premium() -> None:
    """FINDINGS section 0.5 measured on the recruiting corpus, not on synthetic spans.

    `flat` (B0) chunks at ~71w against the role-aware family's ~12w. Under the old binary
    grading it out-scored every structured rung on chunk_ndcg while losing to them at doc
    level - the artifact that blocked every cross-chunker claim. Both gradings are scored
    in the same run, so this compares instruments, not embedders, and holds on the
    hashing backend as well as on MiniLM.
    """
    results = run_many(["flat", "baseline", "facet_join"], "recruiting", k=10, budget_words=400)
    by_name = {r.name: r for r in results}
    flat, baseline, facet = by_name["flat"], by_name["baseline"], by_name["facet_join"]

    assert flat.mean_chunk_words > 3 * baseline.mean_chunk_words
    assert baseline.mean_chunk_words == facet.mean_chunk_words  # same chunker, comparable

    # The defect, still reproducible under the off-switch.
    assert flat.chunk_ndcg_overlap is not None and facet.chunk_ndcg_overlap is not None
    assert flat.chunk_ndcg_overlap > facet.chunk_ndcg_overlap

    # The fix: the size premium is gone, and the doc-level ordering is recovered.
    assert flat.chunk_ndcg is not None and facet.chunk_ndcg is not None
    assert flat.chunk_ndcg < facet.chunk_ndcg
    assert flat.ndcg_at_k < facet.ndcg_at_k


def test_within_chunker_ordering_survives_the_metric_change() -> None:
    """The must-not-help column for DECISIONS 0012.

    Every attribution in FINDINGS sections 0.1-0.4 is a comparison inside the 133-chunk
    family, where chunk size is constant and the old metric was therefore valid. Grading
    by coverage must not reorder them; if it does, the new instrument is the suspect.
    """
    family = ["baseline", "role_aware", "full_join", "facet_join"]
    results = run_many(family, "recruiting", k=10, budget_words=400)
    assert len({r.mean_chunk_words for r in results}) == 1, "not one chunker family"

    def order(key: str) -> list[str]:
        return [r.name for r in sorted(results, key=lambda r: -(getattr(r, key) or 0.0))]

    assert order("chunk_ndcg") == order("chunk_ndcg_overlap")
    assert order("chunk_recall") == order("chunk_recall_overlap")
