"""Claude through the official `anthropic` SDK.

Request shape (current API for Haiku 5.5 and newer models):
  * sampling parameters (temperature, top_p, top_k) are never sent
  * effort is always set, in output_config
  * JSON output uses structured outputs (output_config.format), never an assistant prefill
  * tools are offered with tool_choice "auto"
"""

from __future__ import annotations

import anthropic

from .base import LLMResult


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, model: str, api_key: str, max_tokens: int = 1024) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self._client = anthropic.Anthropic(api_key=api_key)

    def complete(self, *, system: str, messages: list[dict], tools: list[dict] | None = None,
                 effort: str = "low", json_schema: dict | None = None,
                 max_tokens: int | None = None) -> LLMResult:
        output_config: dict = {"effort": effort}
        if json_schema:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        request: dict = {
            "model": self.model,
            "max_tokens": max_tokens or self.max_tokens,
            "system": system,
            "messages": messages,
            "output_config": output_config,
        }
        if tools:
            request.update(tools=tools, tool_choice={"type": "auto"})
        response = self._client.messages.create(**request)
        return LLMResult(
            content=list(response.content),
            stop_reason=response.stop_reason or "end_turn",
            usage={"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens},
            model=response.model,
        )
