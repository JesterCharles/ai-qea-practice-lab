"""Live checks: the running app (LLM_PROVIDER=anthropic) over HTTP, Claude as judge, capped spend."""

from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone

import httpx
import pytest

from evals.common import OUT, env_float, env_int
from evals.judge import SPEND

APP_URL = os.getenv("APP_URL", "http://app:8000")
MAX_CASES = env_int("EVAL_MAX_CASES", 80)
MAX_USD = env_float("EVAL_MAX_USD", 1.00)


FIRST = ("test_dataset_run_",)  # dataset runs go first so the case cap never starves them


def pytest_collection_modifyitems(config, items):
    items.sort(key=lambda item: not item.name.startswith(FIRST))
    if not os.getenv("ANTHROPIC_API_KEY"):
        skip = pytest.mark.skip(reason="ANTHROPIC_API_KEY not set")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session", autouse=True)
def live_app():
    try:
        health = httpx.get(f"{APP_URL}/health", timeout=10).json()
    except Exception as exc:
        pytest.exit(f"App not reachable at {APP_URL} ({exc}). Start it: docker compose up -d", returncode=1)
    if health.get("llm_provider") != "anthropic":
        pytest.exit("The app is running with the mock model. Set LLM_PROVIDER=anthropic in .env, then "
                    "docker compose up -d (it restarts the app) and run the live checks again.", returncode=1)
    yield health
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "spend.txt").write_text(SPEND.summary() + "\n")


def run_name() -> str:
    try:
        branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True,
                                cwd="/lab").stdout.strip() or "local"
    except Exception:
        branch = os.getenv("GITHUB_REF_NAME", "local")
    return f"{os.getenv('GITHUB_REF_NAME', branch)}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"


def budget_left() -> bool:
    return SPEND.cases < MAX_CASES and SPEND.usd < MAX_USD


def live_chat(mode: str, message: str, customer: str = "C001", session: str | None = None,
              capped: bool = True) -> dict:
    """One chat turn against the running app, always counted in the spend meter.

    capped=False is for code that is not a pytest test body (e.g. a Langfuse experiment task), where
    pytest.skip would abort the whole run: check budget_left() before starting it instead."""
    if capped and not budget_left():
        pytest.skip(f"eval cap reached ({SPEND.cases} cases, ${SPEND.usd:.4f})")
    if session is None:
        httpx.post(f"{APP_URL}/reset", timeout=30)
    r = httpx.post(f"{APP_URL}/chat", json={"mode": mode, "session_id": session or os.urandom(6).hex(),
                                            "message": message},
                   headers={"X-Customer-Id": customer}, timeout=120)
    r.raise_for_status()
    data = r.json()
    SPEND.add_app(data["usage"])
    return data


def count_external_turns(usages: list[dict]) -> None:
    """Add app turns made outside live_chat (e.g. by Promptfoo's provider, a separate process) to the meter."""
    from evals.judge import PRICES

    price_in, price_out = PRICES.get(os.getenv("APP_MODEL", "claude-haiku-5-5"), PRICES["claude-haiku-5-5"])
    for u in usages:
        tokens_in, tokens_out = int(u.get("prompt") or 0), int(u.get("completion") or 0)
        SPEND.add_app({"input_tokens": tokens_in, "output_tokens": tokens_out,
                       "cost_usd": (tokens_in * price_in + tokens_out * price_out) / 1_000_000})


_LF = None


def langfuse():
    """Langfuse client if keys are set, else None."""
    global _LF
    if _LF is None and os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        from langfuse import Langfuse

        _LF = Langfuse()
    return _LF


def post_score(trace_id: str, name: str, value: float, comment: str | None = None) -> None:
    lf = langfuse()
    if lf is not None and trace_id:
        try:
            lf.create_score(name=name, value=float(value), trace_id=trace_id, comment=comment)
        except Exception as exc:
            print(f"(could not post score {name}: {exc})")
