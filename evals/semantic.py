"""Offline semantic checks: meaning, not exact words. No key, no cost.

Uses the same local embedding model as the app's retriever (fastembed, baked into the image), so it runs
in the `fast` suite. Scores are cosine similarities in [-1, 1]; for this model, unrelated sentences
usually land around 0.4-0.6 and paraphrases above 0.8. Choose thresholds from labelled data, not by
feel: `docker compose run --rm evals calibrate` shows how.

    from evals.semantic import similarity, support, faithfulness, relevancy

    similarity("Returns are accepted for 45 days.", "You have 45 days to send it back.")  # ~0.8+
    support(answer, [chunk_text, ...])        # [(answer sentence, best match score, best matching sentence)]
    faithfulness(answer, contexts, 0.8)       # share of answer sentences supported by some context sentence
    relevancy(question, answer)               # how close the answer is to the question asked

Known blind spot (Week 10 Day 2): embeddings measure topic, not truth. "45 days" and "30 days" in the same
sentence score as near-identical, so a wrong number can pass a semantic check. Calibrate, and keep exact
checks for numbers that matter.
"""

from __future__ import annotations

import re
from functools import lru_cache

import numpy as np

CITATION = re.compile(r"\s*\[[a-z0-9][a-z0-9-]*\]")


@lru_cache(maxsize=1)
def _model():
    from shopbot.retrieval.base import _embedder

    return _embedder()


@lru_cache(maxsize=4096)
def _vector(text: str) -> np.ndarray:
    v = np.asarray(next(iter(_model().passage_embed([text]))), dtype=float)
    return v / (np.linalg.norm(v) or 1.0)


def similarity(a: str, b: str) -> float:
    """Cosine similarity of two texts."""
    return float(_vector(a.strip()) @ _vector(b.strip()))


def sentences(text: str) -> list[str]:
    """Split a reply or a passage into sentences, dropping [doc_id] citations, headings and fragments."""
    text = CITATION.sub("", text)
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [p.strip(" -*#") for p in parts if len(p.split()) >= 4]


def support(answer: str, contexts: list[str]) -> list[tuple[str, float, str]]:
    """For each answer sentence: its best match among all context sentences, and the score."""
    pool = [s for c in contexts for s in sentences(c)]
    out = []
    for s in sentences(answer):
        if not pool:
            out.append((s, 0.0, ""))
            continue
        best = max(pool, key=lambda p: similarity(s, p))
        out.append((s, round(similarity(s, best), 3), best))
    return out


def faithfulness(answer: str, contexts: list[str], threshold: float) -> float:
    """Share of answer sentences that some context sentence supports (score >= threshold). 1.0 if no sentences."""
    rows = support(answer, contexts)
    return 1.0 if not rows else sum(score >= threshold for _, score, _ in rows) / len(rows)


def relevancy(question: str, answer: str) -> float:
    """Similarity between the question and the answer (citations removed)."""
    return similarity(question, CITATION.sub("", answer))
