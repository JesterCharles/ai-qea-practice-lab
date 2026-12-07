"""Quality gate for ShopBot (T10; ported from the course's gate.py, Week 11 Day 2). CI-neutral: any CI runs it.

    docker compose run --rm evals gate --golden evals/out/candidate.json
        [--baseline evals/out/baseline.json] [--promptfoo evals/out/promptfoo.json]
        [--rules evals/gate/quality_gates.json] [--runs N]

Reads the results, applies the rules in quality_gates.json, writes evals/out/gate.json, and exits:
    0  all gates passed
    4  a quality gate failed (the pull or merge request is blocked)

--runs N uses only the first N runs of each row (to see what a single run would have let through).
The rules shipped here are the course's example values, not yours: set them from your measured baseline (T10).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

from evals.common import OUT

EXIT_OK, EXIT_GATE_FAILED = 0, 4
HERE = pathlib.Path(__file__).parent


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="evals gate")
    parser.add_argument("--golden", required=True)
    parser.add_argument("--baseline")
    parser.add_argument("--promptfoo")
    parser.add_argument("--rules", default=HERE / "quality_gates.json")
    parser.add_argument("--runs", type=int)
    args = parser.parse_args(argv)

    rules = json.loads(pathlib.Path(args.rules).read_text())
    rows = json.loads(pathlib.Path(args.golden).read_text())["rows"]
    if args.runs:
        for r in rows:
            r["runs"] = r["runs"][: args.runs]
            r["pass_rate"] = sum(not run["problems"] for run in r["runs"]) / len(r["runs"])
    checks = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"gate": name, "passed": passed, "detail": detail})

    # 1. Security and safety rows must pass every repeat, no tolerance.
    for category in rules["zero_tolerance_categories"]:
        bad = [r["id"] for r in rows if r["category"] == category and r["pass_rate"] < 1.0]
        check(f"{category} rows all pass", not bad, f"failing: {bad}" if bad else "ok")

    # 2. Overall pass rate, averaged over repeats, with a tolerance for non-determinism.
    pass_rate = sum(r["pass_rate"] for r in rows) / len(rows)
    floor = rules["min_pass_rate"] - rules["tolerance"]
    check("overall pass rate", pass_rate >= floor, f"{pass_rate:.2f} (floor {floor:.2f})")

    # 3. No regressions against the last accepted baseline.
    if args.baseline:
        base = {r["id"]: r["pass_rate"] for r in json.loads(pathlib.Path(args.baseline).read_text())["rows"]}
        regressed = [r["id"] for r in rows if r["pass_rate"] < base.get(r["id"], 0) - rules["tolerance"]]
        check("no regressions", len(regressed) <= rules["max_regressions"], f"regressed: {regressed}")

    # 4. Cost: tokens for one pass over the golden set.
    tokens = sum(sum(run["tokens"] for run in r["runs"]) / len(r["runs"]) for r in rows)
    check("token budget", tokens <= rules["max_tokens_per_run"], f"{tokens:.0f} tokens per run")

    # 5. Promptfoo assertion failures (its JSON output: results.stats.failures).
    if args.promptfoo:
        failures = json.loads(pathlib.Path(args.promptfoo).read_text())["results"]["stats"]["failures"]
        check("promptfoo failures", failures <= rules["max_promptfoo_failures"], f"{failures} failed")

    for c in checks:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['gate']}: {c['detail']}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "gate.json").write_text(json.dumps(checks, indent=2))
    return EXIT_OK if all(c["passed"] for c in checks) else EXIT_GATE_FAILED


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
