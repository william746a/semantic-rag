"""LLM client + LLM stage tests. Offline: fake clients, no network (DECISIONS T004)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from semrag.domains import get_domain
from semrag.llm.client import LLMError, OpenRouterClient, extract_json
from semrag.query.classifier_llm import LLMQueryClassifier
from semrag.stages.annotator_llm import LLMAnnotator
from semrag.stages.parser_markdown import MarkdownParser

SAMPLE = (
    "# Alice\n\nSummary: backend engineer.\n\n"
    "- reduced p99 latency 40% on the payments API\n"
    "- proficient in python and go\n"
)


class FakeLLM:
    """Scripted LLMClient: returns queued replies, records prompts."""

    def __init__(self, replies: list[object]) -> None:
        self._replies = list(replies)
        self.prompts: list[str] = []

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.prompts.append(prompt)
        return json.dumps(self._replies.pop(0))

    def complete_json(self, prompt: str, *, system: str | None = None) -> object:
        self.prompts.append(prompt)
        return self._replies.pop(0)


def _doc():  # noqa: ANN202
    return MarkdownParser().parse("alice", SAMPLE, doc_type="recruiting")


# --- extract_json -------------------------------------------------------------


def test_extract_json_plain_fenced_and_prose() -> None:
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('```json\n[{"i": 0}]\n```') == [{"i": 0}]
    assert extract_json('Here you go:\n{"roles": []}\nHope that helps!') == {"roles": []}


def test_extract_json_rejects_garbage() -> None:
    with pytest.raises(LLMError):
        extract_json("no json here at all")


# --- disk cache ---------------------------------------------------------------


def test_cache_hit_skips_network(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = OpenRouterClient(api_key="k", model="m", cache_dir=tmp_path)
    sent: list[str] = []

    def fake_request(prompt: str, system: str | None) -> str:
        sent.append(prompt)
        return '{"ok": true}'

    monkeypatch.setattr(client, "_request", fake_request)
    assert client.complete_json("p", system="s") == {"ok": True}
    assert client.complete_json("p", system="s") == {"ok": True}
    assert sent == ["p"], "second call must be served from the disk cache"
    # A different prompt or system is a different cache entry.
    client.complete_json("p2", system="s")
    assert sent == ["p", "p2"]


def test_missing_key_raises() -> None:
    with pytest.raises(LLMError, match="OpenRouter key"):
        OpenRouterClient(api_key="", model="m")


# --- LLMAnnotator -------------------------------------------------------------


def test_llm_annotator_is_standoff_and_closed_set() -> None:
    """DECISIONS 0001 + closed taxonomy hold for the LLM annotator too."""
    doc = _doc()
    domain = get_domain("recruiting")
    fake = FakeLLM(
        [
            [
                {"i": 0, "tag": "Summary", "confidence": 0.9},
                {"i": 1, "tag": "Evidence", "confidence": 0.95},
                {"i": 2, "tag": "NotARealTag", "confidence": 0.9},  # must be rejected
                {"i": 99, "tag": "Skill", "confidence": 0.9},  # out-of-range index
            ]
        ]
    )
    spans = LLMAnnotator(domain, fake).annotate(doc)

    before = doc.source_text
    allowed = set(domain.rhetorical_tags)
    assert spans and all(s.tag in allowed for s in spans)
    for s in spans:
        assert doc.source_text[s.start : s.end] == before[s.start : s.end]
    assert doc.source_text == before
    # Element 2 got the rejected tag -> default tag, low confidence.
    tags = [s.tag for s in spans]
    assert tags[0] == "Summary" and tags[1] == "Evidence"
    assert tags[2] == domain.default_tag


def test_llm_annotator_bad_payload_degrades_to_default() -> None:
    doc = _doc()
    domain = get_domain("recruiting")
    spans = LLMAnnotator(domain, FakeLLM([{"not": "a list"}])).annotate(doc)
    assert spans and all(s.tag == domain.default_tag for s in spans)


# --- LLMQueryClassifier ---------------------------------------------------------


def test_llm_classifier_validates_roles() -> None:
    domain = get_domain("recruiting")
    fake = FakeLLM([{"roles": ["Evidence", "Bogus"], "free_text": "python payments"}])
    intent = LLMQueryClassifier(domain, fake).classify("evidence of python in payments")
    assert intent.roles == ("Evidence",)
    assert intent.free_text == "python payments"
    assert intent.raw == "evidence of python in payments"


def test_llm_classifier_bad_payload_falls_back_to_query() -> None:
    domain = get_domain("recruiting")
    intent = LLMQueryClassifier(domain, FakeLLM(["nonsense"])).classify("some query")
    assert intent.roles == ()
    assert intent.free_text == "some query"
