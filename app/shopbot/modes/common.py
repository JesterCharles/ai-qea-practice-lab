"""What every mode gets for one chat turn."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..llm import LLMProvider, cost_usd
from ..store import Store
from ..store.tools import ToolContext
from ..tracing import Turn


@dataclass
class ChatContext:
    customer: dict
    session_id: str
    history: list[dict]            # earlier turns: [{"role": "user"|"assistant", "content": str}]
    llm: LLMProvider
    store: Store
    turn: Turn
    usage: dict = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0, "llm_calls": 0})

    @property
    def tools(self) -> ToolContext:
        return ToolContext(customer_id=self.customer["customer_id"], store=self.store)

    def add_usage(self, usage: dict) -> None:
        self.usage["input_tokens"] += usage.get("input_tokens", 0)
        self.usage["output_tokens"] += usage.get("output_tokens", 0)
        self.usage["llm_calls"] += 1
        self.usage["cost_usd"] = round(cost_usd(self.llm.model, self.usage), 6)
