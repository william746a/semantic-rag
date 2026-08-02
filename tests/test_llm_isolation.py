"""Mixed-stage LLM isolation: classifier-only vs annotator-only vs full swap.

These experiments used to live only in notebooks/openrouter_stage_isolation.ipynb.
They are now first-class registry experiments so decision-report Q4 can attribute
OpenRouter gains to the query classifier vs the index-side annotator.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from semrag.domains import get_domain
from semrag.experiments import LLM_ISOLATION, build_experiment
from semrag.query.classifier import HeuristicQueryClassifier
from semrag.query.classifier_llm import LLMQueryClassifier
from semrag.stages.annotator_heuristic import HeuristicAnnotator
from semrag.stages.annotator_llm import LLMAnnotator
from semrag.stages.parser_markdown import MarkdownParser


class FakeLLM:
    """Scripted LLMClient: returns queued replies, records prompts."""

    def __init__(self, replies: list[object] | None = None) -> None:
        self._replies = list(replies or [])
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.prompts.append(prompt)
        if not self._replies:
            return "{}"
        return json.dumps(self._replies.pop(0))

    def complete_json(self, prompt: str, *, system: str | None = None) -> object:
        self.prompts.append(prompt)
        if not self._replies:
            return {}
        return self._replies.pop(0)


@pytest.fixture(autouse=True)
def _hashing_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SEMRAG_EMBEDDING_BACKEND", "hashing")


@pytest.fixture
def fake_llm_client(monkeypatch: pytest.MonkeyPatch) -> FakeLLM:
    """LLM-backed experiments call build_llm_client() at construction time."""
    fake = FakeLLM()

    def _build(*_args: Any, **_kwargs: Any) -> FakeLLM:
        return fake

    monkeypatch.setattr("semrag.experiments.registry.build_llm_client", _build)
    return fake


def test_llm_isolation_experiments_are_registered(fake_llm_client: FakeLLM) -> None:
    domain = get_domain("recruiting")
    for name in LLM_ISOLATION:
        assert build_experiment(name, domain).name == name
    assert build_experiment("full_join_llm_classifier_only", domain).name == (
        "full_join_llm_classifier_only"
    )


def test_classifier_only_uses_heuristic_annotator(fake_llm_client: FakeLLM) -> None:
    domain = get_domain("recruiting")
    exp = build_experiment("role_aware_llm_classifier_only", domain)
    assert isinstance(exp.annotator, HeuristicAnnotator)


def test_annotator_only_uses_llm_annotator(fake_llm_client: FakeLLM) -> None:
    domain = get_domain("recruiting")
    exp = build_experiment("role_aware_llm_annotator_only", domain)
    assert isinstance(exp.annotator, LLMAnnotator)


def test_mixed_stages_with_fake_llm_are_standoff_safe() -> None:
    """Offline smoke: LLM annotator + heuristic classifier stay standoff/closed-set."""
    domain = get_domain("recruiting")
    doc = MarkdownParser().parse(
        "alice",
        "# Alice\n\n- reduced p99 latency 40%\n- proficient in python\n",
        "recruiting",
    )
    fake = FakeLLM(
        [
            [
                {"i": 0, "tag": "Evidence", "confidence": 0.9},
                {"i": 1, "tag": "Skill", "confidence": 0.85},
            ]
        ]
    )
    spans = LLMAnnotator(domain, fake).annotate(doc)
    before = doc.source_text
    assert all(s.tag in set(domain.rhetorical_tags) for s in spans)
    assert doc.source_text == before

    intent = HeuristicQueryClassifier(domain).classify("evidence of python latency improvements")
    assert intent.raw == "evidence of python latency improvements"
    assert fake.prompts
    assert len(fake._replies) == 0


def test_llm_classifier_only_does_not_need_annotator_calls() -> None:
    domain = get_domain("recruiting")
    fake = FakeLLM([{"roles": ["Evidence", "Skill"], "free_text": "python payments"}])
    intent = LLMQueryClassifier(domain, fake).classify("python demonstrated by shipped systems")
    assert intent.roles == ("Evidence", "Skill")
    assert intent.free_text == "python payments"


def test_classifier_only_matches_heuristic_index_wiring(fake_llm_client: FakeLLM) -> None:
    """Classifier-only must not change the index: same chunker/embedder as role_aware."""
    from semrag.eval.harness import run_experiment

    baseline = run_experiment("role_aware", "recruiting", k=5)
    assert baseline.num_vectors > 0
    assert baseline.num_docs >= 14

    exp = build_experiment("role_aware_llm_classifier_only", get_domain("recruiting"))
    heuristic = build_experiment("role_aware", get_domain("recruiting"))
    assert isinstance(exp.annotator, HeuristicAnnotator)
    assert type(exp.chunker) is type(heuristic.chunker)
    assert type(exp.embedder) is type(heuristic.embedder)


# --- abstention (ROADMAP section 4 item 3) -------------------------------------------


def test_abstention_prompt_is_only_added_when_asked() -> None:
    """The two rungs must differ in the system prompt and nothing else."""
    domain = get_domain("recruiting")

    class RecordingLLM(FakeLLM):
        systems: list[str | None] = []

        def complete_json(self, prompt: str, *, system: str | None = None) -> object:
            RecordingLLM.systems.append(system)
            return {"roles": [], "free_text": prompt}

    RecordingLLM.systems = []
    LLMQueryClassifier(domain, RecordingLLM()).classify("who is bob martinez")
    LLMQueryClassifier(domain, RecordingLLM(), abstain=True).classify("who is bob martinez")
    plain, abstaining = RecordingLLM.systems
    assert plain is not None and abstaining is not None
    assert abstaining.startswith(plain), "abstention must extend the prompt, not replace it"
    assert "empty list" in abstaining.lower()
    assert "empty list" not in plain.lower()


def test_an_empty_role_list_is_honoured_not_backfilled() -> None:
    """The failure mode this exists to remove: naming a role when the answer is none.

    A fallback to the heuristic rules on an empty reply would reinstate exactly the
    over-firing that costs 0.084 (FINDINGS section 2.6), so an empty list must survive
    all the way into the QueryIntent.
    """
    domain = get_domain("recruiting")
    fake = FakeLLM([{"roles": [], "free_text": "bob martinez"}])
    classifier = LLMQueryClassifier(domain, fake, abstain=True)
    intent = classifier.classify("who is bob martinez")
    assert intent.roles == ()
    assert intent.free_text == "bob martinez"
    assert classifier.abstained == 1
    assert classifier.abstention_rate == 1.0


def test_abstention_rate_is_reported_so_a_run_cannot_claim_it_falsely() -> None:
    domain = get_domain("recruiting")
    fake = FakeLLM(
        [
            {"roles": ["Evidence"], "free_text": "a"},
            {"roles": [], "free_text": "b"},
            {"roles": ["Skill"], "free_text": "c"},
            {"roles": ["NotATag"], "free_text": "d"},
        ]
    )
    classifier = LLMQueryClassifier(domain, fake)
    for q in ("a", "b", "c", "d"):
        classifier.classify(q)
    # The unknown tag is dropped, so that query abstains in effect - and is counted.
    assert classifier.classified == 4
    assert classifier.abstained == 2
    assert classifier.abstention_rate == 0.5


def test_abstaining_rung_is_registered_and_matches_its_pair(fake_llm_client: FakeLLM) -> None:
    domain = get_domain("recruiting")
    abstaining = build_experiment("role_aware_llm_classifier_abstain", domain)
    paired = build_experiment("role_aware_llm_classifier_only", domain)
    assert abstaining.name == "role_aware_llm_classifier_abstain"
    assert type(abstaining.annotator) is type(paired.annotator)
    assert type(abstaining.chunker) is type(paired.chunker)
    assert type(abstaining.embedder) is type(paired.embedder)
