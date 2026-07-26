"""Confidence calibration helpers for annotators and entity extractors.

Handoff open question 5: gate thresholds are only meaningful if confidence is
calibrated. These helpers score predicted (label, confidence) pairs against gold
labels so ablations can sweep min_confidence / confidence_threshold with a
reliability signal rather than a single opaque toggle.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ConfidencePrediction:
    """One predicted label with a confidence score and a gold correctness flag."""

    label: str
    confidence: float
    correct: bool


@dataclass(frozen=True)
class ReliabilityBin:
    """One confidence bin for a reliability diagram."""

    lo: float
    hi: float
    n: int
    accuracy: float
    mean_confidence: float

    @property
    def gap(self) -> float:
        return abs(self.mean_confidence - self.accuracy)


def precision_at_threshold(
    predictions: Sequence[ConfidencePrediction],
    threshold: float,
) -> float | None:
    """Accuracy among predictions whose confidence is at or above `threshold`.

    Returns None when no prediction clears the threshold (the gate would see an
    empty known-present set and should relax rather than claim precision).
    """
    kept = [p for p in predictions if p.confidence >= threshold]
    if not kept:
        return None
    return sum(1 for p in kept if p.correct) / len(kept)


def coverage_at_threshold(
    predictions: Sequence[ConfidencePrediction],
    threshold: float,
) -> float:
    """Fraction of predictions that survive a confidence gate."""
    if not predictions:
        return 0.0
    return sum(1 for p in predictions if p.confidence >= threshold) / len(predictions)


def reliability_bins(
    predictions: Sequence[ConfidencePrediction],
    *,
    n_bins: int = 5,
) -> list[ReliabilityBin]:
    """Bucket predictions by confidence and report accuracy vs mean confidence.

    Empty bins are omitted so a sparse confidence distribution does not invent
    zero-count points on the reliability diagram.
    """
    if n_bins < 1:
        raise ValueError(f"n_bins must be >= 1, got {n_bins}")
    if not predictions:
        return []
    width = 1.0 / n_bins
    bins: list[ReliabilityBin] = []
    for i in range(n_bins):
        lo = i * width
        hi = 1.0 if i == n_bins - 1 else (i + 1) * width
        # Last bin is closed on both ends so confidence=1.0 is included.
        members = []
        for p in predictions:
            in_bin = (
                lo <= p.confidence <= hi if i == n_bins - 1 else lo <= p.confidence < hi
            )
            if in_bin:
                members.append(p)
        if not members:
            continue
        bins.append(
            ReliabilityBin(
                lo=lo,
                hi=hi,
                n=len(members),
                accuracy=sum(1 for p in members if p.correct) / len(members),
                mean_confidence=sum(p.confidence for p in members) / len(members),
            )
        )
    return bins


def expected_calibration_error(
    predictions: Sequence[ConfidencePrediction],
    *,
    n_bins: int = 5,
) -> float | None:
    """Expected Calibration Error (ECE): weighted |acc - conf| across bins.

    None when there are no predictions. Lower is better; 0.0 is perfectly
    calibrated.
    """
    if not predictions:
        return None
    bins = reliability_bins(predictions, n_bins=n_bins)
    total = len(predictions)
    return sum(b.n / total * b.gap for b in bins)


def threshold_sweep(
    predictions: Sequence[ConfidencePrediction],
    thresholds: Sequence[float],
) -> list[tuple[float, float | None, float]]:
    """Return (threshold, precision, coverage) for each threshold in order."""
    return [
        (t, precision_at_threshold(predictions, t), coverage_at_threshold(predictions, t))
        for t in thresholds
    ]
