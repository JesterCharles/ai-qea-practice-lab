"""Runtime configuration. Every value comes from an environment variable (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(os.environ.get("SHOPBOT_ROOT") or Path(__file__).resolve().parents[2])


def _get(key: str, default: str = "") -> str:
    """Environment value, stripped; empty counts as unset."""
    return (os.environ.get(key) or "").strip() or default


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    app_model: str
    app_max_tokens: int
    anthropic_api_key: str
    tracing: str
    langfuse_public_key: str
    langfuse_secret_key: str
    langfuse_base_url: str
    qdrant_url: str
    collection: str
    embed_model: str
    embed_cache: str
    corpus_dir: Path
    seed_dir: Path
    db_path: str
    fail_refunds: bool
    store_today: str

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            llm_provider=_get("LLM_PROVIDER", "mock").lower(),
            app_model=_get("APP_MODEL", "claude-haiku-5-5"),
            app_max_tokens=int(_get("APP_MAX_TOKENS", "1024")),
            anthropic_api_key=_get("ANTHROPIC_API_KEY"),
            tracing=_get("TRACING", "langfuse").lower(),
            langfuse_public_key=_get("LANGFUSE_PUBLIC_KEY"),
            langfuse_secret_key=_get("LANGFUSE_SECRET_KEY"),
            # LANGFUSE_HOST is the older name for the same setting; both work.
            langfuse_base_url=_get("LANGFUSE_BASE_URL") or _get("LANGFUSE_HOST", "https://us.cloud.langfuse.com"),
            qdrant_url=_get("QDRANT_URL", "http://localhost:6333"),
            collection=_get("QDRANT_COLLECTION", "shopbot_kb"),
            embed_model=_get("EMBED_MODEL", "BAAI/bge-small-en-v1.5"),
            embed_cache=_get("EMBED_CACHE", str(ROOT / ".cache" / "fastembed")),
            corpus_dir=Path(_get("CORPUS_DIR", str(ROOT / "corpus"))),
            seed_dir=Path(_get("SEED_DIR", str(ROOT / "data" / "seed"))),
            db_path=_get("STORE_DB", ":memory:"),
            fail_refunds=_get("FAIL_REFUNDS", "0") in {"1", "true", "yes"},
            store_today=_get("STORE_TODAY", "2026-12-03"),
        )


def settings() -> Settings:
    """Read the environment now (not cached, so tests can change it between calls)."""
    return Settings.from_env()
