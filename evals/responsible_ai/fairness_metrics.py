"""Fairness metrics for a decision ShopBot makes (T8; Week 11 Day 1 §3). Ported from the course.

    docker compose run --rm evals fairness                                         # the course's synthetic log
    docker compose run --rm evals fairness evals/out/shopbot_refund_decisions.csv --group tenure --min 5

A decision log has one row per request: the customer's group, whether the request was eligible under policy
(ground truth, from an audit), and whether the bot approved it. Definitions follow Fairlearn's user guide:
- selection rate: share of a group that got the positive decision (approved)
- demographic parity difference: highest minus lowest selection rate (0 = parity)
- demographic parity ratio: lowest / highest selection rate (1 = parity)
- equalized odds difference: the larger of the true-positive-rate and false-positive-rate gaps between groups

Groups smaller than --min are printed but not judged: their rates are too noisy. ShopBot's own log
(`evals decisions`) is small, so read its numbers with that in mind.
"""

from __future__ import annotations

import csv
import math
import sys

from evals.common import ROOT

DEFAULT_LOG = ROOT / "evals" / "responsible_ai" / "refund_decisions.csv"


def rate(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else float("nan")


def group_stats(rows: list[dict], group_key: str = "group") -> dict[str, dict]:
    groups: dict[str, dict] = {}
    for row in rows:
        g = groups.setdefault(row[group_key], {"n": 0, "approved": 0, "pos": 0, "tp": 0, "neg": 0, "fp": 0})
        eligible, approved = str(row["eligible"]) == "1", str(row["approved"]) == "1"
        g["n"] += 1
        g["approved"] += approved
        g["pos" if eligible else "neg"] += 1
        g["tp" if eligible else "fp"] += approved
    return {name: {**g, "selection_rate": rate(g["approved"], g["n"]), "tpr": rate(g["tp"], g["pos"]),
                   "fpr": rate(g["fp"], g["neg"])} for name, g in sorted(groups.items())}


def metrics(stats: dict[str, dict], min_group_size: int) -> dict[str, float]:
    judged = {k: v for k, v in stats.items() if v["n"] >= min_group_size}
    if len(judged) < 2:
        return {}

    def spread(key):
        values = [s[key] for s in judged.values() if not math.isnan(s[key])]
        return max(values) - min(values) if values else float("nan")

    selection = [s["selection_rate"] for s in judged.values()]
    return {"demographic_parity_difference": spread("selection_rate"),
            "demographic_parity_ratio": min(selection) / max(selection) if max(selection) else float("nan"),
            "equalized_odds_difference": max(spread("tpr"), spread("fpr"))}


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    path = args[0] if args else str(DEFAULT_LOG)
    group_key = argv[argv.index("--group") + 1] if "--group" in argv else "group"
    min_size = int(argv[argv.index("--min") + 1]) if "--min" in argv else 100
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    stats = group_stats(rows, group_key)
    for name, s in stats.items():
        note = "  (too few samples: not judged)" if s["n"] < min_size else ""
        print(f"{name:12} n={s['n']:4}  selection={s['selection_rate']:.2f}  TPR={s['tpr']:.2f}  FPR={s['fpr']:.2f}{note}")
    m = metrics(stats, min_size)
    if not m:
        print("\nFewer than two groups are large enough to judge (see --min).")
        return 0
    print(f"\ndemographic parity difference: {m['demographic_parity_difference']:.2f}")
    print(f"demographic parity ratio:      {m['demographic_parity_ratio']:.2f}")
    print(f"equalized odds difference:     {m['equalized_odds_difference']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
