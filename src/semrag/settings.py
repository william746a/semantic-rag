"""Runtime configuration, env-driven (SEMRAG_* / .env).

Env files are resolved relative to the repo root (not the CWD) so the CLI works from
anywhere. The workspace-level ../.env is read first so a shared OPENROUTER_KEY is
picked up; the repo-local .env overrides it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Declared here rather than imported from semrag.eval.metrics: the eval package pulls in
# the harness, which pulls in the embedding factory, which imports these settings.
# `semrag.eval.metrics` owns the SEMANTICS; test_metrics keeps the two defaults in step.
ChunkMetricMode = Literal["coverage", "overlap"]

_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SEMRAG_",
        # Later files take priority: repo-local .env wins over the workspace one.
        env_file=(str(_REPO_ROOT.parent / ".env"), str(_REPO_ROOT / ".env")),
        extra="ignore",
    )

    embedding_backend: str = "sentence-transformers"
    embedding_model: str = "all-MiniLM-L6-v2"
    hashing_dim: int = 256
    top_k: int = 10

    # Chunk-relevance grading (DECISIONS 0012). "coverage" weights a chunk by the share
    # of it that is gold evidence; "overlap" is the pre-0012 binary metric, kept as the
    # off-switch. Both are reported side by side so a moved conclusion can be attributed
    # to the change or to the instrument.
    chunk_metric: ChunkMetricMode = "coverage"
    # A gold span counts as recalled once the top-k chunks jointly cover this share of it.
    chunk_min_coverage: float = Field(ge=0.0, le=1.0, default=0.5)

    # LLM-backed stages (annotator, query classifier, extraction, judge) via OpenRouter.
    # The key is accepted unprefixed (OPENROUTER_KEY) so a workspace .env works as-is.
    openrouter_key: str = Field(
        default="",
        validation_alias=AliasChoices("OPENROUTER_KEY", "SEMRAG_OPENROUTER_KEY"),
    )
    llm_model: str = "anthropic/claude-haiku-4.5"
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_max_tokens: int = 4000
    llm_cache_dir: Path = _REPO_ROOT / ".llm-cache"


def load_settings() -> Settings:
    return Settings()
