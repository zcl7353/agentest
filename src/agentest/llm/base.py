"""LLM 客户端的最小接口。

只保留本项目需要的同步单轮补全，不引入流式、工具调用等能力。
接口窄，测试时替换成脚本化实现更容易。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    model: str
    stop_reason: str = ""


class LLMClient(Protocol):
    def complete(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 16000,
    ) -> LLMResponse:
        """发一轮对话，返回文本和 token 用量。"""
        ...
