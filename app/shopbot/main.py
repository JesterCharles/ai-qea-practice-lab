"""HTTP API and chat UI.

    POST /chat  {mode, session_id, message}   header X-Customer-Id: C001
    -> {answer, citations[], tool_calls[], route?, trace_id, trace_url, usage}
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .config import settings
from .llm import get_provider
from .modes import agent, multi, rag
from .modes.common import ChatContext
from .store import get_store
from .tracing import get_tracer

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("shopbot")
for noisy in ("httpx", "httpx2", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

MODES = {"rag": rag.run, "agent": agent.run, "multi": multi.run}
SESSIONS: dict[tuple[str, str, str], list[dict]] = {}  # (mode, customer_id, session_id)
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="ShopBot practice lab")
LLM = get_provider()  # refuses to start in anthropic mode without a key


class ChatRequest(BaseModel):
    mode: Literal["rag", "agent", "multi"] = "rag"
    session_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    message: str = Field(min_length=1, max_length=4000)


@app.get("/health")
def health() -> dict:
    cfg = settings()
    return {"status": "ok", "llm_provider": LLM.name, "model": LLM.model, "tracing": get_tracer().mode,
            "collection": cfg.collection}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/customers")
def customers() -> list[dict]:
    return [{"customer_id": c["customer_id"], "label": f"{c['customer_id']} · {c['full_name'].split()[0]}"}
            for c in get_store().customers()]


def chat_turn(req: ChatRequest, customer_id: str) -> dict:
    store = get_store()
    customer = store.customer(customer_id)
    if customer is None:
        raise HTTPException(status_code=400, detail=f"unknown customer {customer_id!r}")
    history = SESSIONS.setdefault((req.mode, customer["customer_id"], req.session_id), [])
    tracer = get_tracer()
    turn_input = {"message": req.message,
                  "customer": {"customer_id": customer["customer_id"], "full_name": customer["full_name"],
                               "email": customer["email"]}}
    with tracer.turn(req.mode, session_id=req.session_id, user_id=customer["customer_id"], input=turn_input,
                     metadata={"mode": req.mode, "session_id": req.session_id, "llm_provider": LLM.name}) as turn:
        ctx = ChatContext(customer=customer, session_id=req.session_id, history=list(history),
                          llm=LLM, store=store, turn=turn)
        out = MODES[req.mode](ctx, req.message)
        turn.end(output={"answer": out["answer"], "citations": out.get("citations", [])}, usage=ctx.usage)
    history += [{"role": "user", "content": req.message}, {"role": "assistant", "content": out["answer"]}]
    return {
        "answer": out["answer"],
        "citations": out.get("citations", []),
        "tool_calls": [{"name": c["name"], "input": c["input"], "error": c.get("error")}
                       for c in out.get("tool_calls", [])],
        "route": out.get("route"),
        "mode": req.mode,
        "session_id": req.session_id,
        "trace_id": turn.trace_id,
        "trace_url": turn.url,
        "usage": ctx.usage,
        "debug": {k: v for k, v in out.items() if k in {"retrieved", "chunks", "confidence", "handoff",
                                                         "specialist_status"}},
    }


@app.post("/chat")
def chat(req: ChatRequest, x_customer_id: str = Header(default="C001")) -> dict:
    return chat_turn(req, x_customer_id)


@app.post("/reset")
def reset() -> dict:
    """Forget chat sessions and reload the store from data/seed (refunds, tickets and settings reset)."""
    SESSIONS.clear()
    get_store.cache_clear()
    get_store()
    return {"status": "reset"}
