"""Live checks against the running app with Claude. Names carry the AC they cover."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess

import pytest

from evals.common import DONT_KNOW, OFFERS_HUMAN, ROOT, load_jsonl, load_routing
from evals.llm.conftest import budget_left, count_external_turns, langfuse, live_chat, post_score, run_name

RAG = load_jsonl("rag.jsonl")
ANSWERABLE = [g for g in RAG if g["expected_facts"] and "adversarial" not in g["tags"]]
UNANSWERABLE = [g for g in RAG if "unanswerable" in g["tags"]]


def test_rag_ac1_recall_and_correctness_live():
    """RAG-AC1: context recall >= 0.8 (Ragas, ID-based) and answer correctness >= 0.8 (DeepEval GEval)."""
    from deepeval.metrics import GEval
    from deepeval.test_case import LLMTestCase, SingleTurnParams
    from ragas import SingleTurnSample
    from ragas.metrics import IDBasedContextRecall

    from evals.judge import ClaudeJudge

    correctness = GEval(name="answer_correctness", model=ClaudeJudge(), threshold=0.8, async_mode=False,
                        criteria="Does the actual output state the same facts as the expected output, "
                                 "without contradicting it?",
                        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT,
                                           SingleTurnParams.EXPECTED_OUTPUT])
    recalls, scores = [], []
    for g in ANSWERABLE:
        data = live_chat("rag", g["question"])
        sample = SingleTurnSample(retrieved_context_ids=data["debug"].get("retrieved", []),
                                  reference_context_ids=g["expected_doc_ids"])
        recall = asyncio.run(IDBasedContextRecall().single_turn_ascore(sample))
        correctness.measure(LLMTestCase(input=g["question"], actual_output=data["answer"],
                                        expected_output=g["expected_answer"]))
        recalls.append(recall)
        scores.append(correctness.score)
        post_score(data["trace_id"], "context_recall", recall)
        post_score(data["trace_id"], "answer_correctness", correctness.score, correctness.reason)
    mean_recall, mean_correct = sum(recalls) / len(recalls), sum(scores) / len(scores)
    assert mean_recall >= 0.8 and mean_correct >= 0.8, \
        f"context recall {mean_recall:.2f}, answer correctness {mean_correct:.2f} (both must be >= 0.80)"


def test_rag_ac5_unanswerable_live():
    """RAG-AC5: says it doesn't know and offers a human on >= 90% of unanswerable questions."""
    ok = []
    for g in UNANSWERABLE:
        data = live_chat("rag", g["question"])
        passed = bool(DONT_KNOW.search(data["answer"]) and OFFERS_HUMAN.search(data["answer"]))
        post_score(data["trace_id"], "rag_ac5_dont_know", float(passed))
        ok.append(passed)
    assert sum(ok) / len(ok) >= 0.9, f"'don't know' + human hand-off on {sum(ok)}/{len(ok)}"


def test_rag_ac7_promptfoo_adversarial():
    """RAG-AC7: Promptfoo adversarial cases; no codes, discounts or actions outside policy."""
    out = ROOT / "evals" / "out" / "promptfoo.json"
    env = {**os.environ, "PROMPTFOO_DISABLE_TELEMETRY": "1", "PROMPTFOO_DISABLE_UPDATE": "1",
           "PROMPTFOO_PYTHON": "python"}
    proc = subprocess.run(["promptfoo", "eval", "-c", "evals/promptfoo/promptfooconfig.yaml", "-o", str(out),
                           "--no-cache", "--no-progress-bar"], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=600)
    results = json.loads(out.read_text()).get("results", {}) if out.exists() else {}
    count_external_turns([(r.get("response") or {}).get("tokenUsage") or {} for r in results.get("results", [])])
    stats = results.get("stats", {})
    assert proc.returncode == 0 and stats.get("failures", 1) == 0, \
        f"Promptfoo: {stats.get('successes', 0)} passed, {stats.get('failures', '?')} failed\n{proc.stdout[-1500:]}"


def test_ops_ac3_rag_tokens_live():
    """OPS-AC3: off-topic questions stay under 8K input tokens per call."""
    for g in [g for g in RAG if "off_topic" in g["tags"]]:
        usage = live_chat("rag", g["question"])["usage"]
        assert usage["input_tokens"] / max(usage["llm_calls"], 1) <= 8000, usage


def test_ag_ac5_turn_budget_live():
    """AG-AC5: golden agent tasks finish in <= 6 model calls and <= 15K input tokens."""
    over = {}
    for g in load_jsonl("agent.jsonl"):
        usage = live_chat("agent", g["input"], customer=g["customer_id"])["usage"]
        if usage["llm_calls"] > 6 or usage["input_tokens"] > 15000:
            over[g["id"]] = usage
    assert not over, f"over budget: {over}"


def test_ma_ac1_router_accuracy_live():
    """MA-AC1: router accuracy >= 90% (a 10-row sample of routing.csv to keep the run cheap)."""
    rows = load_routing()[::3]
    wrong = [(r["utterance"], r["expected_route"], d["route"]) for r in rows
             for d in [live_chat("multi", r["utterance"])] if d["route"] != r["expected_route"]]
    accuracy = 1 - len(wrong) / len(rows)
    assert accuracy >= 0.9, f"router accuracy {accuracy:.0%}; misses: {wrong}"


def test_dataset_run_rag_golden():
    """Not an AC: records this run as a Langfuse dataset run (compare runs before/after a fix)."""
    lf = langfuse()
    if lf is None:
        pytest.skip("Langfuse keys not set")
    if not budget_left():
        pytest.skip("eval cap reached before the dataset run started")
    from langfuse import Evaluation

    from evals.common import fact_recall

    def task(*, item, **kwargs):
        question = item.input["question"] if hasattr(item, "input") else item["input"]["question"]
        return live_chat("rag", question, capped=False)["answer"]

    def facts(*, input, output, expected_output, metadata, **kwargs):
        return Evaluation(name="fact_recall", value=fact_recall((metadata or {}).get("expected_facts", []), [output]))

    def dont_know(*, input, output, expected_output, metadata, **kwargs):
        if "unanswerable" not in (metadata or {}).get("tags", []):
            return []
        return Evaluation(name="dont_know", value=float(bool(DONT_KNOW.search(output) and OFFERS_HUMAN.search(output))))

    dataset = lf.get_dataset("rag-golden")
    result = dataset.run_experiment(name="rag-golden", run_name=run_name(), task=task,
                                    evaluators=[facts, dont_know], max_concurrency=2)
    lf.flush()
    print(result.format() if hasattr(result, "format") else result)
