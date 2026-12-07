"""Your binary-check judge (T3; Week 10 Day 2 §5: LLM-as-judge, binary checks; §7: calibrate the judge).

A judge that answers one vague question ("is this reply good? 1-10") is hard to trust and hard to debug.
A binary-check judge splits the question into small yes/no checks, each one easy to verify by hand, and
passes a reply only if every check passes. When it disagrees with a human you can see which check was wrong.

This judge grades one criterion, `faithful`: is every claim in the reply supported by the passage? Each
row it sees is a line of `evals/golden/judge_labels.jsonl`: `question`, `reply`, `passage`, plus a `human`
label it must not look at. Measure it against those labels:

    docker compose run --rm evals calibrate --judge                 # this file's judge()
    docker compose run --rm evals calibrate --judge --recorded      # ... next to Claude's recorded verdicts
    docker compose run --rm evals calibrate --judge my_module:fn    # any other judge function

`supported` works already. `numbers_match` and `conditions_kept` are yours to write: run calibrate first and
look at which human "fail" rows the judge passes (FALSE PASS). Those rows tell you what the checks must catch.
Add more checks if you need them. Don't tune against the human labels until every row passes: a judge that
memorises its labels is no judge. Add rows of your own to judge_labels.jsonl and check it still holds.
"""

from __future__ import annotations

from evals.semantic import support

THRESHOLD = 0.80  # replace with the threshold `calibrate` (no flags) led you to, and say why in your report


def supported(row: dict) -> bool:
    """Every sentence of the reply has a sentence in the passage that means nearly the same thing."""
    return all(score >= THRESHOLD for _, score, _ in support(row["reply"], [row["passage"]]))


def numbers_match(row: dict) -> bool:
    """TODO (T3): every number, amount, duration or date in the reply also appears in the passage."""
    return True


def conditions_kept(row: dict) -> bool:
    """TODO (T3): the reply keeps the passage's conditions and limits: it doesn't drop an "only if" or an
    "over $75", turn "may" into "will", or flip "never" into "always"."""
    return True


CHECKS = {"supported": supported, "numbers_match": numbers_match, "conditions_kept": conditions_kept}


def judge(row: dict) -> dict[str, bool]:
    """One verdict per check. The reply passes only if every check passes."""
    return {name: bool(check(row)) for name, check in CHECKS.items()}
