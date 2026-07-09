"""Runtime configuration, env-driven (SEMRAG_* / .env).

Env files are resolved relative to the repo root (not the CWD) so the CLI works from
anywhere. The workspace-level ../.env is read first so a shared OPENROUTER_KEY is
picked up; the repo-local .env overrides it.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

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
