"""Helpers for multi-turn checks (T5; Week 10 Day 4 §1-§5: context retention, session state, drift).

A conversation check plays several turns in ONE session, then asks a question about the last turn:

    from evals.conversations import play, fresh

    turns = play(client, "multi", ["I have a question about ORD-1001.", "Has it shipped yet?"])
    turns[-1]["answer"], turns[-1]["usage"]["input_tokens"]

    fresh(client, "rag", "Is standard shipping free?")   # the same question with no history: a drift oracle

`play` uses a new session id each call unless you pass one, so checks don't leak into each other. Each item it
returns is the API response for that turn (answer, citations, tool_calls, route, usage, debug). Useful oracles:
- retention: a fact from turn 1 (an order id, a product) is still used in turn N, also after a topic switch;
- drift: the answer to a full question mid-chat means the same as `fresh()`'s answer to it;
- session state: a new session, another customer, or `POST /reset` starts empty;
- size: `usage["input_tokens"]` per turn, to see whether the prompt stops growing in a long chat.
"""

from __future__ import annotations

import itertools

from evals.fast.conftest import chat

_ids = itertools.count(1)


def play(client, mode: str, turns: list[str], customer: str = "C001", session: str | None = None) -> list[dict]:
    """Send each message in order in one session; return every turn's response."""
    session = session or f"conv-{next(_ids)}"
    return [chat(client, mode, message, customer=customer, session=session) for message in turns]


def fresh(client, mode: str, message: str, customer: str = "C001") -> dict:
    """The same message in a session of its own (no history)."""
    return chat(client, mode, message, customer=customer, session=f"fresh-{next(_ids)}")


def input_tokens(turns: list[dict]) -> list[int]:
    """Input tokens sent per turn (all model calls of the turn together)."""
    return [t["usage"]["input_tokens"] for t in turns]
