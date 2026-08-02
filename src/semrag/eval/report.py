"""Render a side-by-side comparison of experiment results.

Pooled metrics first, then per-bucket (A0-A5) tables: eval-design section 5 requires
role-targeted metrics to be judged per axis-alignment stratum, never only pooled,
because the no-benefit buckets (A0/A5) otherwise average away the effect in A3.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from semrag.eval.harness import BucketScore, ExperimentResult

_METRICS: list[tuple[str, Callable[[ExperimentResult], float | None]]] = [
    ("recall@k", lambda r: r.recall_at_k),
    ("mrr", lambda r: r.mrr),
    ("ndcg@k", lambda r: r.ndcg_at_k),
    ("chunk_ndcg", lambda r: r.chunk_ndcg),
    ("chunk_recall", lambda r: r.chunk_recall),
    ("chunk_prec", lambda r: r.chunk_precision),
    # ROADMAP section 3.4: chunk metrics are only readable beside chunk size, because
    # size is the confound DECISIONS 0012 exists to remove. Printed unconditionally.
    ("chunk_words", lambda r: r.mean_chunk_words),
    # Pre-0012 binary grading, for one transition cycle.
    ("chunk_ndcg~ov", lambda r: r.chunk_ndcg_overlap),
    ("chunk_rec~ov", lambda r: r.chunk_recall_overlap),
    ("role_prec", lambda r: r.role_precision),
    ("role_recall", lambda r: r.role_recall),
    ("classifier", lambda r: r.classifier_acc),
    ("span_f1", lambda r: r.span_f1),
    ("order_tau", lambda r: r.order_tau),
    ("redundancy", lambda r: r.redundancy),
    ("roles/chunk", lambda r: r.mean_roles_per_chunk),
    ("multirole%", lambda r: r.multi_role_chunk_share),
]

_BUCKET_METRICS: list[tuple[str, Callable[[BucketScore], float | None]]] = [
    ("recall@k", lambda b: b.recall_at_k),
    ("ndcg@k", lambda b: b.ndcg_at_k),
    ("chunk_ndcg", lambda b: b.chunk_ndcg),
    ("chunk_recall", lambda b: b.chunk_recall),
    ("role_prec", lambda b: b.role_precision),
]


def _fmt(value: float | None, width: int) -> str:
    return ("-" if value is None else f"{value:.3f}").rjust(width)


def render_comparison(results: list[ExperimentResult]) -> str:
    if not results:
        return "(no results)"

    head = results[0]
    lines: list[str] = []
    budget = f"  |  budget={head.budget_words}w" if head.budget_words else ""
    lines.append(
        f"Domain: {head.domain}  |  k={head.k}  |  docs={head.num_docs}  "
        f"|  embedding={head.embedding_backend}{budget}"
        f"  |  chunk_metric={head.chunk_metric}"
    )
    lines.append("")

    label_w = max(len("vectors"), *(len(label) for label, _ in _METRICS))
    col_w = max(len("metric"), *(len(r.name) for r in results)) + 3

    header = "metric".ljust(label_w + 2) + "".join(r.name.rjust(col_w) for r in results)
    lines.append(header)
    lines.append("-" * len(header))
    for label, getter in _METRICS:
        values = [getter(r) for r in results]
        if all(v is None for v in values):
            continue  # metric not exercised by this golden set
        lines.append(label.ljust(label_w + 2) + "".join(_fmt(v, col_w) for v in values))
    lines.append(
        "vectors".ljust(label_w + 2) + "".join(str(r.num_vectors).rjust(col_w) for r in results)
    )
    if any(r.relevant_drops for r in results):
        lines.append(
            "rel_drops".ljust(label_w + 2)
            + "".join(str(r.relevant_drops).rjust(col_w) for r in results)
        )

    # Per-bucket tables (only when the golden set is stratified).
    buckets = sorted({b for r in results for b in r.per_bucket})
    for bucket in buckets:
        n = next(r.per_bucket[bucket].n for r in results if bucket in r.per_bucket)
        lines.append("")
        lines.append(f"[{bucket}]  n={n}")
        for label, bucket_getter in _BUCKET_METRICS:
            values = [
                bucket_getter(r.per_bucket[bucket]) if bucket in r.per_bucket else None
                for r in results
            ]
            if all(v is None for v in values):
                continue
            lines.append(label.ljust(label_w + 2) + "".join(_fmt(v, col_w) for v in values))

    # Verdict vs the baseline, if present.
    baseline = next((r for r in results if r.name == "baseline"), None)
    if baseline is not None:
        lines.append("")
        for r in results:
            if r.name == "baseline":
                continue
            delta = r.ndcg_at_k - baseline.ndcg_at_k
            verdict = "beats" if delta > 0 else ("ties" if delta == 0 else "loses to")
            lines.append(
                f"{r.name} {verdict} baseline on ndcg@k "
                f"({r.ndcg_at_k:.3f} vs {baseline.ndcg_at_k:.3f}, delta {delta:+.3f})"
            )

    return "\n".join(lines)


def render_intervals(
    results: list[ExperimentResult],
    *,
    metrics: Sequence[str] = ("ndcg", "chunk_ndcg", "chunk_recall"),
    buckets: bool = True,
    resamples: int = 10_000,
) -> str:
    """Paired bootstrap intervals for every rung against the first one.

    Printed separately from the metric table rather than inside it, because an interval
    belongs to a *comparison* and the table's columns are standalone runs. The reference
    is `results[0]`, so `semrag compare baseline facet_join --ci` reads the way it looks.
    """
    from semrag.eval.stats import compare

    if len(results) < 2:
        return "(need at least two experiments for a paired comparison)"

    reference, *rest = results
    lines = [
        f"Paired bootstrap, {resamples} resamples, 95% percentile interval, "
        f"reference = {reference.name}",
        "Intervals cover sampling variability of the query set only - not corpus "
        "representativeness, and not whether the metric resolves the phenomenon.",
    ]
    scopes: list[str | None] = [None]
    if buckets:
        scopes += sorted({b for r in results for b in r.per_bucket})

    for scope in scopes:
        header = "pooled" if scope is None else scope
        for r in rest:
            deltas = compare(reference, r, metrics, bucket=scope, resamples=resamples)
            if not deltas:
                continue
            lines.append("")
            lines.append(f"[{header}] {reference.name} -> {r.name}")
            for d in deltas:
                lines.append(f"  {d}")
    return "\n".join(lines)
