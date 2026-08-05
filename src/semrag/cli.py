"""semrag CLI: ingest, eval, compare, list."""

from __future__ import annotations

import logging
from typing import cast

import structlog
import typer

from semrag.settings import ChunkMetricMode

app = typer.Typer(help="Eval-first testbed for role-aware RAG.", no_args_is_help=True)


def _mode(value: str | None) -> ChunkMetricMode | None:
    """Validate --chunk-metric at the boundary so a typo cannot silently score a run."""
    if value is None:
        return None
    if value not in ("coverage", "overlap"):
        raise typer.BadParameter(f"chunk-metric must be 'coverage' or 'overlap', got {value!r}")
    return cast(ChunkMetricMode, value)


def _configure_logging(verbose: bool) -> None:
    structlog.configure(
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.INFO if verbose else logging.WARNING
        ),
    )


@app.command("list")
def list_() -> None:
    """List available experiments and domains."""
    from semrag.domains.base import _REGISTRY, get_domain
    from semrag.experiments import list_experiments

    get_domain("recruiting")  # trigger registration
    typer.echo("Experiments: " + ", ".join(list_experiments()))
    typer.echo("Domains:     " + ", ".join(sorted(_REGISTRY)))


@app.command()
def eval(
    experiments: list[str] = typer.Argument(..., help="Experiment names to run."),
    domain: str = typer.Option("recruiting", help="Domain to evaluate."),
    k: int | None = typer.Option(None, help="Retrieval depth (defaults to settings.top_k)."),
    budget: int | None = typer.Option(
        None, help="Fixed retrieved-context word budget (fair cross-rung comparison)."
    ),
    chunk_metric: str | None = typer.Option(
        None,
        help="Chunk-relevance grading: coverage (default) | overlap (pre-0012 binary).",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run one or more experiments over a domain and print metrics."""
    _configure_logging(verbose)
    from semrag.eval import render_comparison, run_many

    results = run_many(
        experiments, domain, k, budget_words=budget, chunk_metric=_mode(chunk_metric)
    )
    typer.echo(render_comparison(results))


@app.command()
def compare(
    experiments: list[str] = typer.Argument(None, help="Experiments (default: the B0-B4 ladder)."),
    domain: str = typer.Option("recruiting", help="Domain to evaluate."),
    k: int | None = typer.Option(None, help="Retrieval depth."),
    budget: int | None = typer.Option(
        None, help="Fixed retrieved-context word budget (fair cross-rung comparison)."
    ),
    chunk_metric: str | None = typer.Option(
        None,
        help="Chunk-relevance grading: coverage (default) | overlap (pre-0012 binary).",
    ),
    ci: bool = typer.Option(
        False,
        "--ci",
        help="Also print paired bootstrap intervals for every rung vs the first one.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Compare experiments head-to-head (defaults to the full baseline ladder)."""
    _configure_logging(verbose)
    from semrag.eval import render_comparison, render_intervals, run_many
    from semrag.experiments import LADDER

    names = experiments or list(LADDER)
    results = run_many(names, domain, k, budget_words=budget, chunk_metric=_mode(chunk_metric))
    typer.echo(render_comparison(results))
    if ci:
        typer.echo("")
        typer.echo(render_intervals(results))


@app.command()
def ablate(
    group: str = typer.Argument(
        ..., help="Ablation group: roles | multilabel | confidence | join | reinforce."
    ),
    domain: str = typer.Option(None, help="Domain (defaults to the group's own)."),
    k: int | None = typer.Option(None, help="Retrieval depth."),
    budget: int | None = typer.Option(None, help="Fixed retrieved-context word budget."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run one ablation group (eval-design section 6) and print the comparison."""
    _configure_logging(verbose)
    from semrag.eval import render_comparison, run_many
    from semrag.experiments.ablations import GROUPS, register_ablations

    if group not in GROUPS:
        raise typer.BadParameter(f"Unknown group {group!r}. Known: {sorted(GROUPS)}")
    register_ablations()
    default_domain, names = GROUPS[group]
    results = run_many(names, domain or default_domain, k, budget_words=budget)
    typer.echo(render_comparison(results))


@app.command()
def report(
    out: str = typer.Option("reports/decision_report.md", help="Output markdown path."),
    k: int = typer.Option(10, help="Retrieval depth for the ladder runs."),
    budget: int | None = typer.Option(400, help="Fixed context word budget."),
    include_llm: bool = typer.Option(
        False, "--include-llm", help="Also run the LLM-backed rungs (needs OPENROUTER_KEY)."
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Write the decision report answering eval-design section 7 + temporal section 10."""
    _configure_logging(verbose)
    from pathlib import Path

    from semrag.eval.decision import generate_decision_report

    path = generate_decision_report(Path(out), k=k, budget_words=budget, include_llm=include_llm)
    typer.echo(f"Decision report written to {path}")


@app.command()
def answers(
    experiment: str = typer.Argument("facet_join", help="Experiment to provision with."),
    domain: str = typer.Option("recruiting", help="Domain to evaluate."),
    budgets: str = typer.Option(
        "60,95,150,200,300,0", help="Comma-separated word budgets; 0 means uncapped."
    ),
    k: int | None = typer.Option(None, help="Retrieval depth."),
    llm: bool = typer.Option(
        False, "--llm", help="Answer with a model instead of the extractive ceiling."
    ),
    vs: str | None = typer.Option(
        None,
        "--vs",
        help="Reference experiment, run UNCAPPED. Prints how few tokens it takes to match it.",
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Answer-quality vs budget for ONE system - the token-efficiency curve."""
    _configure_logging(verbose)
    from semrag.eval.answer import (
        ExtractiveAnswerer,
        LLMAnswerer,
        budget_curve,
        compare_answers,
        render_budget_curve,
        run_answer_eval,
    )

    answerer: object = ExtractiveAnswerer()
    if llm:
        from semrag.llm import build_llm_client

        answerer = LLMAnswerer(build_llm_client())
    steps = [None if b.strip() in ("0", "") else int(b) for b in budgets.split(",")]
    results = budget_curve(experiment, domain, steps, answerer=answerer, k=k)  # type: ignore[arg-type]
    typer.echo(render_budget_curve(results))

    if vs:
        reference = run_answer_eval(vs, domain, answerer=answerer, budget_words=None, k=k)  # type: ignore[arg-type]
        typer.echo("")
        typer.echo(
            f"vs {vs} uncapped: evidence_recall {reference.evidence_recall:.3f} "
            f"at {reference.mean_window_words:.1f} words"
        )
        typer.echo("Paired bootstrap, 95% interval, per budget (positive = this beats it):")
        for r in results:
            delta = compare_answers(reference, r)
            budget = "uncapped" if r.budget_words is None else f"{r.budget_words}w"
            tokens = (
                r.mean_window_words / reference.mean_window_words * 100.0
                if reference.mean_window_words
                else 0.0
            )
            verdict = "" if delta.excludes_zero else "  (interval spans 0)"
            typer.echo(
                f"  {budget:>9} = {tokens:5.1f}% of its tokens  "
                f"delta {delta.delta:+.3f}  [{delta.low:+.3f}, {delta.high:+.3f}]{verdict}"
            )


@app.command()
def displacement(
    experiment: str = typer.Argument("facet_join", help="Experiment to provision with."),
    domain: str = typer.Option("recruiting", help="Domain to evaluate."),
    budgets: str = typer.Option("150,200,300", help="Comma-separated total word budgets."),
    k: int = typer.Option(25, help="Retrieval depth."),
    authored: str | None = typer.Option(
        None, help="Authored context file (defaults to data/authored/<domain>.md)."
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Does a UNIFIED budget across origins beat a PARTITIONED one? (CP unification premise)

    Same total budget, same retrieval, two policies: authored context reserved, or
    authored context evictable like anything else. The difference is what unification
    buys operationally - and it is an upper bound, because the extractive answerer can
    see the COST of authored context and not its behavioural benefit.
    """
    _configure_logging(verbose)
    from semrag.eval.answer import render_displacement, run_displacement
    from semrag.eval.loader import data_dir

    path = authored or str(data_dir() / "authored" / f"{domain}.md")
    steps = [int(b) for b in budgets.split(",")]
    typer.echo(render_displacement(run_displacement(experiment, domain, steps, path, k=k)))


@app.command()
def unification(
    experiment: str = typer.Argument("facet_join", help="Experiment to provision with."),
    domain: str = typer.Option("recruiting", help="Domain to evaluate."),
    budget: int = typer.Option(400, help="Total word budget shared by every origin."),
    k: int = typer.Option(25, help="Retrieval depth."),
    llm: bool = typer.Option(
        False, "--llm", help="REQUIRED for a valid run: extractive cannot follow instructions."
    ),
    blocks: bool = typer.Option(
        False, "--blocks", help="Also run the per-block counterfactual (one pass per block)."
    ),
    authored: str | None = typer.Option(None, help="Authored context file."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Should ONE admission discipline govern authored and retrieved context alike?

    partitioned (reserved) vs unified (evictable) vs typed (admitted by need), scored on
    COMPLIANCE rather than evidence - the half no other instrument here can see.
    """
    _configure_logging(verbose)
    from semrag.eval.answer import ExtractiveAnswerer, LLMAnswerer
    from semrag.eval.loader import data_dir
    from semrag.eval.unification import block_value, render_unification, run_unification

    answerer: object = ExtractiveAnswerer()
    if llm:
        from semrag.llm import build_llm_client

        answerer = LLMAnswerer(build_llm_client())
    path = authored or str(data_dir() / "authored" / f"{domain}.md")
    result = run_unification(
        experiment, domain, path, answerer=answerer, budget_words=budget, k=k  # type: ignore[arg-type]
    )
    if blocks:
        result.block_value = block_value(experiment, domain, path, answerer=answerer, k=k)  # type: ignore[arg-type]
    typer.echo(render_unification(result))


@app.command()
def ingest(
    experiment: str = typer.Argument(..., help="Experiment to ingest with."),
    domain: str = typer.Option("recruiting", help="Domain corpus to ingest."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Build and persist a vector index for inspection (data/index/<domain>/<experiment>)."""
    _configure_logging(verbose)
    from semrag.embedding import build_embedding_model
    from semrag.eval.harness import build_index
    from semrag.eval.loader import data_dir

    model = build_embedding_model()
    store, artifacts = build_index(experiment, domain, model)
    out = data_dir() / "index" / domain / experiment
    store.save(out)
    typer.echo(f"Ingested {len(artifacts.docs)} docs -> {len(store)} vectors. Saved to {out}")


if __name__ == "__main__":
    app()
