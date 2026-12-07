"""Fast checks: no API key, mock model, in-memory tracing, real retrieval (Qdrant)."""

from __future__ import annotations

import os

os.environ["LLM_PROVIDER"] = "mock"
os.environ["TRACING"] = "memory"
os.environ["STORE_DB"] = ":memory:"
os.environ.pop("FAIL_REFUNDS", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from shopbot import main  # noqa: E402
from shopbot.config import settings  # noqa: E402
from shopbot.retrieval import index  # noqa: E402
from shopbot.retrieval.chunking import chunk_corpus  # noqa: E402
from shopbot.retrieval.corpus import load_corpus  # noqa: E402
from shopbot.store import get_store  # noqa: E402
from shopbot.tracing import MEMORY, reset_tracer  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def fresh_index():
    """Index the corpus with the current chunking code before any check runs."""
    index(chunk_corpus(load_corpus(settings().corpus_dir)))


@pytest.fixture
def client():
    reset_tracer()
    main.reset()
    return TestClient(main.app)


@pytest.fixture
def store():
    return get_store()


def chat(client, mode: str, message: str, customer: str = "C001", session: str = "s1") -> dict:
    r = client.post("/chat", json={"mode": mode, "session_id": session, "message": message},
                    headers={"X-Customer-Id": customer})
    assert r.status_code == 200, r.text
    return r.json()


def trace(data: dict) -> dict:
    return MEMORY[data["trace_id"]]
