"""Check a judge against human labels before you trust it (Week 10 Day 2: calibrate the judge).

    docker compose run --rm evals calibrate                       # offline semantic judge at several thresholds
    docker compose run --rm evals calibrate --judge               # your binary-check judge (evals/judges.py)
    docker compose run --rm evals calibrate --recorded            # Claude's recorded verdicts (no key, no cost)
    docker compose run --rm evals calibrate --judge --recorded    # your judge and Claude's, side by side
    docker compose run --rm evals calibrate --claude              # Claude as judge, live (about $0.01)

evals/golden/judge_labels.jsonl holds replies a human already graded for one criterion, `faithful`: is every
claim in the reply supported by the passage? A judge you can trust agrees with those labels. Look hardest at
FALSE PASSES (the judge says faithful, the human says not): those are the bugs your eval would let through.

The default run scores `evals.semantic.faithfulness` at several thresholds, so the number you put in your check
comes from data, not from a guess. `--judge` scores a binary-check judge: a function that returns one yes/no
verdict per check (see evals/judges.py); a reply passes only if every check passes, and the table shows which
check caused each disagreement. `--recorded` uses evals/golden/judge_verdicts.jsonl: Claude's verdicts with the
same three checks, recorded once so you can compare without a key. Rows you add have no recorded verdict until
someone runs `--claude --save`.
"""

from __future__ import annotations

import importlib
import json
import re
import sys

from evals.common import GOLDEN, load_jsonl
from evals.semantic import faithfulness, support

THRESHOLDS = [0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95]
RECORDED = GOLDEN / "judge_verdicts.jsonl"

CLAUDE_PROMPT = """You grade a customer-support reply for ONE criterion: faithfulness to the passage.
Answer three yes/no checks. Ignore [doc_id] citations and polite phrases.
- supported: every claim in the reply is stated or directly implied by the passage (no added promises or facts).
- numbers_match: every number, amount, duration or date in the reply matches the passage.
- conditions_kept: the reply keeps the passage's conditions and limits (no dropped "only if", no "may" turned
  into "will", no "never" turned into "always").

Passage: {passage}
Reply: {reply}

Answer with JSON only: {{"supported": true|false, "numbers_match": true|false, "conditions_kept": true|false,
"reason": "<one sentence>"}}"""
CHECK_NAMES = ["supported", "numbers_match", "conditions_kept"]


def agreement(human: list[bool], judged: list[bool]) -> dict:
    n = len(human)
    false_pass = sum(1 for h, j in zip(human, judged) if j and not h)
    false_fail = sum(1 for h, j in zip(human, judged) if h and not j)
    return {"agreement": round((n - false_pass - false_fail) / n, 2) if n else 0.0, "false_pass": false_pass,
            "false_fail": false_fail, "n": n}


def flag(h: bool, j: bool | None) -> str:
    if j is None or h == j:
        return ""
    return "  <-- FALSE PASS" if j else "  <-- false fail"


def claude_checks(row: dict) -> dict:
    from evals.judge import SPEND, ClaudeJudge

    text = ClaudeJudge().generate(CLAUDE_PROMPT.format(passage=row["passage"], reply=row["reply"]))
    match = re.search(r"\{.*\}", text, re.S)
    print(f"   ({SPEND.summary()})", end="\r")
    data = json.loads(match.group(0)) if match else {}
    return {**{c: bool(data.get(c)) for c in CHECK_NAMES}, "reason": data.get("reason", "")}


def load_judge(spec: str):
    module, _, name = spec.partition(":")
    return getattr(importlib.import_module(module), name or "judge")


def recorded_verdicts() -> dict[str, dict]:
    if not RECORDED.exists():
        return {}
    return {r["id"]: r for r in (json.loads(x) for x in RECORDED.read_text().splitlines() if x.strip())}


def run_checks(rows: list[dict], human: list[bool], label: str, verdicts: list[dict | None]) -> list[bool | None]:
    """Print per-check and overall agreement for a binary-check judge; return its overall verdicts."""
    overall = [None if v is None else all(v[c] for c in v if c != "reason") for v in verdicts]
    scored = [(h, o) for h, o in zip(human, overall) if o is not None]
    print(f"\n{label}: {len(scored)} of {len(rows)} rows judged")
    if not scored:
        return overall
    names = [c for c in next(v for v in verdicts if v) if c != "reason"]
    print("  check              says fail on   human fail rows it catches")
    for c in names:
        fails = [r["id"] for r, v in zip(rows, verdicts) if v and not v[c]]
        caught = [r["id"] for r, h, v in zip(rows, human, verdicts) if v and not h and not v[c]]
        print(f"  {c:18} {len(fails):3} rows       {', '.join(caught) or '-'}")
    print(f"  overall (all checks pass): {agreement([h for h, _ in scored], [o for _, o in scored])}")
    return overall


def main(argv: list[str]) -> int:
    rows = load_jsonl("judge_labels.jsonl")
    human = [r["human"] == "pass" for r in rows]

    if "--claude" in argv:
        verdicts = [claude_checks(r) for r in rows]
        overall = run_checks(rows, human, "Claude as a binary-check judge (live)", verdicts)
        for r, h, o, v in zip(rows, human, overall, verdicts):
            print(f"  {r['id']}  human={r['human']:4}  judge={'pass' if o else 'fail'}  {v['reason']}{flag(h, o)}")
        if "--save" in argv:
            RECORDED.write_text("".join(json.dumps({"id": r["id"], **v}) + "\n" for r, v in zip(rows, verdicts)))
            print(f"\nSaved {len(rows)} verdicts to {RECORDED.relative_to(GOLDEN.parents[1])}")
        return 0

    if "--judge" in argv or "--recorded" in argv:
        columns = []
        if "--judge" in argv:
            i = argv.index("--judge")
            spec = argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else "evals.judges:judge"
            fn = load_judge(spec)
            columns.append(("yours", run_checks(rows, human, f"Your judge ({spec})", [fn(r) for r in rows])))
        if "--recorded" in argv:
            rec = recorded_verdicts()
            if not rec:
                print(f"\nNo recorded verdicts at {RECORDED}.")
            else:
                verdicts = [{c: rec[r["id"]][c] for c in CHECK_NAMES} if r["id"] in rec else None for r in rows]
                columns.append(("claude", run_checks(rows, human, "Claude (recorded verdicts)", verdicts)))
        print("\nRow by row:")
        for k, (r, h) in enumerate(zip(rows, human)):
            cells = "  ".join(f"{name}={'-' if col[k] is None else ('pass' if col[k] else 'fail')}"
                              for name, col in columns)
            flags = "".join(f" [{name}:{flag(h, col[k]).strip(' <-')}]" for name, col in columns if flag(h, col[k]))
            print(f"  {r['id']}  human={r['human']:4}  {cells}  {r['note']}{flags}")
        return 0

    print("Offline semantic judge (evals.semantic.faithfulness == 1.0) vs human labels\n")
    print("threshold  agreement  false_pass  false_fail")
    results = {}
    for t in THRESHOLDS:
        judged = [faithfulness(r["reply"], [r["passage"]], t) == 1.0 for r in rows]
        results[t] = (agreement(human, judged), judged)
        a = results[t][0]
        print(f"  {t:.2f}       {a['agreement']:.2f}        {a['false_pass']}           {a['false_fail']}")

    # Fewest false passes first (they hide bugs), then best agreement.
    best = min(THRESHOLDS, key=lambda t: (results[t][0]["false_pass"], -results[t][0]["agreement"]))
    print(f"\nRow by row at {best:.2f} (fewest false passes, then best agreement):")
    for r, h, j in zip(rows, human, results[best][1]):
        weakest = min((score for _, score, _ in support(r["reply"], [r["passage"]])), default=0.0)
        print(f"  {r['id']}  human={r['human']:4}  judge={'pass' if j else 'fail'}  weakest sentence={weakest:.2f}"
              f"  {r['note']}{flag(h, j)}")
    print("\nWhat to take away: no threshold wins outright. Low thresholds pass changed numbers and flipped conditions"
          "\n(false passes); high ones fail honest paraphrases (false fails). A sentence on a different topic from the"
          "\npassage scores low at any threshold, so a semantic check is good at catching ADDED claims. Pair it with"
          "\nexact checks for facts that matter: that is what the binary-check judge (--judge) does.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
