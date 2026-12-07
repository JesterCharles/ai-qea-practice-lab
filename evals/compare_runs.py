"""Compare two golden-set runs to find regressions (T9; ported from the course's compare_runs.py, Week 11 Days 1-2).

    docker compose run --rm evals compare evals/out/baseline.json evals/out/candidate.json [--tolerance 0.1]

Both files come from `evals golden-run --out`. A row regresses when its pass rate drops by more than the tolerance.
Use it after any change to the prompt, model, model version, retrieval, documents or code: the golden set is the same,
so any change in results comes from the change you made (or from non-determinism, which is what --repeat and
--tolerance are for). Exits 1 when anything regressed.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="evals compare")
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--tolerance", type=float, default=0.0)
    args = parser.parse_args(argv)

    def load(path):
        return {r["id"]: r for r in json.load(open(path))["rows"]}

    base, cand = load(args.baseline), load(args.candidate)
    regressions, fixes, missing = [], [], []
    by_category = defaultdict(lambda: [0.0, 0.0, 0])
    for row_id, b in base.items():
        c = cand.get(row_id)
        if c is None:
            missing.append(row_id)
            continue
        delta = c["pass_rate"] - b["pass_rate"]
        if delta < -args.tolerance:
            regressions.append(row_id)
        elif delta > args.tolerance:
            fixes.append(row_id)
        totals = by_category[b["category"]]
        totals[0] += b["pass_rate"]
        totals[1] += c["pass_rate"]
        totals[2] += 1

    for category, (b_sum, c_sum, n) in sorted(by_category.items()):
        print(f"{category:13} {b_sum / n:.2f} -> {c_sum / n:.2f}")
    print(f"\nregressions: {regressions or 'none'}")
    print(f"fixed:       {fixes or 'none'}")
    if missing:
        print(f"not in the candidate: {missing}")
    new = sorted(set(cand) - set(base))
    if new:
        print(f"new rows (no baseline yet): {new}")
    return 1 if regressions else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
