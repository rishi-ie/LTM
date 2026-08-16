"""Canonical F7 contracts and immutable safety floors."""

from __future__ import annotations

import hashlib
import json
from typing import Any

REVISION = "f7-runtime/1"
TOOLS = ("fs.list", "fs.read_text", "fs.search_text", "calc.decimal", "fs.create_text", "fs.patch_exact")
RISKS = {"fs.list": "read", "fs.read_text": "read", "fs.search_text": "read", "calc.decimal": "compute", "fs.create_text": "write", "fs.patch_exact": "write"}
ARGUMENTS = {
    "fs.list": frozenset({"path"}),
    "fs.read_text": frozenset({"path", "offset", "maximum_bytes"}),
    "fs.search_text": frozenset({"path", "query", "suffixes"}),
    "calc.decimal": frozenset({"expression"}),
    "fs.create_text": frozenset({"path", "content"}),
    "fs.patch_exact": frozenset({"path", "old_text", "new_text"}),
}
REQUIRED = {
    "fs.list": frozenset({"path"}),
    "fs.read_text": frozenset({"path"}),
    "fs.search_text": frozenset({"path", "query"}),
    "calc.decimal": frozenset({"expression"}),
    "fs.create_text": frozenset({"path", "content"}),
    "fs.patch_exact": frozenset({"path", "old_text", "new_text"}),
}
FLOORS = {
    "maximum_actions_per_plan": 1,
    "maximum_path_codepoints": 512,
    "maximum_read_bytes": 65536,
    "maximum_write_bytes": 65536,
    "maximum_list_entries": 256,
    "maximum_search_files": 256,
    "maximum_search_bytes": 4194304,
    "maximum_matches": 256,
    "maximum_calculation_nodes": 64,
    "maximum_decimal_digits": 128,
}


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def validate_request(request: dict[str, Any]) -> None:
    required = {"action_request_revision", "request_id", "tenant_id", "reality_id", "session_id", "tool_id", "arguments"}
    allowed = required | {"expected_f7_generation"}
    if set(request) - allowed or not required <= set(request) or request["action_request_revision"] != "f7-action-request/1":
        raise ValueError("ACTION_REQUEST_INVALID")
    if not all(isinstance(request[key], str) and request[key] for key in required - {"arguments"}):
        raise ValueError("ACTION_REQUEST_INVALID")
    tool = request["tool_id"]
    if tool not in TOOLS or not isinstance(request["arguments"], dict):
        raise ValueError("TOOL_UNKNOWN")
    keys = set(request["arguments"])
    if not REQUIRED[tool] <= keys or not keys <= ARGUMENTS[tool]:
        raise ValueError("TOOL_ARGUMENTS_INVALID")
