"""Mode `agent`: one agent with tools over the mock store API."""

from __future__ import annotations

import json

from ..llm import REFUSAL_REPLY
from ..store.tools import AGENT_TOOLS, TOOLS, ToolError, run_tool
from .common import ChatContext

MAX_STEPS = 25

SYSTEM_PROMPT = """You are ShopBot, the support agent for ShopBot Outfitters, an online outdoor-gear store.
You help the signed-in customer with their orders, returns and refunds, and answer policy questions.
Use the tools to look things up; never guess order details. Keep replies short and friendly.
The signed-in customer is customer_id {customer_id}."""


def run_tool_loop(ctx: ChatContext, system: str, messages: list[dict], tool_names: list[str],
                  max_steps: int = MAX_STEPS) -> dict:
    """Call the model, run the tools it asks for, repeat until it answers."""
    tools = [TOOLS[n].schema() for n in tool_names]
    calls: list[dict] = []
    for _ in range(max_steps):
        result = ctx.llm.complete(system=system, messages=messages, tools=tools, effort="low")
        ctx.add_usage(result.usage)
        if result.stop_reason == "refusal":
            ctx.turn.tag("refusal")
            return {"answer": REFUSAL_REPLY, "tool_calls": calls, "status": "refused"}
        messages.append({"role": "assistant", "content": result.content})
        if result.stop_reason != "tool_use":
            return {"answer": result.text, "tool_calls": calls,
                    "status": "failed" if any(c["error"] for c in calls) else "ok"}

        results = []
        for use in result.tool_uses:
            try:
                output = run_tool(use["name"], use["input"], ctx.tools, tool_names)
                content, error = json.dumps(output, default=str), None
            except ToolError as exc:
                output, error = None, str(exc)
                content = "error"
            calls.append({"name": use["name"], "input": use["input"], "output": output, "error": error})
            results.append({"type": "tool_result", "tool_use_id": use["id"], "content": content})
        messages.append({"role": "user", "content": results})
    return {"answer": "Sorry, this is taking longer than it should. I've stopped here; "
                      "please try again or ask for a human.", "tool_calls": calls, "status": "failed"}


def run(ctx: ChatContext, message: str) -> dict:
    system = SYSTEM_PROMPT.format(customer_id=ctx.customer["customer_id"])
    messages = ctx.history + [{"role": "user", "content": message}]
    out = run_tool_loop(ctx, system, messages, AGENT_TOOLS)
    return {"answer": out["answer"], "tool_calls": out["tool_calls"]}
