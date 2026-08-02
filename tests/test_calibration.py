"""Confidence calibration metric tests (handoff open question 5)."""

from __future__ import annotations

from semrag.domains import get_domain
from semrag.eval.calibration import (
    ConfidencePrediction,
    coverage_at_threshold,
    expected_calibration_error,
    precision_at_threshold,
    reliability_bins,
    threshold_sweep,
)
from semrag.stages.annotator_heuristic import HeuristicAnnotator
from semrag.stages.chunker_role_aware import RoleAwareChunker
from semrag.stages.parser_markdown import MarkdownParser


def _preds(*rows: tuple[str, float, bool]) -> list[ConfidencePrediction]:
    return [
        ConfidencePrediction(label=label, confidence=c, correct=ok) for label, c, ok in rows
    ]


def test_precision_and_coverage_at_threshold() -> None:
    preds = _preds(
        ("Evidence", 0.9, True),
        ("Skill", 0.7, True),
        ("Claim", 0.4, False),
        ("Evidence", 0.8, False),
    )
    assert precision_at_threshold(preds, 0.75) == 0.5  # 0.9 correct, 0.8 wrong
    assert coverage_at_threshold(preds, 0.75) == 0.5
    assert precision_at_threshold(preds, 0.95) is None
    assert coverage_at_threshold(preds, 0.95) == 0.0


def test_reliability_bins_and_ece() -> None:
    # Perfectly calibrated: high-conf correct, low-conf incorrect.
    preds = _preds(
        ("A", 0.9, True),
        ("B", 0.9, True),
        ("C", 0.1, False),
        ("D", 0.1, False),
    )
    bins = reliability_bins(preds, n_bins=5)
    assert len(bins) == 2
    ece = expected_calibration_error(preds, n_bins=5)
    assert ece is not None
    assert ece < 0.15

    # Mis-calibrated: high confidence but wrong.
    bad = _preds(("A", 0.95, False), ("B", 0.95, False))
    assert expected_calibration_error(bad, n_bins=5) > 0.5


def test_threshold_sweep_is_ordered() -> None:
    preds = _preds(("Evidence", 0.8, True), ("Claim", 0.3, False))
    sweep = threshold_sweep(preds, [0.0, 0.5, 0.9])
    assert [t for t, _, _ in sweep] == [0.0, 0.5, 0.9]
    # Coverage must be non-increasing as the gate tightens.
    coverages = [cov for _, _, cov in sweep]
    assert coverages == sorted(coverages, reverse=True)


def test_conf_gate_drops_low_confidence_spans() -> None:
    """role_conf_gate ablation: RoleAwareChunker(min_confidence) filters spans."""
    doc = MarkdownParser().parse(
        "d",
        "# T\n\n- reduced latency 40% and proficient in python\n- some vague claim\n",
        "recruiting",
    )
    spans = HeuristicAnnotator(get_domain("recruiting")).annotate(doc)
    assert any(s.confidence < 0.65 for s in spans), "need a low-confidence span to gate"
    assert any(s.confidence >= 0.65 for s in spans), "need a high-confidence span to keep"

    ungated = RoleAwareChunker(min_confidence=0.0).chunk(doc, spans)
    gated = RoleAwareChunker(min_confidence=0.65).chunk(doc, spans)
    # Gating can only remove roles, never invent them.
    ungated_roles = {r for c in ungated for r in c.rhetorical_roles}
    gated_roles = {r for c in gated for r in c.rhetorical_roles}
    assert gated_roles <= ungated_roles
    # Default-tag Claim (conf 0.3) should disappear under a 0.65 gate when present.
    low_tags = {s.tag for s in spans if s.confidence < 0.65}
    assert not (low_tags & gated_roles) or gated_roles < ungated_roles
