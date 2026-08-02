"""OpenRouter-backed LLM client for the LLM stages (annotator, classifier, extractors).

Chat-completions only; embeddings stay local (OpenRouter has no embedding endpoint).
Every completion is disk-cached by (model, system, prompt) hash so eval runs are cheap
and reproducible, and tests can replay cached fixtures offline (DECISIONS T004).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Protocol, runtime_checkable

import structlog

from semrag.settings import Settings, load_settings

log = structlog.get_logger(__name__)

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


class LLMError(RuntimeError):
    """Raised when the LLM is unavailable or returns unusable output."""


@runtime_checkable
class LLMClient(Protocol):
    """Minimal completion interface the LLM stages depend on (inject fakes in tests)."""

    def complete(self, prompt: str, *, system: str | None = None) -> str: ...

    def complete_json(self, prompt: str, *, system: str | None = None) -> object: ...


def extract_json(text: str) -> object:
    """Parse a JSON payload out of a model reply (tolerates fences and prose)."""
    candidates = [text.strip()]
    candidates.extend(m.strip() for m in _FENCE_RE.findall(text))
    # Fall back to the outermost {...} or [...] region.
    for open_ch, close_ch in (("{", "}"), ("[", "]")):
        start, end = text.find(open_ch), text.rfind(close_ch)
        if 0 <= start < end:
            candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    raise LLMError(f"No parseable JSON in model reply: {text[:200]!r}")


class OpenRouterClient:
    """OpenAI-compatible chat completions against OpenRouter, with a disk cache."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        cache_dir: Path | None = None,
        temperature: float = 0.0,
        max_tokens: int = 4000,
    ) -> None:
        if not api_key:
            raise LLMError(
                "No OpenRouter key configured. Set OPENROUTER_KEY (workspace .env) "
                "or SEMRAG_OPENROUTER_KEY."
            )
        self._api_key = api_key
        self._model = model
        self._base_url = base_url
        self._cache_dir = cache_dir
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._client: object | None = None
        self.calls = 0  # network calls actually made (cache misses)

    @property
    def model(self) -> str:
        return self._model

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        cached = self._cache_get(prompt, system)
        if cached is not None:
            return cached
        text = self._request(prompt, system)
        self._cache_put(prompt, system, text)
        return text

    def complete_json(self, prompt: str, *, system: str | None = None) -> object:
        reply = self.complete(prompt, system=system)
        try:
            return extract_json(reply)
        except LLMError:
            # One repair round-trip; also cached, so a bad reply is not re-paid.
            log.warning("llm_json_retry", model=self._model)
            retry_prompt = (
                f"{prompt}\n\nYour previous reply was not valid JSON:\n{reply[:500]}\n"
                "Reply again with ONLY the valid JSON payload, no prose, no fences."
            )
            return extract_json(self.complete(retry_prompt, system=system))

    # -- internals ---------------------------------------------------------

    def _request(self, prompt: str, system: str | None) -> str:
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - install-time guard
            raise LLMError("The 'openai' package is required: pip install -e '.[llm]'") from exc

        if self._client is None:
            self._client = OpenAI(base_url=self._base_url, api_key=self._api_key)
        client: OpenAI = self._client  # type: ignore[assignment]

        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        self.calls += 1
        response = client.chat.completions.create(
            model=self._model,
            messages=messages,  # type: ignore[arg-type]
            temperature=self._temperature,
            # Explicit cap: without it OpenRouter reserves the model's full output
            # budget per request, which low-credit accounts cannot afford (402s).
            max_tokens=self._max_tokens,
        )
        content = response.choices[0].message.content
        if not content:
            raise LLMError(f"Empty completion from {self._model}")
        # str() rather than a bare return: without the optional `llm` extra installed the
        # openai symbols resolve to Any, and mypy rejects returning Any as str.
        return str(content)

    def _cache_key(self, prompt: str, system: str | None) -> str:
        payload = json.dumps(
            {"model": self._model, "system": system or "", "prompt": prompt},
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _cache_path(self, prompt: str, system: str | None) -> Path | None:
        if self._cache_dir is None:
            return None
        return self._cache_dir / f"{self._cache_key(prompt, system)}.json"

    def _cache_get(self, prompt: str, system: str | None) -> str | None:
        path = self._cache_path(prompt, system)
        if path is None or not path.exists():
            return None
        entry = json.loads(path.read_text())
        reply = entry.get("reply")
        return reply if isinstance(reply, str) else None

    def _cache_put(self, prompt: str, system: str | None, reply: str) -> None:
        path = self._cache_path(prompt, system)
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"model": self._model, "system": system, "prompt": prompt, "reply": reply}
        path.write_text(json.dumps(entry, indent=2))


def build_llm_client(settings: Settings | None = None) -> OpenRouterClient:
    s = settings or load_settings()
    return OpenRouterClient(
        api_key=s.openrouter_key,
        model=s.llm_model,
        base_url=s.llm_base_url,
        cache_dir=s.llm_cache_dir,
        max_tokens=s.llm_max_tokens,
    )
