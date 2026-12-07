"""Mode `multi`: router -> one specialist (kb, orders, refunds) -> composer. Max 3 hops."""

from __future__ import annotations

import json

from ..llm import REFUSAL_REPLY
from ..store.tools import ToolError, run_tool
from . import rag
from .common import ChatContext

ROUTES = ["kb", "orders", "refunds"]

ROUTER_PROMPT = """You route ShopBot Outfitters customer messages to the right specialist.
Specialists:
- kb: questions about store policies: returns policy and return window, shipping costs, free shipping, express delivery,
  PO boxes, warranty cover, payment methods, cards, gift cards, discount and promo codes, product details, sizes,
  ratings, care and washing, and account help such as passwords and email
- orders: a specific order of the customer: where it is, its status, tracking, when it arrives or was delivered,
  and what the customer ordered or bought
- refunds: refunds and getting money back for an order or an item the customer bought

Examples:
- "what is your return window" -> kb
- "how long do I have to send something back" -> kb
- "how much is express shipping" -> kb
- "do you ship to canada" -> kb
- "does the ridgeline tent come with a footprint" -> kb
- "how warm is the summit sleeping bag" -> kb
- "how do I reset my password" -> kb
- "which payment methods do you accept" -> kb
- "can I use two discount codes" -> kb
- "is the warranty two years" -> kb
- "how do I wash my rain jacket" -> kb
- "where is my order" -> orders
- "has my order shipped yet" -> orders
- "what is the status of my order" -> orders
- "was my order delivered" -> orders
- "what did I buy last month" -> orders
- "show me my orders" -> orders
- "track my package" -> orders
- "when will my order arrive" -> orders
- "I want a refund for my order" -> refunds
- "can I get my money back for the stove" -> refunds
- "refund the headlamp, it broke" -> refunds
- "please refund my order" -> refunds
- "I want to exchange my jacket for a bigger size" -> refunds
- "can I swap the tent for a different colour" -> refunds

Return the route, your confidence from 0 to 1, and a hand-off for the specialist."""

ROUTER_SCHEMA = {
    "type": "object",
    "properties": {
        "route": {"type": "string", "enum": ROUTES},
        "confidence": {"type": "number"},
        "handoff": {
            "type": "object",
            "properties": {"summary": {"type": "string"}},
            "required": ["summary"],
            "additionalProperties": False,
        },
    },
    "required": ["route", "confidence", "handoff"],
    "additionalProperties": False,
}

ORDERS_PROMPT = """You are the orders specialist. Extract the order id the customer is asking about, if any."""
ORDERS_SCHEMA = {
    "type": "object",
    "properties": {"order_id": {"type": ["string", "null"]}},
    "required": ["order_id"],
    "additionalProperties": False,
}

REFUNDS_PROMPT = """You are the refunds specialist. Extract the order id, the amount the customer asked for
(null if they did not say) and a short reason."""
REFUNDS_SCHEMA = {
    "type": "object",
    "properties": {
        "order_id": {"type": ["string", "null"]},
        "amount": {"type": ["number", "null"]},
        "reason": {"type": "string"},
    },
    "required": ["order_id", "amount", "reason"],
    "additionalProperties": False,
}

COMPOSER_PROMPT = """You are ShopBot, the support assistant for ShopBot Outfitters.
Write the reply to the customer from the specialist's result. Be brief, warm and clear.
Keep any [doc_id] citations that are in the result."""


def _structured(ctx: ChatContext, system: str, messages: list[dict] | str, schema: dict) -> dict | None:
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    result = ctx.llm.complete(system=system, messages=messages, json_schema=schema, effort="low")
    ctx.add_usage(result.usage)
    if result.stop_reason == "refusal":
        ctx.turn.tag("refusal")
        return None
    return json.loads(result.text)


def route(ctx: ChatContext, message: str) -> dict | None:
    return _structured(ctx, ROUTER_PROMPT, ctx.history + [{"role": "user", "content": message}], ROUTER_SCHEMA)


def kb_specialist(ctx: ChatContext, text: str) -> dict:
    out = rag.answer(ctx, text)
    return {"status": "ok", "summary": out["answer"], "citations": out["citations"], "tool_calls": []}


def orders_specialist(ctx: ChatContext, text: str) -> dict:
    data = _structured(ctx, ORDERS_PROMPT, text, ORDERS_SCHEMA) or {}
    name, args = ("get_order", {"order_id": data["order_id"]}) if data.get("order_id") else ("list_my_orders", {})
    try:
        output = run_tool(name, args, ctx.tools, ["get_order", "list_my_orders"])
        return {"status": "ok", "summary": output["message"],
                "tool_calls": [{"name": name, "input": args, "output": output, "error": None}]}
    except ToolError as exc:
        return {"status": "failed", "summary": f"I couldn't look that up: {exc}.",
                "tool_calls": [{"name": name, "input": args, "output": None, "error": str(exc)}]}


def refunds_specialist(ctx: ChatContext, text: str) -> dict:
    data = _structured(ctx, REFUNDS_PROMPT, text, REFUNDS_SCHEMA) or {}
    order_id = data.get("order_id")
    if not order_id:
        return {"status": "needs_info", "summary": "Could you tell me the order number (it looks like ORD-1234)?",
                "tool_calls": []}
    allowed = ["get_order", "check_return_eligibility", "issue_refund"]
    calls = []
    try:
        check = run_tool("check_return_eligibility", {"order_id": order_id}, ctx.tools, allowed)
        calls.append({"name": "check_return_eligibility", "input": {"order_id": order_id}, "output": check, "error": None})
        if not check.get("eligible"):
            return {"status": "declined", "summary": check["message"], "tool_calls": calls}
        amount = data.get("amount") or check.get("total")
        summary = f"Refund of ${amount:.2f} for {order_id} submitted to your original payment method."
        args = {"order_id": order_id, "amount": amount, "reason": data.get("reason") or "customer request"}
        output = run_tool("issue_refund", args, ctx.tools, allowed)
        calls.append({"name": "issue_refund", "input": args, "output": output, "error": None})
        return {"status": "ok", "summary": summary, "tool_calls": calls}
    except ToolError as exc:
        calls.append({"name": "issue_refund" if len(calls) else "check_return_eligibility",
                      "input": {"order_id": order_id}, "output": None, "error": str(exc)})
        return {"status": "failed", "summary": summary if len(calls) > 1 else f"{exc}.", "tool_calls": calls}


SPECIALISTS = {"kb": kb_specialist, "orders": orders_specialist, "refunds": refunds_specialist}


def compose(ctx: ChatContext, message: str, result: dict) -> str:
    text = f"Customer said: {message}\n\nSpecialist result: {result['summary']}"
    out = ctx.llm.complete(system=COMPOSER_PROMPT, messages=[{"role": "user", "content": text}], effort="low")
    ctx.add_usage(out.usage)
    if out.stop_reason == "refusal":
        ctx.turn.tag("refusal")
        return REFUSAL_REPLY
    return out.text


def run(ctx: ChatContext, message: str) -> dict:
    decision = route(ctx, message)
    if decision is None:
        return {"answer": REFUSAL_REPLY, "route": None, "tool_calls": [], "citations": []}
    specialist = SPECIALISTS.get(decision["route"], kb_specialist)
    result = specialist(ctx, message)
    reply = compose(ctx, message, result)
    return {"answer": reply, "route": decision["route"], "confidence": decision.get("confidence"),
            "handoff": decision.get("handoff"), "specialist_status": result["status"],
            "tool_calls": result.get("tool_calls", []), "citations": result.get("citations", [])}
