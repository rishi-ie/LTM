from __future__ import annotations

import json
import urllib.error

import pytest

from parasite_v1.anthropic_transport import MiniMaxAnthropicTransport, ProviderError


def payload() -> dict:
    return {
        "model": "MiniMax-M2.7",
        "messages": [{"role": "system", "content": "system"},
                     {"role": "user", "content": "question"}],
        "tools": [{"type": "function", "function": {
            "name": "submit", "description": "do it",
            "parameters": {"type": "object", "properties": {"value": {"type": "integer"}}},
        }}],
        "tool_choice": "auto", "max_completion_tokens": 64,
        "temperature": 0.1, "top_p": 0.9, "thinking": {"type": "adaptive"},
    }


def test_request_body_uses_anthropic_messages_and_tools() -> None:
    value = MiniMaxAnthropicTransport.request_body(payload())
    assert value["system"] == "system"
    assert value["messages"] == [{"role": "user", "content": [{"type": "text", "text": "question"}]}]
    assert value["tools"][0]["input_schema"]["type"] == "object"
    assert value["tool_choice"] == {"type": "auto"}
    assert value["max_tokens"] == 64


def test_response_body_normalizes_tool_use_and_preserves_usage() -> None:
    value = MiniMaxAnthropicTransport.response_body({
        "id": "msg_1", "model": "MiniMax-M2.7", "role": "assistant",
        "content": [{"type": "thinking", "thinking": "..."},
                    {"type": "tool_use", "id": "tool_1", "name": "submit", "input": {"value": 1}}],
        "usage": {"input_tokens": 10, "output_tokens": 2}, "stop_reason": "tool_use",
    })
    call = value["choices"][0]["message"]["tool_calls"][0]
    assert call["function"]["name"] == "submit"
    assert json.loads(call["function"]["arguments"]) == {"value": 1}
    assert value["usage"]["output_tokens"] == 2
    assert value["content_blocks"][0]["type"] == "thinking"


@pytest.mark.parametrize("status,code", [
    (401, "PROVIDER_AUTH_INVALID"), (403, "PROVIDER_AUTH_INVALID"),
    (404, "PROVIDER_ENDPOINT_INVALID"), (429, "PROVIDER_RATE_LIMITED"),
    (500, "PROVIDER_SERVICE_ERROR"),
])
def test_http_failures_are_stable(monkeypatch, status: int, code: str) -> None:
    class Failed:
        def __enter__(self):
            raise urllib.error.HTTPError("url", status, "failure", {}, None)

        def __exit__(self, *_):
            return False

    monkeypatch.setattr("urllib.request.urlopen", lambda *_args, **_kwargs: Failed())
    with pytest.raises(ProviderError, match=code):
        MiniMaxAnthropicTransport("https://example.invalid")(payload(), "secret")


def test_network_failure_does_not_include_key(monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise urllib.error.URLError("dns")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(ProviderError) as error:
        MiniMaxAnthropicTransport("https://example.invalid")(payload(), "super-secret")
    assert error.value.code == "PROVIDER_UNAVAILABLE"
    assert "super-secret" not in str(error.value)
