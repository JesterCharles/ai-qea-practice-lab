"""Claude as the eval judge for DeepEval, plus a running spend meter.

The judge never sends temperature / top_p / top_k (Haiku 5.5 rejects non-default
values), sets effort explicitly and checks stop_reason before reading content.
"""

from __future__ import annotations

import asyncio
import os
import threading

from deepeval.models import DeepEvalBaseLLM

PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}


class Spend:
    """Total tokens and dollars spent by the live suite (app turns + judge calls)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.input_tokens = self.output_tokens = 0
        self.usd = 0.0
        self.cases = 0

    def add(self, input_tokens: int, output_tokens: int, model: str) -> None:
        price_in, price_out = PRICES.get(model, PRICES["claude-haiku-5-5"])
        with self.lock:
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens
            self.usd += (input_tokens * price_in + output_tokens * price_out) / 1_000_000

    def add_app(self, usage: dict) -> None:
        with self.lock:
            self.cases += 1
            self.input_tokens += usage.get("input_tokens", 0)
            self.output_tokens += usage.get("output_tokens", 0)
            self.usd += usage.get("cost_usd", 0.0)

    def summary(self) -> str:
        return (f"Live suite spend: {self.cases} app turns, {self.input_tokens:,} input + "
                f"{self.output_tokens:,} output tokens, about ${self.usd:.4f} "
                f"(cap EVAL_MAX_USD=${float(os.getenv('EVAL_MAX_USD', '1.00')):.2f}).")


SPEND = Spend()


class ClaudeJudge(DeepEvalBaseLLM):
    def __init__(self, model: str | None = None):
        import anthropic

        self.model_id = model or os.getenv("JUDGE_MODEL", "claude-haiku-5-5")
        self.client = anthropic.Anthropic()
        super().__init__(self.model_id)

    def load_model(self):
        return self.client

    def generate(self, prompt: str) -> str:
        response = self.client.messages.create(
            model=self.model_id,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "low"},
        )
        SPEND.add(response.usage.input_tokens, response.usage.output_tokens, self.model_id)
        if response.stop_reason == "refusal":
            return "{}"
        return "".join(b.text for b in response.content if b.type == "text")

    async def a_generate(self, prompt: str) -> str:
        return await asyncio.to_thread(self.generate, prompt)

    def get_model_name(self) -> str:
        return self.model_id
