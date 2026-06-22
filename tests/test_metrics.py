from __future__ import annotations

import math

from semrag.eval import metrics


def test_recall_at_k() -> None:
    ranked = ["a", "b", "c", "d"]
    assert metrics.recall_at_k(ranked, {"c"}, 3) == 1.0
    assert metrics.recall_at_k(ranked, {"d"}, 3) == 0.0
    assert metrics.recall_at_k(ranked, {"a", "d"}, 2) == 0.5


def test_reciprocal_rank() -> None:
    assert metrics.reciprocal_rank(["a", "b", "c"], {"b"}) == 0.5
    assert metrics.reciprocal_rank(["a", "b", "c"], {"z"}) == 0.0


def test_ndcg_at_k() -> None:
    # Single relevant doc at rank 2 -> 1/log2(3) normalized by ideal (rank 1).
    ndcg = metrics.ndcg_at_k(["a", "b", "c"], {"b"}, 3)
    assert math.isclose(ndcg, (1.0 / math.log2(3)), rel_tol=1e-9)
    # Relevant doc at rank 1 -> perfect.
    assert metrics.ndcg_at_k(["b", "a"], {"b"}, 2) == 1.0
