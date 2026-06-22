"""Runtime configuration, env-driven (SEMRAG_* / .env)."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SEMRAG_", env_file=".env", extra="ignore")

    embedding_backend: str = "sentence-transformers"
    embedding_model: str = "all-MiniLM-L6-v2"
    hashing_dim: int = 256
    top_k: int = 10


def load_settings() -> Settings:
    return Settings()
