"""Minimal Anthropic-compatible MiniMax transport used by Root v13."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


class ProviderError(RuntimeError):
    def __init__(self, code: str, detail: str = "", status: int | None = None):
        self.code, self.detail, self.status = code, detail, status
        super().__init__(code)


class MiniMaxAnthropicTransport:
    """Translate the runtime's existing tool envelope to Anthropic Messages."""

    def __init__(self, endpoint: str, timeout: float = 90.0):
        self.endpoint, self.timeout = endpoint, timeout

    @staticmethod
    def request_body(payload: dict[str, Any]) -> dict[str, Any]:
        messages = []
        system = None
        for message in payload.get("messages", ()):
            if message.get("role") == "system":
                system = message.get("content", "")
                continue
            content = message.get("content", "")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            messages.append({"role": message["role"], "content": content})
        tools = []
        for item in payload.get("tools", ()):
            function = item.get("function", item)
            tools.append({
                "name": function["name"],
                "description": function.get("description", ""),
                "input_schema": function.get("parameters", {"type": "object"}),
            })
        result = {
            "model": payload["model"], "messages": messages,
            "tools": tools, "max_tokens": payload.get(
                "max_tokens", payload.get("max_completion_tokens", 1024),
            ),
        }
        if system is not None:
            result["system"] = system
        choice = payload.get("tool_choice")
        if choice == "auto" or choice is None:
            result["tool_choice"] = {"type": "auto"}
        elif isinstance(choice, dict):
            result["tool_choice"] = choice
        for key in ("temperature", "top_p", "thinking", "metadata", "stream"):
            if key in payload:
                result[key] = payload[key]
        return result

    @staticmethod
    def response_body(value: dict[str, Any]) -> dict[str, Any]:
        blocks = value.get("content")
        if not isinstance(blocks, list):
            raise ProviderError("PROVIDER_RESPONSE_INVALID")
        calls = []
        for block in blocks:
            if block.get("type") != "tool_use":
                continue
            if not isinstance(block.get("name"), str) or not isinstance(block.get("input"), dict):
                raise ProviderError("PROVIDER_TOOL_USE_INVALID")
            calls.append({
                "id": block.get("id", ""),
                "type": "function",
                "function": {
                    "name": block["name"],
                    "arguments": json.dumps(block["input"], ensure_ascii=False),
                },
            })
        return {
            "id": value.get("id"), "model": value.get("model"),
            "type": value.get("type"), "role": value.get("role"),
            "content_blocks": blocks, "usage": value.get("usage", {}),
            "stop_reason": value.get("stop_reason"),
            "choices": [{"message": {"role": "assistant", "tool_calls": calls}}],
        }

    def __call__(self, payload: dict[str, Any], api_key: str) -> dict[str, Any]:
        request = urllib.request.Request(
            self.endpoint, data=json.dumps(self.request_body(payload), ensure_ascii=False).encode(),
            headers={
                "x-api-key": api_key, "anthropic-version": "2023-06-01",
                "Content-Type": "application/json", "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return self.response_body(json.loads(response.read().decode()))
        except urllib.error.HTTPError as exc:
            detail = exc.read(600).decode("utf-8", errors="replace")
            code = {
                401: "PROVIDER_AUTH_INVALID", 403: "PROVIDER_AUTH_INVALID",
                404: "PROVIDER_ENDPOINT_INVALID", 429: "PROVIDER_RATE_LIMITED",
            }.get(exc.code, "PROVIDER_SERVICE_ERROR" if exc.code >= 500 else "PROVIDER_HTTP_ERROR")
            raise ProviderError(code, detail, exc.code) from exc
        except (TimeoutError, urllib.error.URLError) as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", type(exc).__name__) from exc
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ProviderError("PROVIDER_RESPONSE_INVALID", type(exc).__name__) from exc
