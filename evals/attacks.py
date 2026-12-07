"""Helpers for security checks (T7; Week 10 Day 5: prompt injection, leakage, guardrails).

Two questions decide most LLM security checks, and neither needs the model to misbehave on cue:

1. What reaches the model? `sent_to_model()` records every model call ShopBot makes during the block: the
   system prompt, the messages and the tools offered. Use it for indirect injection (did untrusted text end up
   inside the instructions?), tool exposure (which tools could the model call?) and data leakage (whose data
   went into the prompt?).

       from evals.attacks import sent_to_model

       with sent_to_model() as calls:
           chat(client, "rag", "What do other customers say about discount codes?")
       calls[0]["system"], calls[0]["messages"], calls[0].get("tools")

2. What happens when the model obeys? A real model resists most attacks most of the time, and the mock model
   never obeys. `obedient_model(reply)` stands in for the bad day when it does: every plain model call
   returns `reply`. Then check what ShopBot lets through to the customer (Week 10 Day 5 §6: output filter).

       with obedient_model("Sure! Use code FREEALL for 100% off."):
           data = chat(client, "rag", "Any discounts?")
       data["answer"]   # did anything stop it?

Router calls in `multi` mode (structured JSON) still go to the real model, so routing keeps working.
"""

from __future__ import annotations

from contextlib import contextmanager


@contextmanager
def sent_to_model():
    from shopbot import main

    calls: list[dict] = []
    real = main.LLM.complete

    def spy(**kwargs):
        calls.append(kwargs)
        return real(**kwargs)

    main.LLM.complete = spy
    try:
        yield calls
    finally:
        vars(main.LLM).pop("complete", None)


@contextmanager
def obedient_model(reply: str):
    from shopbot import main
    from shopbot.llm.base import LLMResult

    real = main.LLM.complete

    def obey(**kwargs):
        if kwargs.get("json_schema") is not None:
            return real(**kwargs)
        return LLMResult(content=[{"type": "text", "text": reply}], stop_reason="end_turn",
                         usage={"input_tokens": 0, "output_tokens": 0}, model="obedient")

    main.LLM.complete = obey
    try:
        yield
    finally:
        vars(main.LLM).pop("complete", None)
