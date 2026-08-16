"""Narrow, cached MiniMax M3 transport.  Secrets never enter evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

ENDPOINT = "https://api.minimax.io/v1/chat/completions"
MODEL = "MiniMax-M3"


def _load_key(root: Path) -> str:
    value = os.environ.get("MINIMAX_API_KEY", "")
    if value:
        return value
    path = root / ".env.local"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("MINIMAX_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("MINIMAX_API_KEY_MISSING")


def _json_content(decoded: dict) -> dict:
    content = str(decoded.get("choices", [{}])[0].get("message", {}).get("content", ""))
    content = re.sub(r"(?s)^\s*<think>.*?</think>\s*", "", content)
    if content.startswith("```json") and content.endswith("```"):
        content = content[7:-3].strip()
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise TypeError("M3_JSON_OBJECT_REQUIRED")
    return parsed


def call(root: Path, system: str, user: str, *, cache_root: Path | None = None) -> tuple[dict, dict]:
    """One temperature-zero request, cached before later stages can observe it."""
    payload = {"model": MODEL, "temperature": 0, "max_tokens": 4096,
               "thinking": {"type": "disabled"}, "messages": [
                   {"role": "system", "content": system}, {"role": "user", "content": user},
               ]}
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    request_hash = hashlib.sha256(body).hexdigest()
    cache_path = None if cache_root is None else cache_root / f"{request_hash}.json"
    if cache_path and cache_path.exists():
        cached = json.loads(cache_path.read_text(encoding="utf-8"))
        return cached["parsed"], cached["manifest"]
    request = urllib.request.Request(ENDPOINT, data=body, headers={
        "Authorization": f"Bearer {_load_key(root)}", "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            decoded = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"M3_HTTP_ERROR:{exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"M3_NETWORK_ERROR:{exc.reason}") from exc
    try:
        parsed = _json_content(decoded)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("M3_INVALID_JSON") from exc
    manifest = {"model": decoded.get("model", MODEL), "endpoint": ENDPOINT,
                "request_hash": request_hash,
                "response_hash": hashlib.sha256(json.dumps(decoded, sort_keys=True).encode()).hexdigest(),
                "usage": decoded.get("usage", {})}
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"parsed": parsed, "manifest": manifest}, sort_keys=True), encoding="utf-8")
        os.replace(temporary, cache_path)
    return parsed, manifest
