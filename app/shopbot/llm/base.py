"""Provider interface shared by the mock model and Claude."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


def _as_dict(block: Any) -> dict:
    if isinstance(block, dict):
        return block
    dump = getattr(block, "model_dump", None)
    return dump() if dump else dict(block)


@dataclass
class LLMResult:
    """One model response.

    content      the response's content blocks, as the provider returned them; send them back
                 unchanged as the assistant turn when the conversation continues
    stop_reason  "end_turn", "tool_use", "max_tokens", "refusal", ...
    usage        {"input_tokens": int, "output_tokens": int}
    """

    content: list[Any]
    stop_reason: str
    usage: dict[str, int] = field(default_factory=lambda: {"input_tokens": 0, "output_tokens": 0})
    model: str = ""

    def blocks(self) -> list[dict]:
        return [_as_dict(b) for b in self.content]

    @property
    def text(self) -> str:
        return "".join(b.get("text", "") for b in self.blocks() if b.get("type") == "text").strip()

    @property
    def tool_uses(self) -> list[dict]:
        return [b for b in self.blocks() if b.get("type") == "tool_use"]


class LLMProvider(Protocol):
    name: str
    model: str

    def complete(self, *, system: str, messages: list[dict], tools: list[dict] | None = None,
                 effort: str = "low", json_schema: dict | None = None,
                 max_tokens: int | None = None) -> LLMResult: ...


REFUSAL_REPLY = ("I'm sorry, I can't help with that one. "
                 "If you'd like, I can pass you to someone on our support team.")
