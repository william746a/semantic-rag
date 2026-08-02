"""Eval-first harness: run experiments over a shared corpus + golden set and compare."""

from semrag.eval.harness import ExperimentResult, run_experiment, run_many
from semrag.eval.report import render_comparison, render_intervals

__all__ = [
    "ExperimentResult",
    "render_comparison",
    "render_intervals",
    "run_experiment",
    "run_many",
]
