"""Render a side-by-side comparison of experiment results."""

from __future__ import annotations

from collections.abc import Callable

from semrag.eval.harness import ExperimentResult

_METRICS: list[tuple[str, Callable[[ExperimentResult], float]]] = [
    ("recall@k", lambda r: r.recall_at_k),
    ("mrr", lambda r: r.mrr),
    ("ndcg@k", lambda r: r.ndcg_at_k),
]


def render_comparison(results: list[ExperimentResult]) -> str:
    if not results:
        return "(no results)"

    head = results[0]
    lines: list[str] = []
    lines.append(
        f"Domain: {head.domain}  |  k={head.k}  |  docs={head.num_docs}  "
        f"|  embedding={head.embedding_backend}"
    )
    lines.append("")

    name_w = max(len("metric"), *(len(r.name) for r in results))
    header = "metric".ljust(14) + "".join(r.name.rjust(name_w + 3) for r in results)
    lines.append(header)
    lines.append("-" * len(header))

    for label, getter in _METRICS:
        row = label.ljust(14)
        for r in results:
            row += f"{getter(r):.3f}".rjust(name_w + 3)
        lines.append(row)

    row = "vectors".ljust(14)
    for r in results:
        row += str(r.num_vectors).rjust(name_w + 3)
    lines.append(row)

    # Verdict vs the baseline, if present.
    baseline = next((r for r in results if r.name == "baseline"), None)
    if baseline is not None:
        lines.append("")
        for r in results:
            if r.name == "baseline":
                continue
            delta = r.recall_at_k - baseline.recall_at_k
            verdict = "beats" if delta > 0 else ("ties" if delta == 0 else "loses to")
            lines.append(
                f"{r.name} {verdict} baseline on recall@k "
                f"({r.recall_at_k:.3f} vs {baseline.recall_at_k:.3f}, "
                f"delta {delta:+.3f})"
            )

    return "\n".join(lines)
