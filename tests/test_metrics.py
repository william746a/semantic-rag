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


# --- Chunk-level relevance -----------------------------------------------------


def test_chunk_relevance_flags_overlap_only_within_the_same_doc() -> None:
    gold = [("d1", 10, 20)]
    retrieved = [("d1", 15, 25), ("d2", 10, 20), ("d1", 30, 40)]
    assert metrics.chunk_relevance(retrieved, gold) == [True, False, False]


def test_chunk_ndcg_rewards_ranking_gold_chunks_first() -> None:
    early = metrics.chunk_ndcg_at_k([True, False, False], n_gold=1, k=3)
    late = metrics.chunk_ndcg_at_k([False, False, True], n_gold=1, k=3)
    assert early == 1.0
    assert late < early


def test_chunk_recall_counts_gold_spans_covered() -> None:
    gold = [("d1", 0, 10), ("d1", 50, 60), ("d2", 0, 10)]
    retrieved = [("d1", 5, 15), ("d2", 0, 5)]
    assert math.isclose(metrics.chunk_recall_at_k(retrieved, gold, k=10), 2 / 3)


def test_chunk_precision_is_the_dead_weight_metric() -> None:
    assert metrics.chunk_precision_at_k([True, False, False, False], k=4) == 0.25
    assert metrics.chunk_precision_at_k([], k=4) == 0.0
