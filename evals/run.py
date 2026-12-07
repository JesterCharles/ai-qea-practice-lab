"""Entry point of the evals container.

    docker compose run --rm evals                 # all checks (fast, then live if a key is set)
    docker compose run --rm evals fast            # no-key checks only
    docker compose run --rm evals llm             # live checks only (needs ANTHROPIC_API_KEY)
    docker compose run --rm evals doctor          # setup check, prints the next step
    docker compose run --rm evals calibrate       # offline judge vs human labels (add --claude for the live judge)
    docker compose run --rm evals sync-datasets   # upload evals/golden/* to Langfuse datasets
    docker compose run --rm evals frameworks      # T4: one golden row through Ragas, DeepEval and Promptfoo
    docker compose run --rm evals cost [mode]     # T6: tokens, cost and latency per golden row (--live: running app)
    docker compose run --rm evals decisions       # T8: ShopBot's refund decision log (agent mode, mock)
    docker compose run --rm evals fairness [csv]  # T8: fairness metrics for a decision log
    docker compose run --rm evals golden-run      # T9: golden set results as JSON (--repeat N, --live, --out path)
    docker compose run --rm evals compare A B     # T9: row-by-row diff of two golden runs
    docker compose run --rm evals gate --golden F # T10: quality gate (exit 0 pass, 4 blocked)
    docker compose run --rm evals review-queue F  # T11: runs a human should review, as a CSV
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from evals.common import OUT, ROOT

AC_RE = re.compile(r"test_(rag|ag|ma|ops)_ac(\d+)", re.I)


def pytest_run(suite: str, extra_env: dict | None = None) -> tuple[int, str]:
    OUT.mkdir(parents=True, exist_ok=True)
    xml = OUT / f"{suite}.xml"
    env = {**os.environ, **(extra_env or {})}
    cmd = [sys.executable, "-m", "pytest", f"evals/{suite}", "-q", "-p", "no:cacheprovider",
           f"--junitxml={xml}", "-o", "junit_family=xunit2", "--show-capture=no", "--tb=line"]
    code = subprocess.call(cmd, cwd=ROOT, env=env)
    return code, str(xml)


def read_junit(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    rows = []
    for case in ET.parse(path).iter("testcase"):
        name = case.get("name", "")
        outcome = "passed"
        message = ""
        for tag in ("failure", "error", "skipped"):
            node = case.find(tag)
            if node is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                message = (node.get("message") or "").splitlines()[0][:220] if node.get("message") else ""
        m = AC_RE.search(name)
        ac = f"{m.group(1).upper()}-AC{m.group(2)}" if m else "-"
        rows.append({"suite": case.get("classname", "").split(".")[1] if "." in case.get("classname", "") else "",
                     "name": name, "ac": ac, "outcome": outcome, "message": message})
    return rows


def write_report(results: dict[str, list[dict]], spend: str = "") -> None:
    lines = ["# ShopBot checks", "", f"Run: {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}", ""]
    by_ac: dict[str, list[str]] = {}
    for rows in results.values():
        for r in rows:
            if r["ac"] != "-":
                by_ac.setdefault(r["ac"], []).append(r["outcome"])
    if by_ac:
        lines += ["## Acceptance criteria", "", "| AC | Result |", "|---|---|"]
        for ac in sorted(by_ac, key=lambda a: (a.split("-")[0], int(a.split("AC")[1]))):
            outs = by_ac[ac]
            verdict = "FAIL" if any(o in {"failed", "error"} for o in outs) else (
                "skipped" if all(o == "skipped" for o in outs) else "pass")
            lines.append(f"| {ac} | {verdict} |")
        lines.append("")
    for suite, rows in results.items():
        if not rows:
            continue
        passed = sum(r["outcome"] == "passed" for r in rows)
        lines += [f"## {suite} ({passed}/{len(rows)} passed)", "", "| Check | AC | Result | Detail |",
                  "|---|---|---|---|"]
        for r in rows:
            detail = r["message"].replace("|", "\\|")
            lines.append(f"| `{r['name']}` | {r['ac']} | {r['outcome']} | {detail} |")
        lines.append("")
    if spend:
        lines += ["## Spend", "", spend, ""]
    (OUT / "report.md").write_text("\n".join(lines))
    print(f"\nReport: evals/out/report.md")


def run_fast() -> tuple[int, list[dict]]:
    code, xml = pytest_run("fast", {"LLM_PROVIDER": "mock", "TRACING": "memory"})
    return code, read_junit(xml)


def run_llm() -> tuple[int, list[dict], str]:
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("\nLive checks skipped: ANTHROPIC_API_KEY is not set (add it to .env, or as a repo secret in CI).")
        return 0, [], "Live checks skipped (no ANTHROPIC_API_KEY)."
    code, xml = pytest_run("llm")
    spend_file = OUT / "spend.txt"
    spend = spend_file.read_text().strip() if spend_file.exists() else ""
    if spend:
        print("\n" + spend)
    return code, read_junit(xml), spend


def run_frameworks() -> int:
    """T4: Ragas and DeepEval through pytest (mock, in-process), then Promptfoo against the running app."""
    env = {**os.environ, "LLM_PROVIDER": "mock", "TRACING": "memory"}
    code = subprocess.call([sys.executable, "-m", "pytest", "evals/frameworks", "-q", "-s", "-p", "no:cacheprovider",
                            "--tb=short"], cwd=ROOT, env=env)
    print("\nPromptfoo (against the running app at APP_URL; start it with docker compose up -d):")
    out = OUT / "promptfoo-one-row.json"
    pf = subprocess.call(["promptfoo", "eval", "-c", "evals/frameworks/promptfooconfig.yaml", "-o", str(out),
                          "--no-cache", "--no-progress-bar"], cwd=ROOT, env=os.environ)
    return code or pf


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "all"
    if command == "doctor":
        from evals.doctor import main as doctor

        return doctor()
    if command in {"sync-datasets", "sync"}:
        from evals.datasets import sync

        return sync()
    if command == "calibrate":
        from evals.calibrate import main as calibrate

        return calibrate(argv[1:])
    if command == "cost":
        from evals.cost_report import main as cost

        return cost(argv[1:])
    if command == "decisions":
        from evals.responsible_ai.decision_log import main as decisions

        return decisions(argv[1:])
    if command == "fairness":
        from evals.responsible_ai.fairness_metrics import main as fairness

        return fairness(argv[1:])
    if command == "golden-run":
        from evals.golden_run import main as golden_run

        return golden_run(argv[1:])
    if command == "compare":
        from evals.compare_runs import main as compare

        return compare(argv[1:])
    if command == "gate":
        from evals.gate.gate import main as gate

        return gate(argv[1:])
    if command == "review-queue":
        from evals.review_queue import main as review_queue

        return review_queue(argv[1:])
    if command == "frameworks":
        return run_frameworks()
    if command == "fast":
        code, rows = run_fast()
        write_report({"fast": rows})
        return code
    if command == "llm":
        code, rows, spend = run_llm()
        write_report({"llm": rows}, spend)
        return code
    if command == "all":
        fast_code, fast_rows = run_fast()
        llm_code, llm_rows, spend = run_llm()
        write_report({"fast": fast_rows, "llm": llm_rows}, spend)
        return fast_code or llm_code
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
