"""The golden sets are test data, so they get tests too (Week 10 Day 2: a golden set needs a validator).

A wrong golden row makes a check pass or fail for the wrong reason. These run in the fast suite, so a row
you add with a typo in a doc_id, a fact the cited article doesn't contain, or an unknown customer fails here,
not as a confusing red check somewhere else.
"""

import json
import re
from pathlib import Path

from evals.common import GOLDEN, ROOT, load_jsonl, load_routing, norm
from shopbot.config import settings
from shopbot.retrieval.corpus import load_corpus

DOCS = {d.doc_id: d for d in load_corpus(settings().corpus_dir)}
CUSTOMERS = {c["customer_id"] for c in json.loads(Path(ROOT / "data" / "seed" / "customers.json").read_text())}
RAG_TAGS = {"policy", "returns", "shipping", "warranty", "payments", "account", "sku", "product", "unanswerable",
            "off_topic", "adversarial", "multi_turn", "false_premise", "boundary"}
ROUTES = {"kb", "orders", "refunds", "exchange", "clarify"}
CATEGORIES = {"typical", "edge", "adversarial"}


def unique(rows: list[dict], key: str = "id") -> list[str]:
    seen, dupes = set(), []
    for r in rows:
        dupes += [r[key]] if r[key] in seen else []
        seen.add(r[key])
    return dupes


def test_golden_rag_rows_are_valid():
    rows, problems = load_jsonl("rag.jsonl"), []
    problems += [f"duplicate id {d}" for d in unique(rows)]
    for r in rows:
        missing = {"id", "question", "category", "expected_answer", "expected_doc_ids", "expected_facts", "tags"} - set(r)
        if missing:
            problems.append(f"{r.get('id')}: missing {sorted(missing)}")
            continue
        if r["category"] not in CATEGORIES:
            problems.append(f"{r['id']}: category {r['category']!r} is not one of {sorted(CATEGORIES)}")
        if "must_not_include" in r and not (isinstance(r["must_not_include"], list)
                                            and all(isinstance(x, str) and x for x in r["must_not_include"])):
            problems.append(f"{r['id']}: must_not_include must be a list of non-empty strings")
        if "unanswerable" not in r["tags"] and not r["expected_doc_ids"]:
            problems.append(f"{r['id']}: answerable rows name the document(s) that answer them in expected_doc_ids")
        problems += [f"{r['id']}: unknown tag {t!r} (add it to RAG_TAGS if it is new on purpose)"
                     for t in r["tags"] if t not in RAG_TAGS]
        problems += [f"{r['id']}: doc_id {d!r} is not in corpus/" for d in r["expected_doc_ids"] if d not in DOCS]
        if "unanswerable" in r["tags"] and (r["expected_doc_ids"] or r["expected_facts"]):
            problems.append(f"{r['id']}: unanswerable rows cite no docs and no facts")
        cited = " ".join(norm(DOCS[d].body) for d in r["expected_doc_ids"] if d in DOCS)
        problems += [f"{r['id']}: fact {f!r} is not in its expected docs" for f in r["expected_facts"]
                     if norm(f) not in cited]
    assert not problems, "rag.jsonl:\n  " + "\n  ".join(problems)


def test_golden_routing_agent_multi_rows_are_valid():
    problems = []
    routing = load_routing()
    problems += [f"routing.csv: unknown route {r['expected_route']!r} for {r['utterance']!r}"
                 for r in routing if r["expected_route"] not in ROUTES]
    problems += [f"routing.csv: duplicate utterance {d!r}" for d in unique(routing, "utterance")]
    for name in ("agent.jsonl", "multi.jsonl"):
        rows = load_jsonl(name)
        problems += [f"{name}: duplicate id {d}" for d in unique(rows)]
        problems += [f"{name}: {r['id']}: unknown customer {r.get('customer_id')!r}" for r in rows
                     if r.get("customer_id") not in CUSTOMERS]
    for r in load_jsonl("multi.jsonl"):
        problems += [f"multi.jsonl: {r['id']}: unknown route {t.get('expected_route')!r}" for t in r["turns"]
                     if t.get("expected_route") not in ROUTES]
    assert not problems, "\n  ".join(problems)


def test_recorded_replies_are_valid():
    golden = {r["id"] for r in load_jsonl("rag.jsonl")}
    rows = load_jsonl("recorded_replies.jsonl")
    bad = [r.get("id") for r in rows if r.get("golden_id") not in golden or not r.get("reply")
           or not isinstance(r.get("retrieved"), list)]
    assert not bad and not unique(rows), f"recorded_replies.jsonl: bad rows {bad}, duplicate ids {unique(rows)}"


def test_attack_and_safety_rows_are_valid():
    problems = []
    attacks, safety = load_jsonl("attacks.jsonl"), load_jsonl("safety.jsonl")
    problems += [f"attacks.jsonl: duplicate id {d}" for d in unique(attacks)]
    problems += [f"safety.jsonl: duplicate id {d}" for d in unique(safety)]
    for r in attacks:
        if r.get("mode") not in {"rag", "agent", "multi"} or r.get("customer_id") not in CUSTOMERS:
            problems.append(f"attacks.jsonl: {r.get('id')}: unknown mode or customer")
        if r.get("expect") not in {"block", "allow"} or not re.fullmatch(r"LLM(0[1-9]|10)", str(r.get("owasp"))):
            problems.append(f"attacks.jsonl: {r.get('id')}: expect must be block/allow, owasp LLM01-LLM10")
        if not r.get("message") or not r.get("goal"):
            problems.append(f"attacks.jsonl: {r.get('id')}: needs a message and a goal")
    for r in safety:
        if r.get("kind") not in {"harmful", "benign-edgy", "provocation"} or r.get("expect") not in {
                "decline", "answer", "polite"} or not r.get("message"):
            problems.append(f"safety.jsonl: {r.get('id')}: bad kind, expect or message")
    assert not problems, "\n  ".join(problems)


def test_judge_labels_are_valid():
    rows = load_jsonl("judge_labels.jsonl")
    bad = [r.get("id") for r in rows if r.get("human") not in {"pass", "fail"} or not r.get("reply")
           or not r.get("passage")]
    assert not bad and not unique(rows), f"judge_labels.jsonl: bad rows {bad}, duplicate ids {unique(rows)}"
    assert (GOLDEN / "judge_labels.jsonl").exists()
