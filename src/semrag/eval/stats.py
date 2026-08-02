"""Paired significance testing for per-query metric deltas.

Every headline number in this project is a difference between two rungs measured on the
same queries — 0.892 vs 0.864, +0.024 on A6, +0.000 on the guardrail. None of them has
ever carried an interval. On 62 queries a difference of 0.03 is roughly one query
changing its mind, and "+0.000 on every bucket" is a much stronger statement when the
interval around it is narrow than when it spans ±0.1.

Paired, because the comparison is paired: the same query is scored under both conditions,
so the query-to-query variance (some queries are simply harder) cancels. Bootstrap,
because these metrics are bounded, skewed, and frequently zero — nDCG@k over 62 queries
is not going to satisfy a t-test's assumptions, and a rank test would throw away the
magnitudes the project reasons about.

This measures **sampling variability of the query set**, and nothing else. It cannot tell
you the corpus is representative, that the metric resolves the phenomenon, or that the
embedder is the one the published numbers use. Three of this project's conclusions were
wrong for those reasons rather than for want of an interval.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

from semrag.eval.harness import ExperimentResult, QueryScore


@dataclass(frozen=True)
class PairedDelta:
    """`b` minus `a` on a per-query metric, with a bootstrap interval."""

    metric: str
    n: int
    mean_a: float
    mean_b: float
    delta: float
    low: float
    high: float

    @property
    def excludes_zero(self) -> bool:
        """Whether the interval is entirely on one side of zero.

        Deliberately not called `significant`. It is one interval at one confidence
        level on one query set, and this project has been burned worse by confident
        wrong instruments than by wide intervals.
        """
        return self.low > 0.0 or self.high < 0.0

    def __str__(self) -> str:
        mark = "" if self.excludes_zero else "  (interval spans 0)"
        return (
            f"{self.metric}: {self.mean_a:.3f} -> {self.mean_b:.3f}  "
            f"delta {self.delta:+.3f}  [{self.low:+.3f}, {self.high:+.3f}]  n={self.n}{mark}"
        )


def paired_bootstrap(
    a: Sequence[float],
    b: Sequence[float],
    *,
    metric: str = "metric",
    resamples: int = 10_000,
    confidence: float = 0.95,
    seed: int = 0,
) -> PairedDelta:
    """Percentile bootstrap CI for mean(b) - mean(a) over paired observations.

    Resampling is over *pairs*, never over the two lists independently: breaking the
    pairing would reintroduce the between-query variance the design exists to remove.
    `seed` is fixed by default so a reported interval is reproducible.
    """
    if len(a) != len(b):
        raise ValueError(f"paired inputs must be the same length, got {len(a)} and {len(b)}")
    n = len(a)
    if n == 0:
        raise ValueError("no paired observations")
    diffs = [y - x for x, y in zip(a, b, strict=True)]
    observed = sum(diffs) / n

    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(resamples):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    tail = (1.0 - confidence) / 2.0
    low = means[min(len(means) - 1, int(tail * len(means)))]
    high = means[min(len(means) - 1, int((1.0 - tail) * len(means)))]
    return PairedDelta(
        metric=metric,
        n=n,
        mean_a=sum(a) / n,
        mean_b=sum(b) / n,
        delta=observed,
        low=low,
        high=high,
    )


# Per-query metrics that can be paired across two runs. Anything None for a query in
# either run drops that query from the pair rather than being counted as zero — a query
# with no gold spans has no chunk score, and scoring it as 0.0 would invent agreement.
PAIRABLE = ("recall", "rr", "ndcg", "chunk_ndcg", "chunk_recall", "chunk_precision", "span_f1")


def paired_scores(
    a: ExperimentResult, b: ExperimentResult, metric: str
) -> tuple[list[float], list[float]]:
    """Align two runs' per-query scores by query text and drop incomplete pairs."""
    if metric not in PAIRABLE:
        raise ValueError(f"{metric!r} is not a per-query metric. Known: {PAIRABLE}")
    by_query: dict[str, QueryScore] = {q.query: q for q in b.per_query}
    xs: list[float] = []
    ys: list[float] = []
    for score_a in a.per_query:
        score_b = by_query.get(score_a.query)
        if score_b is None:
            continue
        va, vb = getattr(score_a, metric), getattr(score_b, metric)
        if va is None or vb is None:
            continue
        xs.append(float(va))
        ys.append(float(vb))
    return xs, ys


def compare(
    a: ExperimentResult,
    b: ExperimentResult,
    metrics: Sequence[str] = PAIRABLE,
    *,
    bucket: str | None = None,
    resamples: int = 10_000,
    seed: int = 0,
) -> list[PairedDelta]:
    """Bootstrap intervals for `b` minus `a` on each metric, optionally within a bucket.

    The bucket filter is the point as much as the pooled number is: the must-not-help
    column is a claim about A0-A5 being unmoved, and "unmoved" needs an interval to mean
    anything.
    """
    if bucket is not None:
        a = _only_bucket(a, bucket)
        b = _only_bucket(b, bucket)
    out: list[PairedDelta] = []
    for metric in metrics:
        xs, ys = paired_scores(a, b, metric)
        if not xs:
            continue
        out.append(
            paired_bootstrap(xs, ys, metric=metric, resamples=resamples, seed=seed)
        )
    return out


def _only_bucket(result: ExperimentResult, bucket: str) -> ExperimentResult:
    from dataclasses import replace

    return replace(result, per_query=[q for q in result.per_query if q.bucket == bucket])
