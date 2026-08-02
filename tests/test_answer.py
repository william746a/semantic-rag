"""Answer-level scoring and the budget curve (offline, hashing embedder)."""

from __future__ import annotations

import pytest

from semrag.eval.answer import (
    ExtractiveAnswerer,
    LLMAnswerer,
    budget_curve,
    evidence_recall,
    render_budget_curve,
    render_window,
    run_answer_eval,
)


@pytest.fixture(autouse=True)
def _hashing_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")


# --- evidence_recall ---------------------------------------------------------------


def test_evidence_recall_counts_spans_that_reached_the_answer() -> None:
    gold = ["reduced p99 latency by 42%", "increasing conversion by 14%"]
    both = "The candidate reduced p99 latency by 42% and another increasing conversion by 14%."
    one = "The candidate reduced p99 latency by 42%."
    assert evidence_recall(both, gold) == 1.0
    assert evidence_recall(one, gold) == 0.5
    assert evidence_recall("nothing relevant here", gold) == 0.0


def test_evidence_recall_tolerates_paraphrase_but_not_omission() -> None:
    """A rewritten fact still counts; a missing one never does."""
    gold = ["reduced incident response time by 55%"]
    paraphrase = "They cut the incident response time down by 55% overall."
    assert evidence_recall(paraphrase, gold) == 1.0
    assert evidence_recall("They improved security posture considerably.", gold) == 0.0


def test_stopwords_alone_cannot_deliver_a_span() -> None:
    """Otherwise any fluent sentence scores against a short gold span."""
    gold = ["it was in the and of"]  # nothing but stopwords
    assert evidence_recall("completely unrelated text", gold) == 0.0


def test_a_longer_answer_does_not_score_worse_for_adding_context() -> None:
    """Gold spans are minimal proof, so recall is the headline and precision is not."""
    gold = ["reduced p99 latency by 42%"]
    terse = "reduced p99 latency by 42%"
    padded = "Across two roles, this engineer reduced p99 latency by 42%, among other work."
    assert evidence_recall(terse, gold) == evidence_recall(padded, gold) == 1.0


def test_no_gold_evidence_scores_zero_rather_than_one() -> None:
    assert evidence_recall("anything", []) == 0.0


# --- end to end --------------------------------------------------------------------


def test_extractive_answerer_returns_the_window_unchanged() -> None:
    answerer = ExtractiveAnswerer()
    assert answerer.answer("need", "[1] (Evidence) text") == "[1] (Evidence) text"
    assert answerer.name == "extractive"


def test_llm_answerer_sends_the_window_and_never_the_corpus() -> None:
    """The window is the whole input: an answerer that can see more is not measuring it."""
    seen: dict[str, str] = {}

    class Fake:
        def complete(self, prompt: str, *, system: str | None = None) -> str:
            seen["prompt"] = prompt
            seen["system"] = system or ""
            return "an answer"

    out = LLMAnswerer(Fake()).answer("who has python", "[1] (Skill) python for 5 years")
    assert out == "an answer"
    assert "who has python" in seen["prompt"]
    assert "[1] (Skill) python for 5 years" in seen["prompt"]
    assert "ONLY" in seen["system"]


def test_answer_eval_scores_only_queries_with_gold_evidence() -> None:
    result = run_answer_eval("facet_join", "recruiting", budget_words=150, k=10)
    from semrag.eval.loader import load_golden

    expected = sum(1 for gq in load_golden("recruiting") if gq.relevant_texts)
    assert len(result.per_query) == expected
    assert 0.0 <= result.evidence_recall <= 1.0
    assert result.mean_window_words > 0
    assert result.per_bucket, "answer quality must be readable per stratum"


def test_the_budget_caps_the_window_it_scores() -> None:
    small, large = budget_curve("facet_join", "recruiting", [60, 300])
    assert small.mean_window_words < large.mean_window_words
    assert small.mean_window_words <= 60 * 1.5, "budget is not being applied"


def test_evidence_recall_is_monotone_enough_to_read_as_a_curve() -> None:
    """More budget cannot remove evidence: the window only grows.

    This is what makes the curve interpretable at all. If it ever fails, the budget is
    reordering provisions rather than truncating them, and the knee is meaningless.
    """
    results = budget_curve("facet_join", "recruiting", [60, 150, 300, None])
    recalls = [r.evidence_recall for r in results]
    assert recalls == sorted(recalls), f"evidence recall fell as budget rose: {recalls}"


def test_render_labels_the_extractive_run_as_a_ceiling() -> None:
    """A table that does not say this will be read as answer quality."""
    text = render_budget_curve(budget_curve("facet_join", "recruiting", [60, None]))
    assert "CEILING" in text
    assert "answerer=extractive" in text


def test_window_render_is_numbered_and_carries_roles() -> None:
    from semrag.domains import get_domain
    from semrag.embedding import build_embedding_model
    from semrag.eval.harness import build_index
    from semrag.experiments import build_experiment
    from semrag.settings import load_settings

    domain = get_domain("recruiting")
    model = build_embedding_model(load_settings())
    experiment = build_experiment("role_aware", domain)
    store, artifacts = build_index(experiment, "recruiting", model)
    retriever = experiment.build_retriever(model, store, domain, artifacts)
    hits = retriever.retrieve("candidates with five years of python", 3).hits
    window = render_window(hits, artifacts)
    lines = window.splitlines()
    assert len(lines) == len(hits)
    assert lines[0].startswith("[1] (")
    assert "\n" not in lines[0], "each provision must be one line"


def test_paired_comparison_between_two_answer_evals() -> None:
    """The efficiency claim is a comparison, so it has to carry an interval."""
    from semrag.eval.answer import compare_answers

    lean = run_answer_eval("facet_join", "recruiting", budget_words=95, k=25)
    rich = run_answer_eval("facet_join", "recruiting", budget_words=None, k=25)
    delta = compare_answers(rich, lean)
    assert delta.n == len(lean.per_query)
    assert delta.delta < 0.0, "95 words cannot beat the uncapped window of the same system"
    assert delta.low <= delta.delta <= delta.high
    assert delta.metric == "evidence_recall"


def test_comparison_needs_queries_in_common() -> None:
    from semrag.eval.answer import AnswerEvalResult, compare_answers

    empty = AnswerEvalResult(
        experiment="x", domain="recruiting", answerer="extractive", budget_words=None, k=10
    )
    with pytest.raises(ValueError, match="no queries in common"):
        compare_answers(empty, empty)
