"""Decision report: answers the eval-design section 7 go/no-go questions and the
temporal design's section 10 success criteria from fresh runs, as markdown.

The verdicts are computed per-stratum where the eval design demands it (a pooled
B4 number is the trap from section 4.2). This report is the artifact the whole
testbed exists to produce.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from semrag.eval.harness import ExperimentResult, run_many
from semrag.eval.report import render_comparison
from semrag.experiments.ablations import register_ablations


def generate_decision_report(
    out_path: Path,
    *,
    k: int = 10,
    budget_words: int | None = 400,
    include_llm: bool = False,
) -> Path:
    register_ablations()
    lines: list[str] = [
        "# semantic-rag decision report",
        "",
        f"Generated {date.today().isoformat()} by `semrag report`. "
        f"k={k}, budget={budget_words} words.",
        "",
    ]

    # --- The ladder (recruiting) --------------------------------------------------
    ladder_names = ["flat", "baseline", "tree", "spans_no_filter", "role_aware", "full_join"]
    if include_llm:
        ladder_names += ["role_aware_llm"]
    ladder = run_many(ladder_names, "recruiting", k, budget_words=budget_words)
    by_name = {r.name: r for r in ladder}
    lines += ["## Baseline ladder (recruiting)", "", "```", render_comparison(ladder), "```", ""]

    # Q1: does B4 beat B2 on the axis-aligned strata (esp. A3)?
    lines += _q1(by_name["role_aware"], by_name["tree"])
    # Q2: does the categorical axis add value on mixed queries?
    lines += _q2(by_name["full_join"], by_name["role_aware"])
    # Q4: is the annotator the binding constraint?
    if include_llm:
        lines += _q4(by_name["role_aware"], by_name["role_aware_llm"])
        # Mixed-stage isolation (classifier-only / annotator-only) when available.
        try:
            mixed = run_many(
                [
                    "role_aware",
                    "role_aware_llm_classifier_only",
                    "role_aware_llm_annotator_only",
                    "role_aware_llm",
                ],
                "recruiting",
                k,
                budget_words=budget_words,
            )
            lines += [
                "## Q4b - mixed-stage OpenRouter isolation",
                "",
                "```",
                render_comparison(mixed),
                "```",
                "",
                "Promote the LLM classifier first only if classifier_only improves "
                "classifier/role precision without the full-LLM retrieval regression.",
                "",
            ]
        except Exception as exc:  # noqa: BLE001 - report stays useful if key/cache missing
            lines += [
                "## Q4b - mixed-stage OpenRouter isolation",
                "",
                f"Skipped ({exc}). Run `semrag eval role_aware "
                "role_aware_llm_classifier_only role_aware_llm_annotator_only "
                "role_aware_llm --domain recruiting --budget 400` once the "
                "OpenRouter key/cache is available.",
                "",
            ]

    # Q3: confidence-gated unknown-aware filtering vs naive hard filtering.
    join_runs = run_many(["join_hybrid", "join_hard", "join_soft"], "recruiting", k)
    lines += [
        "## Join ablation: hybrid vs hard vs soft (recruiting)",
        "",
        "```",
        render_comparison(join_runs),
        "```",
        "",
    ]
    lines += _q3({r.name: r for r in join_runs})

    # --- Temporal (incidents) -----------------------------------------------------
    temporal = run_many(["baseline", "temporal_min", "temporal_full"], "incidents", 8)
    tby = {r.name: r for r in temporal}
    lines += ["## Temporal design (incidents)", "", "```", render_comparison(temporal), "```", ""]
    lines += _temporal_verdict(tby["baseline"], tby["temporal_full"])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def _bucket(r: ExperimentResult, bucket: str, attr: str) -> float | None:
    b = r.per_bucket.get(bucket)
    return getattr(b, attr, None) if b else None


def _fmt(v: float | None) -> str:
    return "-" if v is None else f"{v:.3f}"


def _q1(b4: ExperimentResult, b2: ExperimentResult) -> list[str]:
    out = ["## Q1 - does B4 (role-as-filter) beat B2 (single tree)? (judged per-stratum)", ""]
    for bucket, expectation in [
        ("A3", "make-or-break: largest predicted gain"),
        ("A1", "small-to-moderate gain predicted"),
        ("A4", "gain if both axes classify correctly"),
        ("A0", "guardrail: expect ~neutral"),
        ("A5", "guardrail: expect ~zero benefit (graph territory)"),
    ]:
        nd_b4, nd_b2 = _bucket(b4, bucket, "ndcg_at_k"), _bucket(b2, bucket, "ndcg_at_k")
        rp_b4 = _bucket(b4, bucket, "role_precision")
        delta = (nd_b4 - nd_b2) if nd_b4 is not None and nd_b2 is not None else None
        out.append(
            f"- **{bucket}** ({expectation}): ndcg {_fmt(nd_b2)} -> {_fmt(nd_b4)} "
            f"(delta {_fmt(delta)}); B4 role_prec {_fmt(rp_b4)}"
        )
    a3 = _bucket(b4, "A3", "ndcg_at_k"), _bucket(b2, "A3", "ndcg_at_k")
    verdict = (
        "B4 beats B2 on A3 - the multi-vector/role-filter machinery is earning its keep."
        if a3[0] is not None and a3[1] is not None and a3[0] > a3[1]
        else "B4 does NOT beat B2 on A3 - per eval-design section 7, fall back to the "
        "single tree and drop the multi-label/multi-vector machinery."
    )
    return [*out, "", f"**Verdict:** {verdict}", ""]


def _q2(full_join: ExperimentResult, role_aware: ExperimentResult) -> list[str]:
    out = ["## Q2 - does the categorical axis (Pipeline B) add value on mixed queries?", ""]
    for bucket in ("A2", "A4", "A5"):
        nd_j, nd_r = (
            _bucket(full_join, bucket, "ndcg_at_k"),
            _bucket(role_aware, bucket, "ndcg_at_k"),
        )
        delta = (nd_j - nd_r) if nd_j is not None and nd_r is not None else None
        out.append(f"- **{bucket}**: ndcg {_fmt(nd_r)} -> {_fmt(nd_j)} (delta {_fmt(delta)})")
    out += [
        "",
        f"- relevant-doc drops: role_aware={role_aware.relevant_drops}, "
        f"full_join={full_join.relevant_drops} (soft-over-hard should keep this at 0)",
        "",
    ]
    return out


def _q3(runs: dict[str, ExperimentResult]) -> list[str]:
    hybrid, hard, soft = runs["join_hybrid"], runs["join_hard"], runs["join_soft"]
    return [
        "## Q3 - confidence-gated unknown-aware filtering vs naive hard filtering",
        "",
        f"- recall@k: hybrid {hybrid.recall_at_k:.3f} | hard {hard.recall_at_k:.3f} "
        f"| soft {soft.recall_at_k:.3f}",
        f"- relevant-doc drops (false negatives): hybrid {hybrid.relevant_drops} | "
        f"hard {hard.relevant_drops} | soft {soft.relevant_drops}",
        "",
        "**Verdict:** "
        + (
            "hard filtering pays a measurable false-negative cost that hybrid avoids - "
            "the DECISIONS 0008 asymmetry is empirically confirmed."
            if hard.relevant_drops > hybrid.relevant_drops or hard.recall_at_k < hybrid.recall_at_k
            else "hard and hybrid tie on this golden set; keep hybrid on the design "
            "rationale (the asymmetry risk does not show at this corpus size)."
        ),
        "",
    ]


def _q4(heuristic: ExperimentResult, llm: ExperimentResult) -> list[str]:
    return [
        "## Q4 - is the annotator/classifier the binding constraint?",
        "",
        f"- query-classifier accuracy: heuristic {_fmt(heuristic.classifier_acc)} -> "
        f"LLM {_fmt(llm.classifier_acc)}",
        f"- role precision: heuristic {_fmt(heuristic.role_precision)} -> "
        f"LLM {_fmt(llm.role_precision)}",
        "",
        "Prior art predicts annotator quality bounds the system while the enhancement "
        "model barely matters; a large classifier-accuracy jump with a modest retrieval "
        "delta means the *index-side* annotator is the next investment target.",
        "",
    ]


def _temporal_verdict(baseline: ExperimentResult, full: ExperimentResult) -> list[str]:
    redundancy_drop = None
    if baseline.redundancy and full.redundancy is not None:
        redundancy_drop = 1 - full.redundancy / baseline.redundancy
    return [
        "## Temporal design - section 10 success criteria",
        "",
        f"- chronological coherence (Kendall tau on evolution queries): "
        f"{_fmt(baseline.order_tau)} -> {_fmt(full.order_tau)}",
        f"- redundancy: {_fmt(baseline.redundancy)} -> {_fmt(full.redundancy)}"
        + (
            f" ({redundancy_drop:.0%} reduction vs the >=30% target)"
            if redundancy_drop is not None
            else ""
        ),
        f"- recall@k: {baseline.recall_at_k:.3f} -> {full.recall_at_k:.3f} "
        "(graceful degradation check)",
        "",
        "Note: MRR/nDCG drop on chronological queries by construction - stage 4 "
        "deliberately returns time order, not similarity order (DECISIONS T005).",
        "",
    ]
