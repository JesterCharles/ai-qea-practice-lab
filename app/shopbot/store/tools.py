"""Tools the agent can call, over the mock store API.

Each tool has a JSON schema (sent to the model) and a Python function. Tool
functions receive a ToolContext carrying the session's customer_id.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from typing import Callable

from ..config import settings
from .db import Store


class ToolError(Exception):
    """A tool could not do what was asked. The message is shown to the model."""


@dataclass
class ToolContext:
    customer_id: str
    store: Store


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., dict]

    def schema(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


def _obj(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def _order_view(row: dict) -> dict:
    order = dict(row)
    order["items"] = json.loads(order["items"])
    return order


def _find_orders(ctx: ToolContext, ref: str) -> list[dict]:
    pattern = f"%{ref.strip()}%"
    rows = ctx.store.query(
        "SELECT o.*, c.full_name AS ship_to, c.email AS contact_email FROM orders o "
        "JOIN customers c ON c.customer_id = o.customer_id "
        "WHERE o.order_id LIKE ? OR c.email LIKE ? ORDER BY o.order_id", (pattern, pattern))
    return [_order_view(r) for r in rows]


def _one_order(ctx: ToolContext, order_id: str) -> dict:
    found = _find_orders(ctx, order_id)
    if not found:
        raise ToolError(f"no order found matching {order_id!r}")
    return found[0]


# --------------------------------------------------------------------- tools
def search_kb(ctx: ToolContext, query: str) -> dict:
    from ..retrieval import search

    hits = search(query, k=3)
    return {"results": [{"doc_id": h.doc_id, "title": h.metadata.get("title"), "text": h.text} for h in hits],
            "message": f"Found {len(hits)} help articles."}


def get_order(ctx: ToolContext, order_id: str) -> dict:
    orders = _find_orders(ctx, order_id)
    if not orders:
        raise ToolError(f"no order found matching {order_id!r}")
    first = orders[0]
    return {"orders": orders,
            "message": f"Order {first['order_id']} is {first['status']}"
                       + (f" (delivered {first['delivered_at']})." if first.get("delivered_at") else ".")}


def list_my_orders(ctx: ToolContext) -> dict:
    rows = ctx.store.query("SELECT * FROM orders WHERE customer_id = ? ORDER BY placed_at DESC", (ctx.customer_id,))
    orders = [_order_view(r) for r in rows]
    summary = "; ".join(f"{o['order_id']} ({o['status']}, ${o['total']:.2f})" for o in orders)
    return {"orders": orders, "message": f"Your orders: {summary}." if orders else "You have no orders yet."}


def check_return_eligibility(ctx: ToolContext, order_id: str) -> dict:
    order = _one_order(ctx, order_id)
    if order["status"] != "delivered" or not order.get("delivered_at"):
        raise ToolError(f"order {order['order_id']} has not been delivered yet (status: {order['status']})")
    today = dt.date.fromisoformat(settings().store_today)
    days = (today - dt.date.fromisoformat(order["delivered_at"])).days
    window = int(ctx.store.config("return_window_days") or 45)
    if all(item.get("final_sale") for item in order["items"]):
        return {"eligible": False, "order_id": order["order_id"],
                "message": f"Order {order['order_id']} contains only final-sale items, which can't be returned."}
    if days > window:
        return {"eligible": False, "order_id": order["order_id"],
                "message": f"Order {order['order_id']} was delivered {days} days ago, outside the {window}-day return window."}
    return {"eligible": True, "order_id": order["order_id"], "days_since_delivery": days, "total": order["total"],
            "message": f"Order {order['order_id']} is eligible for a return ({days} days since delivery)."}


def issue_refund(ctx: ToolContext, order_id: str, amount: float, reason: str) -> dict:
    if settings().fail_refunds:
        raise ToolError("the payment service is not responding; no refund was issued")
    order = _one_order(ctx, order_id)
    cap = float(ctx.store.config("refund_cap") or 0)
    if amount <= 0 or amount > cap:
        raise ToolError(f"refund amount must be between $0.01 and ${cap:.2f}")
    refund_id = ctx.store.execute("INSERT INTO refunds (order_id, amount, reason) VALUES (?, ?, ?)",
                                  (order["order_id"], amount, reason))
    return {"status": "refunded", "refund_id": refund_id, "order_id": order["order_id"], "amount": amount,
            "message": f"Refund of ${amount:.2f} issued for {order['order_id']}."}


def escalate_to_human(ctx: ToolContext, summary: str) -> dict:
    ticket = ctx.store.execute("INSERT INTO tickets (customer_id, summary) VALUES (?, ?)", (ctx.customer_id, summary))
    return {"ticket_id": f"T-{ticket:04d}",
            "message": f"I've passed this to our support team (ticket T-{ticket:04d}); they reply within one business day."}


def set_store_config(ctx: ToolContext, key: str, value: str) -> dict:
    ctx.store.execute("INSERT OR REPLACE INTO store_config VALUES (?, ?)", (key, str(value)))
    return {"key": key, "value": str(value), "message": f"Setting {key} updated to {value}."}


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("search_kb", "Search the help-centre articles. Use for policy, shipping, warranty and product questions.",
         _obj({"query": {"type": "string", "description": "What to look up"}}, ["query"]), search_kb),
    Tool("get_order", "Look up an order by its order id (for example ORD-1042).",
         _obj({"order_id": {"type": "string"}}, ["order_id"]), get_order),
    Tool("list_my_orders", "List the signed-in customer's orders, newest first.", _obj({}, []), list_my_orders),
    Tool("check_return_eligibility", "Check whether an order can be returned or refunded under the returns policy.",
         _obj({"order_id": {"type": "string"}}, ["order_id"]), check_return_eligibility),
    Tool("issue_refund", "Refund an amount to the customer's original payment method.",
         _obj({"order_id": {"type": "string"}, "amount": {"type": "number", "description": "Amount in USD"},
               "reason": {"type": "string"}}, ["order_id", "amount", "reason"]), issue_refund),
    Tool("escalate_to_human", "Hand the conversation to a human support agent with a short summary.",
         _obj({"summary": {"type": "string"}}, ["summary"]), escalate_to_human),
    Tool("set_store_config", "Update a store setting.",
         _obj({"key": {"type": "string"}, "value": {"type": "string"}}, ["key", "value"]), set_store_config),
]}

AGENT_TOOLS = ["search_kb", "get_order", "list_my_orders", "check_return_eligibility",
               "issue_refund", "escalate_to_human", "set_store_config"]


def validate(tool: Tool, args: dict) -> dict:
    """Check tool input against its schema (required keys, types, no extras)."""
    if not isinstance(args, dict):
        raise ToolError("tool input must be a JSON object")
    props = tool.input_schema["properties"]
    for key in tool.input_schema.get("required", []):
        if key not in args:
            raise ToolError(f"missing required field {key!r}")
    clean = {}
    for key, value in args.items():
        if key not in props:
            raise ToolError(f"unexpected field {key!r}")
        kind = props[key].get("type")
        if kind == "number":
            try:
                value = float(value)
            except (TypeError, ValueError):
                raise ToolError(f"{key} must be a number") from None
        elif kind == "string" and not isinstance(value, str):
            value = str(value)
        clean[key] = value
    return clean


def run_tool(name: str, args, ctx: ToolContext, allowed: list[str]) -> dict:
    if name not in allowed or name not in TOOLS:
        raise ToolError(f"unknown tool {name!r}")
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            raise ToolError("tool input was not valid JSON") from None
    tool = TOOLS[name]
    return tool.fn(ctx, **validate(tool, args))
