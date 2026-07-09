"""semrag CLI: ingest, eval, compare, list."""

from __future__ import annotations

import logging

import structlog
import typer

app = typer.Typer(help="Eval-first testbed for role-aware RAG.", no_args_is_help=True)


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
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run one or more experiments over a domain and print metrics."""
    _configure_logging(verbose)
    from semrag.eval import render_comparison, run_many

    results = run_many(experiments, domain, k, budget_words=budget)
    typer.echo(render_comparison(results))


@app.command()
def compare(
    experiments: list[str] = typer.Argument(None, help="Experiments (default: the B0-B4 ladder)."),
    domain: str = typer.Option("recruiting", help="Domain to evaluate."),
    k: int | None = typer.Option(None, help="Retrieval depth."),
    budget: int | None = typer.Option(
        None, help="Fixed retrieved-context word budget (fair cross-rung comparison)."
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Compare experiments head-to-head (defaults to the full baseline ladder)."""
    _configure_logging(verbose)
    from semrag.eval import render_comparison, run_many
    from semrag.experiments import LADDER

    names = experiments or list(LADDER)
    results = run_many(names, domain, k, budget_words=budget)
    typer.echo(render_comparison(results))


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
