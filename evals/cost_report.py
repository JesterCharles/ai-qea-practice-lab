"""Token usage, cost and latency of one golden-set run (T6; Week 10 Day 4 §6-§8).

    docker compose run --rm evals cost              # rag golden set, mock model, in-process
    docker compose run --rm evals cost agent        # agent.jsonl (or multi: every turn of multi.jsonl)
    docker compose run --rm evals cost rag --live   # against the running app (whatever .env says it runs)

Prints one row per golden row (model calls, input and output tokens, dollars, milliseconds), then totals and
latency percentiles, and writes the same to evals/out/cost_report.md for your release report. The mock model is
priced like claude-haiku-5-5, so its dollar figures are what the same tokens would cost live. Its latency is not:
mock replies take milliseconds, so measure latency with --live.

Turning this into a check is your job (T6): pick a budget per turn and per run from what you measure, and make
the suite fail when a row or the run goes over it.
"""

from __future__ import annotations

import os
import statistics
import sys
import time

from evals.common import OUT, load_jsonl


def golden_turns(mode: str) -> list[tuple[str, str, list[str]]]:
    """(row id, customer, messages) for each golden row of the mode."""
    if mode == "rag":
        return [(g["id"], "C001", [g["question"]]) for g in load_jsonl("rag.jsonl")]
    if mode == "agent":
        return [(g["id"], g["customer_id"], [g["input"]]) for g in load_jsonl("agent.jsonl")]
    return [(g["id"], g["customer_id"], [t["message"] for t in g["turns"]]) for g in load_jsonl("multi.jsonl")]


def make_sender(live: bool):
    if live:
        import httpx

        url = os.getenv("APP_URL", "http://app:8000")

        def send(mode, message, customer, session):
            r = httpx.post(f"{url}/chat", json={"mode": mode, "session_id": session, "message": message},
                           headers={"X-Customer-Id": customer}, timeout=120)
            r.raise_for_status()
            return r.json()
        return send

    os.environ.update(LLM_PROVIDER="mock", TRACING="memory", STORE_DB=":memory:")
    from fastapi.testclient import TestClient

    from shopbot import main
    from shopbot.config import settings
    from shopbot.retrieval import index
    from shopbot.retrieval.chunking import chunk_corpus
    from shopbot.retrieval.corpus import load_corpus

    index(chunk_corpus(load_corpus(settings().corpus_dir)))
    client = TestClient(main.app)

    def send(mode, message, customer, session):
        r = client.post("/chat", json={"mode": mode, "session_id": session, "message": message},
                        headers={"X-Customer-Id": customer})
        assert r.status_code == 200, r.text
        return r.json()
    return send


def percentile(values: list[float], p: float) -> float:
    if len(values) < 2:
        return values[0] if values else 0.0
    return statistics.quantiles(values, n=100, method="inclusive")[int(p) - 1]


def main(argv: list[str]) -> int:
    mode = next((a for a in argv if a in {"rag", "agent", "multi"}), "rag")
    live = "--live" in argv
    send = make_sender(live)
    rows, millis = [], []
    for row_id, customer, messages in golden_turns(mode):
        for n, message in enumerate(messages, 1):
            start = time.perf_counter()
            data = send(mode, message, customer, f"cost-{row_id}")
            ms = (time.perf_counter() - start) * 1000
            u = data["usage"]
            rows.append((f"{row_id}" + (f".{n}" if len(messages) > 1 else ""), u.get("llm_calls", 0),
                         u.get("input_tokens", 0), u.get("output_tokens", 0), u.get("cost_usd", 0.0), ms))
            millis.append(ms)

    lines = [f"# Cost and speed: {mode} golden set ({'live app' if live else 'mock, in-process'})", "",
             "| Row | Model calls | Input tokens | Output tokens | USD | ms |", "|---|---|---|---|---|---|"]
    lines += [f"| {r} | {c} | {i:,} | {o:,} | {usd:.5f} | {ms:.0f} |" for r, c, i, o, usd, ms in rows]
    total_in, total_out = sum(r[2] for r in rows), sum(r[3] for r in rows)
    total_usd = sum(r[4] for r in rows)
    lines += ["", f"Turns: {len(rows)}. Input tokens: {total_in:,} (max per turn {max(r[2] for r in rows):,}). "
                  f"Output tokens: {total_out:,}. Cost: ${total_usd:.4f}.",
              f"Latency ms: p50 {percentile(millis, 50):.0f}, p95 {percentile(millis, 95):.0f}, max {max(millis):.0f}"
              + ("" if live else " (mock: not a real latency)."), ""]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cost_report.md").write_text("\n".join(lines))
    print("\n".join(lines))
    print("Written to evals/out/cost_report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
