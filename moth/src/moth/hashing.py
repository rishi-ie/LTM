"""Canonical, domain-separated identities used by Moth artifacts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass
from typing import Any

import numpy as np


def plain(value: Any) -> Any:
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    if isinstance(value, bytes):
        return {"sha256": hashlib.sha256(value).hexdigest(), "length": len(value)}
    if isinstance(value, np.ndarray):
        return value.tolist()
    return value


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def digest(value: Any, domain: str = "moth/artifact/1") -> str:
    payload = value if isinstance(value, bytes) else canonical_bytes(value)
    return hashlib.sha256(domain.encode("ascii") + b"\x00" + payload).hexdigest()


def content_sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def seal(payload: dict[str, Any], identity: str, domain: str) -> dict[str, Any]:
    result = dict(payload)
    result.pop(identity, None)
    result[identity] = digest(result, domain)
    return result


def verify_seal(payload: dict[str, Any], identity: str, domain: str) -> None:
    expected = payload.get(identity)
    if not isinstance(expected, str):
        raise TypeError(f"{identity.upper()}_MISSING")
    unsigned = dict(payload)
    unsigned.pop(identity, None)
    if digest(unsigned, domain) != expected:
        raise ValueError(f"{identity.upper()}_MISMATCH")
