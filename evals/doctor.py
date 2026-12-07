"""Setup check: `docker compose run --rm evals doctor`. Prints what works and the next step."""

from __future__ import annotations

import os
import time
import uuid

import httpx

OK, BAD, INFO = "✓", "✗", "•"


def line(mark: str, text: str) -> None:
    print(f"  {mark} {text}")


def main() -> int:
    print("ShopBot doctor\n")
    problems: list[str] = []
    provider = os.getenv("LLM_PROVIDER", "mock")
    key = os.getenv("ANTHROPIC_API_KEY", "")

    if os.path.exists("/lab/.env"):
        line(OK, ".env found")
    else:
        line(BAD, ".env missing")
        problems.append("Create it: cp .env.example .env   (PowerShell: Copy-Item .env.example .env)")

    line(INFO, f"LLM_PROVIDER={provider}")
    if key:
        line(OK, "ANTHROPIC_API_KEY is set")
        try:
            import anthropic

            anthropic.Anthropic().models.retrieve(os.getenv("APP_MODEL", "claude-haiku-5-5"))
            line(OK, "Anthropic key works")
        except Exception as exc:
            line(BAD, f"Anthropic key rejected: {type(exc).__name__}")
            problems.append("Check ANTHROPIC_API_KEY in .env (a 401 means the key is wrong or revoked).")
    elif provider == "anthropic":
        line(BAD, "ANTHROPIC_API_KEY is empty but LLM_PROVIDER=anthropic")
        problems.append("Add ANTHROPIC_API_KEY to .env, or set LLM_PROVIDER=mock to practise offline.")
    else:
        line(INFO, "No ANTHROPIC_API_KEY: mock model only; live checks will be skipped")

    app = os.getenv("APP_URL", "http://app:8000")
    try:
        health = httpx.get(f"{app}/health", timeout=5).json()
        line(OK, f"App is up ({health['llm_provider']} model, tracing {health['tracing']})")
        if health["llm_provider"] != provider:
            line(BAD, f"App runs {health['llm_provider']} but .env says {provider}")
            problems.append("Restart the app so it picks up .env: docker compose up -d")
    except Exception:
        health = None
        line(BAD, f"App not reachable at {app}")
        problems.append("Start the stack: docker compose up -d --build   (then open http://localhost:8000)")

    try:
        info = httpx.get(f"{os.getenv('QDRANT_URL', 'http://qdrant:6333')}/collections/shopbot_kb", timeout=5).json()
        count = info["result"]["points_count"]
        line(OK if count else BAD, f"Vector index has {count} chunks")
        if not count:
            problems.append("Re-index: docker compose run --rm indexer")
    except Exception:
        line(BAD, "Vector index not found")
        problems.append("Index the corpus: docker compose run --rm indexer")

    pk, sk = os.getenv("LANGFUSE_PUBLIC_KEY", ""), os.getenv("LANGFUSE_SECRET_KEY", "")
    host = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST") or "https://us.cloud.langfuse.com"
    if not (pk and sk):
        line(INFO, "Langfuse keys not set: tracing is off (the app still works)")
        problems.append("Recommended: add your Langfuse keys and base URL to .env (README step 5), then docker compose up -d")
    else:
        try:
            from langfuse import Langfuse

            lf = Langfuse(public_key=pk, secret_key=sk, base_url=host)
            if not lf.auth_check():
                raise RuntimeError("auth check failed")
            line(OK, f"Langfuse keys accepted ({host})")
            trace_id = lf.create_trace_id(seed=uuid.uuid4().hex)
            with lf.start_as_current_observation(name="doctor", trace_context={"trace_id": trace_id},
                                                 input={"check": "doctor"}) as span:
                span.update(output={"ok": True})
            lf.flush()
            received, last_error = False, None
            for _ in range(12):
                time.sleep(2.5)
                try:
                    if lf.api.observations.get_many(trace_id=trace_id, limit=1).data:
                        received = True
                        break
                except Exception as exc:  # not indexed yet, or an API error worth showing
                    last_error = exc
            if received:
                line(OK, "Langfuse: test trace received")
            else:
                line(BAD, "Langfuse: test trace not visible after 30s"
                     + (f" (last error: {type(last_error).__name__}: {str(last_error)[:120]})" if last_error else ""))
                problems.append("Check LANGFUSE_BASE_URL matches your project's region (EU cloud.langfuse.com or "
                                "US us.cloud.langfuse.com), then run doctor again.")
        except Exception as exc:
            line(BAD, f"Langfuse: {exc}")
            problems.append("Check the Langfuse keys and LANGFUSE_BASE_URL (region) in .env.")

    print()
    if problems:
        print("Next step:\n  " + problems[0])
        for p in problems[1:]:
            print("  then: " + p)
        return 1 if health is None else 0
    print("All green. Next step: open Langfuse -> Traces and find your question's trace,\n"
          "then run: docker compose run --rm evals sync-datasets   and   docker compose run --rm evals")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
