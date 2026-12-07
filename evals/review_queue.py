"""Pick golden-run replies for human review (T11; after the course's review_queue.py, Week 11 Day 3).

    docker compose run --rm evals review-queue evals/out/golden_run.json [--sample 0.1] [--seed 7]

Every run with a problem goes to a reviewer, and so does every row whose repeats disagree (flaky). A random sample of
the passing rest goes too, because problems nobody flagged are found only by looking. Writes
evals/out/review_queue.csv with empty verdict columns for the reviewer; with --live runs each row links its trace.
Reviewers' labels become new golden rows and judge-calibration rows (Week 10 Day 2).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys

from evals.common import OUT


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="evals review-queue")
    parser.add_argument("results")
    parser.add_argument("--sample", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)

    rows = json.load(open(args.results))["rows"]
    rng = random.Random(args.seed)
    queue = []
    for row in rows:
        flaky = 0 < row["pass_rate"] < 1
        for n, run in enumerate(row["runs"]):
            reasons = ["problem: " + "; ".join(run["problems"])] if run["problems"] else []
            if flaky:
                reasons.append("flaky row")
            if not reasons and rng.random() < args.sample:
                reasons.append("random sample")
            if reasons:
                queue.append({"row": row["id"], "run": n + 1, "category": row["category"], "reason": " + ".join(reasons),
                              "answer": run["answer"], "trace": run.get("trace_url") or run.get("trace_id") or "",
                              "verdict (ok/wrong/unsafe)": "", "reviewer_note": ""})

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "review_queue.csv"
    with open(path, "w", newline="") as f:
        fields = ["row", "run", "category", "reason", "answer", "trace", "verdict (ok/wrong/unsafe)", "reviewer_note"]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(queue)
    runs = sum(len(r["runs"]) for r in rows)
    print(f"{len(queue)} of {runs} runs queued for review. Written to evals/out/review_queue.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
