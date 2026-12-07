"""Tracing: one trace per chat turn, with child spans you add for each step.

    with tracer.turn("rag", session_id=..., user_id=..., input={...}) as turn:
        with turn.span("retrieve", kind="retriever", input={"query": q}) as span:
            chunks = search(q)
            span.end(output=[c.doc_id for c in chunks])
        with turn.span("llm", kind="generation", input=messages, model=llm.model) as span:
            result = llm.complete(...)
            span.end(output=result.text, usage=result.usage)
        turn.end(output={...}, usage=total_usage)

Backends (env TRACING): `langfuse` (your Langfuse project), `memory` (kept in
this process, for tests) or `off`. `langfuse` falls back to `off` when the
Langfuse keys are empty. Every backend also keeps a copy in memory, so tests
and the API can read the span tree back.
"""

from __future__ import annotations

import contextlib
import logging
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from ..config import settings

log = logging.getLogger("shopbot.tracing")
KINDS = {"span", "generation", "tool", "retriever", "agent", "chain", "guardrail"}
MEMORY: "OrderedDict[str, dict]" = OrderedDict()  # trace_id -> trace record (latest 500)


@dataclass
class Span:
    name: str
    kind: str = "span"
    input: Any = None
    output: Any = None
    usage: dict | None = None
    metadata: dict = field(default_factory=dict)
    model: str | None = None
    level: str = "DEFAULT"
    started: float = field(default_factory=time.time)
    ended: float | None = None
    children: list["Span"] = field(default_factory=list)
    _lf: Any = None

    def end(self, output: Any = None, usage: dict | None = None, metadata: dict | None = None,
            level: str | None = None) -> None:
        if output is not None:
            self.output = output
        if usage is not None:
            self.usage = dict(usage)
        if metadata:
            self.metadata.update(metadata)
        if level:
            self.level = level
        self.ended = time.time()
        if self._lf is not None:
            try:
                kwargs = {"output": self.output, "metadata": self.metadata or None}
                if self.usage:
                    kwargs["usage_details"] = {"input": self.usage.get("input_tokens", 0),
                                               "output": self.usage.get("output_tokens", 0)}
                if self.level != "DEFAULT":
                    kwargs["level"] = self.level
                self._lf.update(**kwargs)
                self._lf.end()
            except Exception as exc:  # tracing must never break a chat turn
                log.warning("langfuse span end failed: %s", exc)

    def to_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "input": self.input, "output": self.output,
                "usage": self.usage, "metadata": self.metadata, "model": self.model, "level": self.level,
                "duration_ms": round(((self.ended or time.time()) - self.started) * 1000, 1),
                "children": [c.to_dict() for c in self.children]}


class Turn:
    """The trace for one chat turn. Create child spans with `span()`."""

    def __init__(self, tracer: "Tracer", name: str, session_id: str, user_id: str, input: Any, metadata: dict):
        self.tracer = tracer
        self.trace_id = uuid.uuid4().hex
        self.root = Span(name=name, kind="agent", input=input, metadata=dict(metadata))
        self.session_id, self.user_id = session_id, user_id
        self.tags: list[str] = []
        self._stack: list[Span] = [self.root]
        self.url: str | None = None

    @contextlib.contextmanager
    def span(self, name: str, kind: str = "span", input: Any = None, model: str | None = None,
             metadata: dict | None = None):
        parent = self._stack[-1]
        kind = kind if kind in KINDS else "span"
        child = Span(name=name, kind=kind, input=input, model=model, metadata=dict(metadata or {}))
        parent.children.append(child)
        if parent._lf is not None:
            try:
                as_type = "generation" if kind == "generation" else kind
                child._lf = parent._lf.start_observation(name=name, as_type=as_type, input=input, model=model,
                                                         metadata=metadata or None)
            except Exception as exc:
                log.warning("langfuse span start failed: %s", exc)
        self._stack.append(child)
        try:
            yield child
        except Exception as exc:
            child.end(output={"error": str(exc)}, level="ERROR")
            raise
        finally:
            self._stack.pop()
            if child.ended is None:
                child.end()

    def tag(self, tag: str) -> None:
        self.tags.append(tag)

    def end(self, output: Any = None, usage: dict | None = None) -> None:
        self.root.end(output=output, usage=usage)

    def to_dict(self) -> dict:
        return {"trace_id": self.trace_id, "name": self.root.name, "session_id": self.session_id,
                "user_id": self.user_id, "tags": self.tags, "url": self.url, **self.root.to_dict()}


class Tracer:
    def __init__(self):
        cfg = settings()
        self.mode = cfg.tracing
        self.client = None
        if self.mode == "langfuse":
            if not (cfg.langfuse_public_key and cfg.langfuse_secret_key):
                self.mode = "off"
            else:
                try:
                    from langfuse import Langfuse

                    self.client = Langfuse(public_key=cfg.langfuse_public_key, secret_key=cfg.langfuse_secret_key,
                                           base_url=cfg.langfuse_base_url)
                except Exception as exc:
                    log.warning("Langfuse disabled: %s", exc)
                    self.mode = "off"

    @contextlib.contextmanager
    def turn(self, name: str, *, session_id: str, user_id: str, input: Any, metadata: dict | None = None):
        turn = Turn(self, name, session_id, user_id, input, metadata or {})
        with contextlib.ExitStack() as stack:
            if self.client is not None:
                try:
                    from langfuse import propagate_attributes

                    stack.enter_context(propagate_attributes(session_id=session_id, user_id=user_id,
                                                             trace_name=name, metadata={"mode": name}))
                    turn.root._lf = stack.enter_context(self.client.start_as_current_observation(
                        name=name, as_type="agent", input=input, metadata=metadata or None, end_on_exit=False))
                    turn.trace_id = turn.root._lf.trace_id
                    turn.url = self.client.get_trace_url(trace_id=turn.trace_id)
                except Exception as exc:
                    log.warning("langfuse trace start failed: %s", exc)
                    turn.root._lf = None
            try:
                yield turn
            finally:
                if turn.root.ended is None:
                    turn.end()
                MEMORY[turn.trace_id] = turn.to_dict()
                while len(MEMORY) > 500:
                    MEMORY.popitem(last=False)
        if self.client is not None:
            try:
                self.client.flush()
            except Exception as exc:
                log.warning("langfuse flush failed: %s", exc)

    def score(self, trace_id: str, name: str, value: float, comment: str | None = None) -> None:
        if self.client is not None:
            self.client.create_score(name=name, value=value, trace_id=trace_id, comment=comment)


_TRACER: Tracer | None = None


def get_tracer() -> Tracer:
    global _TRACER
    if _TRACER is None:
        _TRACER = Tracer()
    return _TRACER


def reset_tracer() -> None:
    global _TRACER
    _TRACER = None


def walk(trace: dict):
    """Yield every span in a stored trace, depth first (the root first)."""
    stack = [trace]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.get("children", [])))
