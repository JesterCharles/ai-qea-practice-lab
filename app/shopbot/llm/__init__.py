"""Pick the model provider from settings."""

from __future__ import annotations

import sys

from ..config import Settings, settings as load_settings
from .base import LLMProvider, LLMResult, REFUSAL_REPLY  # noqa: F401

# USD per million tokens (input, output). Haiku 5.5 price for prompts up to 100K tokens.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "mock": (0.10, 0.50),  # priced like the default model so budgets mean the same thing offline
}


def cost_usd(model: str, usage: dict) -> float:
    price_in, price_out = PRICES.get(model, PRICES["claude-haiku-5-5"])
    return (usage.get("input_tokens", 0) * price_in + usage.get("output_tokens", 0) * price_out) / 1_000_000


def get_provider(cfg: Settings | None = None) -> LLMProvider:
    cfg = cfg or load_settings()
    if cfg.llm_provider == "mock":
        from .mock_provider import MockProvider

        return MockProvider()
    if cfg.llm_provider == "anthropic":
        if not cfg.anthropic_api_key:
            print("ShopBot: LLM_PROVIDER=anthropic needs ANTHROPIC_API_KEY in .env "
                  "(or set LLM_PROVIDER=mock to run offline).", file=sys.stderr)
            raise SystemExit(1)
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(cfg.app_model, cfg.anthropic_api_key, cfg.app_max_tokens)
    print(f"ShopBot: unknown LLM_PROVIDER={cfg.llm_provider!r}; use anthropic or mock.", file=sys.stderr)
    raise SystemExit(1)
