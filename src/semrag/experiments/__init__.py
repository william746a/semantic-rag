"""Experiments: named wirings of swappable stages, judged by the same harness."""

from semrag.experiments.registry import (
    Experiment,
    build_experiment,
    list_experiments,
    register_experiment,
)

__all__ = ["Experiment", "build_experiment", "list_experiments", "register_experiment"]
