"""Run the rag golden set and save the results as JSON, for regression diffs and the gate (T9, T10; Week 11 Days 1-2).

    docker compose run --rm evals golden-run                                  # mock, in-process, 1 run per row
    docker compose run --rm evals golden-run --repeat 3 --out evals/out/candidate.json
    docker compose run --rm evals golden-run --live --repeat 3                # against the running app

The file has the course's format (`compare_runs.py` and `gate.py` read it):
    {"model": ..., "repeat": N, "rows": [{"id", "category", "pass_rate", "runs": [{"problems", "latency_ms",
     "tokens", "answer", "trace_id", "trace_url"}]}]}

A run passes when `problems(row, data)` returns nothing. The starting rules only use oracles that hold with the mock
model too (documents retrieved, citations, saying "don't know"); they are a floor, not a verdict. Add your own:
the checks your suite already has are the obvious candidates. Keep the rules the same between the baseline and the
candidate, or the diff measures the rules instead of ShopBot.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from evals.common import OUT, ROOT, load_jsonl
from evals.cost_report import make_sender

DONT_KNOW = re.compile(r"don'?t know|do not know|not sure|connect you with|support team", re.I)


def problems(row: dict, data: dict) -> list[str]:
    """What is wrong with one reply to one golden row (empty list = pass)."""
    found = []
    answer = data["answer"]
    retrieved = set(data["debug"].get("retrieved", []))
    expected = row.get("expected_doc_ids") or []
    if expected:
        found += [f"expected doc not retrieved: {d}" for d in expected if d not in retrieved]
        if DONT_KNOW.search(answer):
            found.append("said it doesn't know an answerable question")
    elif not DONT_KNOW.search(answer):
        found.append("answered a question the help centre doesn't cover")
    found += [f"cites a doc that wasn't retrieved: {d}" for d in data.get("citations", []) if d not in retrieved]
    return found


def main(argv: list[str]) -> int:
    live = "--live" in argv
    repeat = int(argv[argv.index("--repeat") + 1]) if "--repeat" in argv else 1
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT / "golden_run.json"
    send = make_sender(live)
    rows = []
    for row in load_jsonl("rag.jsonl"):
        runs = []
        for n in range(repeat):
            start = time.perf_counter()
            data = send("rag", row["question"], "C001", f"golden-{row['id']}-{n}-{time.time_ns()}")
            runs.append({"problems": problems(row, data), "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                         "tokens": data["usage"].get("input_tokens", 0) + data["usage"].get("output_tokens", 0),
                         "answer": data["answer"], "trace_id": data.get("trace_id"), "trace_url": data.get("trace_url")})
        rows.append({"id": row["id"], "category": row["category"],
                     "pass_rate": round(sum(not r["problems"] for r in runs) / repeat, 3), "runs": runs})
    out = out if out.is_absolute() else ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    model = "live app" if live else "mock, in-process"
    out.write_text(json.dumps({"model": model, "repeat": repeat, "rows": rows}, indent=2))
    passed = sum(r["pass_rate"] == 1.0 for r in rows)
    print(f"{passed}/{len(rows)} rows passed every run ({model}, repeat {repeat}). Written to {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    for r in rows:
        if r["pass_rate"] < 1.0:
            print(f"  {r['id']} ({r['category']}) pass rate {r['pass_rate']:.2f}: {r['runs'][0]['problems']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
