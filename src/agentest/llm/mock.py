"""脚本化 LLM，用于单元测试和离线演示。"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from agentest.llm.base import LLMResponse


class ScriptedClient:
    """按顺序返回预先准备好的回复。

    responses 可以是字符串列表，也可以是接收 prompt 的函数，方便根据
    第几轮生成不同内容。
    """

    def __init__(
        self,
        responses: Iterable[str] | Callable[[str], str],
        *,
        model: str = "mock",
    ) -> None:
        self._responses = list(responses) if not callable(responses) else responses
        self._index = 0
        self._calls: list[tuple[str, str]] = []
        self.model = model

    @property
    def calls(self) -> list[tuple[str, str]]:
        return list(self._calls)

    def complete(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 16000,
    ) -> LLMResponse:
        self._calls.append((system, user))
        if callable(self._responses):
            text = self._responses(user)
        else:
            if self._index >= len(self._responses):
                raise RuntimeError("ScriptedClient 的预设回复已用完")
            text = self._responses[self._index]
            self._index += 1
        return LLMResponse(
            text=text.strip(),
            input_tokens=max(1, len(system + user) // 4),
            output_tokens=max(1, len(text) // 4),
            model=self.model,
            stop_reason="end_turn",
        )
