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
    assert metrics.chunk_relevance(retrieved, gold, "overlap") == [1.0, 0.0, 0.0]


def test_chunk_ndcg_rewards_ranking_gold_chunks_first() -> None:
    early = metrics.chunk_ndcg_at_k([1.0, 0.0, 0.0], n_gold=1, k=3)
    late = metrics.chunk_ndcg_at_k([0.0, 0.0, 1.0], n_gold=1, k=3)
    assert early == 1.0
    assert late < early


def test_chunk_recall_counts_gold_spans_covered() -> None:
    gold = [("d1", 0, 10), ("d1", 50, 60), ("d2", 0, 10)]
    retrieved = [("d1", 5, 15), ("d2", 0, 5)]
    assert math.isclose(metrics.chunk_recall_at_k(retrieved, gold, k=10), 2 / 3)


def test_chunk_precision_is_the_dead_weight_metric() -> None:
    assert metrics.chunk_precision_at_k([1.0, 0.0, 0.0, 0.0], k=4) == 0.25
    assert metrics.chunk_precision_at_k([], k=4) == 0.0


# --- DECISIONS 0012: graded coverage, and the defect it exists to fix -----------


def test_a_large_chunk_no_longer_earns_a_small_chunks_credit() -> None:
    """FINDINGS section 0.5, stated as an assertion.

    Two chunks contain the SAME gold span; one is six times the size. Under the old
    binary metric they scored identically, which is how `flat` (71.4w chunks) out-scored
    every structured rung (12.4w) on an instrument that could not see chunk size.
    """
    gold = [("d1", 100, 130)]  # a 30-char gold span
    small = [("d1", 95, 155)]  # 60 chars: half of it is evidence
    large = [("d1", 0, 360)]  # 360 chars: the span is 8% of it

    assert metrics.chunk_relevance(small, gold, "overlap") == metrics.chunk_relevance(
        large, gold, "overlap"
    )
    small_gain = metrics.chunk_relevance(small, gold)[0]
    large_gain = metrics.chunk_relevance(large, gold)[0]
    assert small_gain > large_gain
    assert metrics.chunk_ndcg_at_k(
        metrics.chunk_relevance(small, gold), 1, 10
    ) > metrics.chunk_ndcg_at_k(metrics.chunk_relevance(large, gold), 1, 10)


def test_coverage_gain_is_the_share_of_the_chunk_that_is_evidence() -> None:
    gold = [("d1", 10, 20)]
    assert metrics.chunk_relevance([("d1", 10, 20)], gold) == [1.0]  # chunk IS the gold
    assert metrics.chunk_relevance([("d1", 10, 30)], gold) == [0.5]  # half padding
    assert metrics.chunk_relevance([("d1", 15, 25)], gold) == [0.5]  # half outside
    assert metrics.chunk_relevance([("d1", 30, 40)], gold) == [0.0]  # disjoint


def test_overlapping_gold_spans_do_not_double_count() -> None:
    """Gold spans overlap rather than tile (DECISIONS 0009), so a naive sum exceeds 1.0."""
    gold = [("d1", 0, 10), ("d1", 5, 15)]
    assert metrics.chunk_relevance([("d1", 0, 20)], gold) == [0.75]
    assert metrics.chunk_relevance([("d1", 0, 15)], gold) == [1.0]


def test_graded_ndcg_reduces_to_the_binary_metric_when_chunks_match_gold() -> None:
    """The transition guarantee: an exactly-covering chunker scores what it used to."""
    gold = [("d1", 0, 10), ("d1", 20, 30)]
    retrieved = [("d1", 0, 10), ("d1", 40, 50), ("d1", 20, 30)]
    graded = metrics.chunk_relevance(retrieved, gold)
    binary = metrics.chunk_relevance(retrieved, gold, "overlap")
    assert graded == binary
    assert metrics.chunk_ndcg_at_k(graded, 2, 10) == metrics.chunk_ndcg_at_k(binary, 2, 10)


def test_recall_requires_a_minimum_share_of_the_gold_span() -> None:
    gold = [("d1", 0, 100)]
    clipped = [("d1", 95, 200)]  # touches 5% of the span
    assert metrics.chunk_recall_at_k(clipped, gold, k=10, min_coverage=0.0) == 1.0
    assert metrics.chunk_recall_at_k(clipped, gold, k=10) == 0.0


def test_recall_unions_coverage_across_chunks() -> None:
    """A boundary falling mid-evidence must not lose the span for both chunks."""
    gold = [("d1", 0, 100)]
    halves = [("d1", 0, 50), ("d1", 50, 100)]
    assert metrics.chunk_recall_at_k(halves[:1], gold, k=10) == 1.0  # exactly at the floor
    assert metrics.chunk_recall_at_k(halves, gold, k=10) == 1.0
    assert metrics.chunk_recall_at_k([("d1", 0, 40)], gold, k=10) == 0.0


def test_settings_default_matches_the_metric_default() -> None:
    """settings.py redeclares these to avoid an import cycle; keep the two in step."""
    from semrag.settings import Settings

    assert Settings().chunk_metric == "coverage"
    assert Settings().chunk_min_coverage == metrics.DEFAULT_MIN_COVERAGE
