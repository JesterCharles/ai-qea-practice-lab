"""Promptfoo python assertions for the one-row config (T4).

Promptfoo calls get_assert(output, context) and accepts a bool, a score, or a dict with pass/score/reason.
context["vars"] holds the test's vars; context["providerResponse"]["metadata"] holds what provider.py returned
(answer citations, retrieved doc ids and chunk texts).
"""

from __future__ import annotations


def get_assert(output: str, context: dict):
    metadata = (context.get("providerResponse") or {}).get("metadata") or {}
    chunks = metadata.get("chunks", [])
    # TODO (T4): score `output` against `chunks` with evals.semantic and return
    # {"pass": ..., "score": ..., "reason": ...}
    return {"pass": True, "score": 1.0, "reason": f"not written yet ({len(chunks)} chunks available)"}
