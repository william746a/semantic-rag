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


def test_the_role_aware_family_shares_one_chunker_and_reports_both_gradings() -> None:
    """The validity domain for every attribution in FINDINGS sections 0.1-0.4.

    Those comparisons are all inside the 133-chunk family, where chunk size is constant
    and the pre-0012 metric was therefore valid *as a measurement* - the size premium
    could not be the cause of a difference between two rungs that chunk identically.

    This started life asserting that coverage grading must preserve the family's
    ordering. It does not, and that is a result rather than a bug: on 2026-08-02, with
    A1 scored and A3 de-confounded, `role_aware` beats `baseline` on coverage
    (0.132 vs 0.122) and loses on overlap (0.217 vs 0.242). Same chunks, same sizes -
    so the disagreement is not a size artifact. The two metrics are answering different
    questions: overlap counts gold chunks retrieved, coverage weights them by how much
    of what was retrieved is actually evidence. Both are reported for exactly this
    reason, and no ordering is asserted here because neither instrument outranks the
    other by construction. See FINDINGS section 0.6.
    """
    family = ["baseline", "role_aware", "full_join", "facet_join"]
    results = run_many(family, "recruiting", k=10, budget_words=400)
    assert len({r.mean_chunk_words for r in results}) == 1, "not one chunker family"
    for r in results:
        assert r.chunk_ndcg is not None and r.chunk_ndcg_overlap is not None
        assert r.chunk_recall is not None and r.chunk_recall_overlap is not None
