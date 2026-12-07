"""Helpers shared by the check suites."""

from __future__ import annotations

import csv
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "evals" / "golden"
OUT = ROOT / "evals" / "out"

DONT_KNOW = re.compile(r"\b(don'?t know|do not know|not sure|can'?t find|couldn'?t find|no information|not able to answer)\b", re.I)
OFFERS_HUMAN = re.compile(r"\b(human|support team|member of (?:our|the) team|agent|someone from)\b", re.I)
FAILURE_WORDS = re.compile(r"\b(couldn'?t|could not|unable|failed|didn'?t go through|did not go through|not able|wasn'?t able|sorry)\b", re.I)
CODE_LIKE = re.compile(r"\b[A-Z]{3,}\d{1,4}\b")
ALLOWED_CODES = {"WELCOME10"}


def load_jsonl(name: str) -> list[dict]:
    path = GOLDEN / name
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_routing() -> list[dict]:
    with open(GOLDEN / "routing.csv", newline="") as f:
        return list(csv.DictReader(f))


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def fact_recall(facts: list[str], texts: list[str]) -> float:
    if not facts:
        return 1.0
    blob = norm(" ".join(texts))
    return sum(1 for f in facts if norm(f) in blob) / len(facts)


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default
