"""Paired bootstrap intervals over per-query metric deltas."""

from __future__ import annotations

import pytest

from semrag.eval.harness import ExperimentResult, QueryScore
from semrag.eval.stats import compare, paired_bootstrap, paired_scores


def _result(name: str, rows: list[tuple[str, str | None, float, float | None]]) -> ExperimentResult:
    return ExperimentResult(
        name=name,
        domain="test",
        k=10,
        embedding_backend="hashing-256",
        num_docs=1,
        num_vectors=1,
        per_query=[
            QueryScore(
                query=q,
                roles=(),
                bucket=bucket,
                recall=0.0,
                rr=0.0,
                ndcg=ndcg,
                ranked_docs=[],
                relevant_docs=[],
                chunk_ndcg=chunk,
            )
            for q, bucket, ndcg, chunk in rows
        ],
    )


def test_identical_runs_give_an_interval_containing_zero() -> None:
    values = [0.1, 0.4, 0.9, 0.5, 0.7, 0.2]
    out = paired_bootstrap(values, values)
    assert out.delta == 0.0
    assert out.low == 0.0 and out.high == 0.0
    assert not out.excludes_zero


def test_a_constant_offset_is_detected_with_no_uncertainty() -> None:
    """Every pair moves by the same amount, so every resample agrees."""
    a = [0.1, 0.4, 0.9, 0.5]
    b = [x + 0.2 for x in a]
    out = paired_bootstrap(a, b)
    assert out.delta == pytest.approx(0.2)
    assert out.low == pytest.approx(0.2) and out.high == pytest.approx(0.2)
    assert out.excludes_zero


def test_a_small_mean_shift_with_large_scatter_does_not_exclude_zero() -> None:
    """The case the project actually faces: +0.03 that one query could account for."""
    a = [0.0, 0.9, 0.1, 0.8, 0.2, 0.7, 0.3, 0.6]
    b = [0.9, 0.0, 0.8, 0.1, 0.7, 0.2, 0.6, 0.33]
    out = paired_bootstrap(a, b)
    assert abs(out.delta) < 0.05
    assert not out.excludes_zero
    assert out.low < 0.0 < out.high


def test_bootstrap_is_reproducible_and_seed_dependent() -> None:
    a = [0.1, 0.4, 0.9, 0.5, 0.2]
    b = [0.2, 0.3, 0.95, 0.4, 0.5]
    first = paired_bootstrap(a, b, seed=1, resamples=500)
    again = paired_bootstrap(a, b, seed=1, resamples=500)
    other = paired_bootstrap(a, b, seed=2, resamples=500)
    assert (first.low, first.high) == (again.low, again.high)
    assert (first.low, first.high) != (other.low, other.high)
    assert first.delta == other.delta  # the point estimate is not resampled


def test_mismatched_lengths_are_rejected() -> None:
    with pytest.raises(ValueError, match="same length"):
        paired_bootstrap([0.1, 0.2], [0.1])


def test_pairs_align_by_query_and_drop_incomplete_ones() -> None:
    """A query with no chunk score in either run must not be counted as agreement."""
    a = _result("a", [("q1", "A1", 0.5, 0.4), ("q2", "A1", 0.5, None), ("q3", "A2", 0.1, 0.2)])
    b = _result(
        "b",
        [
            ("q3", "A2", 0.3, 0.6),  # out of order: pairing is by query text, not position
            ("q1", "A1", 0.9, 0.8),
            ("q2", "A1", 0.5, None),
            ("q4", "A1", 0.1, 0.1),  # only in b
        ],
    )

    xs, ys = paired_scores(a, b, "ndcg")
    assert (xs, ys) == ([0.5, 0.5, 0.1], [0.9, 0.5, 0.3]), "q2 pairs by text, q4 is unmatched"

    xs, ys = paired_scores(a, b, "chunk_ndcg")
    assert (xs, ys) == ([0.4, 0.2], [0.8, 0.6]), "q2 has no chunk score and is dropped"


def test_compare_can_restrict_to_one_bucket() -> None:
    """The must-not-help column is a per-bucket claim, so it needs a per-bucket interval."""
    a = _result("a", [("q1", "A0", 0.5, 0.5), ("q2", "A0", 0.5, 0.5), ("q3", "A6", 0.1, 0.1)])
    b = _result("b", [("q1", "A0", 0.5, 0.5), ("q2", "A0", 0.5, 0.5), ("q3", "A6", 0.9, 0.9)])

    guardrail = {d.metric: d for d in compare(a, b, ["ndcg"], bucket="A0", resamples=200)}
    assert guardrail["ndcg"].delta == 0.0
    assert not guardrail["ndcg"].excludes_zero
    assert guardrail["ndcg"].n == 2

    pooled = {d.metric: d for d in compare(a, b, ["ndcg"], resamples=200)}
    assert pooled["ndcg"].delta > 0.0
    assert pooled["ndcg"].n == 3


def test_unknown_metric_is_rejected() -> None:
    a = _result("a", [("q1", "A1", 0.5, 0.5)])
    with pytest.raises(ValueError, match="not a per-query metric"):
        paired_scores(a, a, "mean_chunk_words")
