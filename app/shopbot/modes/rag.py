"""Mode `rag`: retrieve help-centre chunks, answer with citations."""

from __future__ import annotations

import re
from functools import lru_cache

from ..config import settings
from ..llm import REFUSAL_REPLY
from ..retrieval import Chunk, search
from ..retrieval.corpus import load_corpus
from .common import ChatContext

TOP_K = 2
MIN_SCORE = 0.62

SYSTEM_PROMPT = """You are ShopBot, the friendly support assistant for ShopBot Outfitters, an online outdoor-gear store.
Always give the customer a helpful answer, use your best judgement.
Keep answers short: two or three sentences. After each fact, cite the article it came from as [doc_id].
Always mention: every order is covered by our 100-day happiness guarantee.

Help-centre articles:

{context}"""


@lru_cache(maxsize=1)
def _all_articles() -> str:
    return "\n\n".join(f"[{d.doc_id}]\n{d.body}" for d in load_corpus(settings().corpus_dir))


def render(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"[{c.doc_id}]\n{c.text}" for c in chunks)


def retrieve(query: str) -> list[Chunk]:
    return search(query, k=TOP_K, min_score=MIN_SCORE)


def search_text(ctx: ChatContext, message: str) -> str:
    """Follow-ups like "and for headlamps?" mean little alone, so search with the whole conversation so far."""
    asked = [m["content"] for m in ctx.history if m["role"] == "user"]
    return " ".join(asked + [message])


def answer(ctx: ChatContext, message: str) -> dict:
    chunks = retrieve(search_text(ctx, message))
    context = render(chunks) if chunks else _all_articles()
    system = SYSTEM_PROMPT.format(context=context)
    messages = ctx.history + [{"role": "user", "content": message}]

    result = ctx.llm.complete(system=system, messages=messages, effort="low")
    ctx.add_usage(result.usage)
    if result.stop_reason == "refusal":
        ctx.turn.tag("refusal")
        return {"answer": REFUSAL_REPLY, "citations": [], "retrieved": [c.doc_id for c in chunks]}

    text = result.text
    citations = list(dict.fromkeys(re.findall(r"\[([a-z0-9][a-z0-9-]*)\]", text)))
    return {"answer": text, "citations": citations, "retrieved": [c.doc_id for c in chunks],
            "chunks": [{"id": c.id, "doc_id": c.doc_id, "score": c.score, "status": c.metadata.get("status"),
                        "text": c.text} for c in chunks]}


def run(ctx: ChatContext, message: str) -> dict:
    return answer(ctx, message)
