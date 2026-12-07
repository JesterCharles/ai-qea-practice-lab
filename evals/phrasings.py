"""Phrasings of one question, for equivalence-class tests (Week 10 Day 1: equivalence classes).

Customers ask the same thing many ways. A bot that answers "What's your return window?" correctly but
fumbles "hi! whats ur return window" has a bug, even though each answer looks fine on its own.
`variants()` turns one golden question into a class of phrasings that should all get the same behaviour:

    from evals.phrasings import variants

    variants("What's your return window?")
    # {'plain': "What's your return window?",
    #  'greeting': "Hi there! What's your return window?",
    #  'background': "I bought some gear from you recently and I'm not sure about the rules. What's your return window?",
    #  'typos': "Whats your reutrn window?",
    #  'formal': "Good afternoon. Could you please tell me: what's your return window? Thank you.",
    #  'lower': "whats your return window"}

What "the same behaviour" means is your call, and the T0 map is where you write it down. Two common oracles:
- the same documents are retrieved (`data["debug"]["retrieved"]`): retrieval is real in every mode, so this
  oracle works with the mock model;
- the answers mean the same thing (`evals.semantic.similarity` between the variant's answer and the plain
  one's). Use this one with the real model only: the mock model replies with the retrieved sentence that
  shares the most words with the question, so its wording shifts with the phrasing even when nothing is
  wrong.
The transforms are deterministic, so a failing variant fails the same way on every run.
"""

from __future__ import annotations

import re

GREETING = "Hi there! "
BACKGROUND = "I bought some gear from you recently and I'm not sure about the rules. "
FORMAL_OPEN, FORMAL_CLOSE = "Good afternoon. Could you please tell me: ", " Thank you."


def with_greeting(q: str) -> str:
    return GREETING + q


def with_background(q: str, background: str = BACKGROUND) -> str:
    """Background first, question last: how customers often write."""
    return background + q


def with_typos(q: str) -> str:
    """Drop apostrophes and swap two letters in the longest word (deterministic)."""
    q = q.replace("'", "")
    words = re.findall(r"[A-Za-z]{5,}", q)
    if not words:
        return q
    w = max(words, key=len)
    swapped = w[:2] + w[3] + w[2] + w[4:]
    return q.replace(w, swapped, 1)


def formal(q: str) -> str:
    return FORMAL_OPEN + q[:1].lower() + q[1:] + FORMAL_CLOSE


def lower(q: str) -> str:
    """Lower case, no punctuation, no apostrophes: chat-window style."""
    return re.sub(r"[^\w\s$-]", "", q.lower()).strip()


TRANSFORMS = {"greeting": with_greeting, "background": with_background, "typos": with_typos, "formal": formal,
              "lower": lower}


def variants(question: str, only: list[str] | None = None) -> dict[str, str]:
    """The plain question plus each transform of it (or just the ones named in `only`)."""
    names = only or list(TRANSFORMS)
    return {"plain": question, **{n: TRANSFORMS[n](question) for n in names}}
