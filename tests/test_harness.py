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
