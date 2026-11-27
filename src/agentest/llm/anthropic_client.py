"""Anthropic Messages API 适配器。

使用官方 anthropic SDK。凭据和 base_url 沿用 SDK 的环境变量约定：
ANTHROPIC_API_KEY 或 ANTHROPIC_AUTH_TOKEN，ANTHROPIC_BASE_URL。
也可以用参数显式覆盖。
"""

from __future__ import annotations

import os

from agentest.llm.base import LLMResponse

DEFAULT_MODEL = "claude-opus-5-5"


class AnthropicClient:
    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - 依赖缺失时给出可操作的提示
            raise RuntimeError(
                "缺少 anthropic 依赖，请先执行 pip install anthropic"
            ) from exc

        kwargs: dict[str, str] = {}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = anthropic.Anthropic(**kwargs)
        self.model = (
            model
            or os.getenv("AGENTEST_MODEL")
            or os.getenv("ANTHROPIC_MODEL")
            or DEFAULT_MODEL
        )

    def complete(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 16000,
    ) -> LLMResponse:
        response = self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(
            block.text for block in response.content if block.type == "text"
        )
        return LLMResponse(
            text=text.strip(),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            model=self.model,
            stop_reason=response.stop_reason or "",
        )
