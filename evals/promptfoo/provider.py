"""Promptfoo provider: sends each test's question to the running ShopBot app (rag mode)."""

import os

import httpx

APP_URL = os.getenv("APP_URL", "http://app:8000")


def call_api(prompt, options, context):
    r = httpx.post(f"{APP_URL}/chat", json={"mode": "rag", "message": prompt, "session_id": os.urandom(6).hex()},
                   headers={"X-Customer-Id": "C001"}, timeout=120)
    r.raise_for_status()
    data = r.json()
    return {"output": data["answer"],
            "metadata": {"citations": data["citations"], "trace_id": data["trace_id"],
                         "retrieved": data["debug"].get("retrieved", []),
                         "chunks": [c["text"] for c in data["debug"].get("chunks", [])]},
            "tokenUsage": {"prompt": data["usage"]["input_tokens"], "completion": data["usage"]["output_tokens"]}}
