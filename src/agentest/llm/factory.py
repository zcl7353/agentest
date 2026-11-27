"""按 provider 名字构造客户端。"""

from __future__ import annotations

import os

from agentest.llm.base import LLMClient


def make_client(
    provider: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> LLMClient:
    provider = (provider or os.getenv("AGENTEST_PROVIDER") or "anthropic").lower()

    if provider == "anthropic":
        from agentest.llm.anthropic_client import AnthropicClient

        return AnthropicClient(model=model, base_url=base_url)

    if provider in {"openai", "openai-compatible"}:
        from agentest.llm.openai_compat import OpenAICompatibleClient

        return OpenAICompatibleClient(model=model, base_url=base_url)

    raise ValueError(
        f"不支持的 provider: {provider}，可选 anthropic / openai"
    )
