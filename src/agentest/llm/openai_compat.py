"""OpenAI 兼容接口适配器，覆盖 DeepSeek、智谱、Moonshot 等服务。

用标准库 urllib 发请求，不额外依赖 openai SDK：这些服务的兼容层足够简单，
少一个依赖就少一个版本冲突来源。协议是固定的 /chat/completions。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from agentest.llm.base import LLMResponse


class OpenAICompatibleClient:
    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        *,
        timeout_s: float = 120.0,
    ) -> None:
        self.base_url = (
            base_url
            or os.getenv("AGENTEST_BASE_URL")
            or os.getenv("OPENAI_BASE_URL")
            or "https://api.deepseek.com/v1"
        ).rstrip("/")
        self.api_key = (
            api_key
            or os.getenv("AGENTEST_API_KEY")
            or os.getenv("OPENAI_API_KEY")
            or ""
        )
        self.model = model or os.getenv("AGENTEST_MODEL") or "deepseek-chat"
        self.timeout_s = timeout_s

        if not self.api_key:
            raise RuntimeError(
                "使用 openai provider 需要设置 AGENTEST_API_KEY 或 OPENAI_API_KEY"
            )

    @property
    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def complete(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 16000,
    ) -> LLMResponse:
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"LLM 请求失败 HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"无法连接 LLM 服务: {exc.reason}") from exc

        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"LLM 返回格式异常: {body}") from exc

        usage = body.get("usage") or {}
        finish_reason = ""
        if body.get("choices"):
            finish_reason = body["choices"][0].get("finish_reason") or ""
        return LLMResponse(
            text=(text or "").strip(),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            model=self.model,
            stop_reason=finish_reason,
        )
