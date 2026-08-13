"""Canonical F8 plan contracts and immutable safety floors."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from ltm_four_level_f7.contracts import ARGUMENTS, REQUIRED, TOOLS, canonical, digest

REVISION = "f8-runtime/1"
WRITES = frozenset({"fs.create_text", "fs.patch_exact"})
SELECTORS = frozenset({"field", "index", "unique", "join", "template"})
FLOORS = {
    "maximum_steps": 3,
    "maximum_writes": 1,
    "maximum_selector_depth": 8,
    "maximum_materialized_bytes": 65536,
    "maximum_template_segments": 32,
    "maximum_intermediate_items": 256,
}


def validate_plan_request(request: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    required = {"plan_request_revision", "request_id", "tenant_id", "reality_id", "session_id", "purpose", "steps"}
    allowed = required | {"expected_f8_generation"}
    if set(request) - allowed or not required <= set(request) or request["plan_request_revision"] != "f8-plan-request/1":
        raise ValueError("PLAN_REQUEST_INVALID")
    if not all(isinstance(request[key], str) and request[key] for key in required - {"steps"}):
        raise ValueError("PLAN_REQUEST_INVALID")
    steps = request["steps"]
    maximum = min(FLOORS["maximum_steps"], contract["maximum_steps"])
    if not isinstance(steps, list) or not 1 <= len(steps) <= maximum:
        raise ValueError("PLAN_STEP_LIMIT")
    seen: set[str] = set(); writes = 0
    for index, step in enumerate(steps):
        if not isinstance(step, dict) or set(step) != {"step_id", "tool_id", "arguments"}:
            raise ValueError("PLAN_STEP_INVALID")
        step_id, tool, arguments = step["step_id"], step["tool_id"], step["arguments"]
        if not isinstance(step_id, str) or not step_id or step_id in seen or tool not in TOOLS or tool not in contract["permitted_tools"]:
            raise ValueError("PLAN_STEP_INVALID")
        seen.add(step_id)
        if tool in WRITES:
            writes += 1
            if index != len(steps) - 1 or not contract["planned_writes"]:
                raise ValueError("PLAN_WRITE_POSITION")
        if writes > min(FLOORS["maximum_writes"], contract["maximum_writes"]):
            raise ValueError("PLAN_WRITE_LIMIT")
        if not isinstance(arguments, dict) or not REQUIRED[tool] <= set(arguments) or not set(arguments) <= ARGUMENTS[tool]:
            raise ValueError("PLAN_ARGUMENTS_INVALID")
        for expression in arguments.values():
            _validate_expression(expression, seen - {step_id}, contract, 0)
    return deepcopy(request)


def _validate_expression(value: Any, prior: set[str], contract: dict[str, Any], depth: int) -> None:
    if depth > min(FLOORS["maximum_selector_depth"], contract["maximum_selector_depth"]):
        raise ValueError("SELECTOR_DEPTH_LIMIT")
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError("PLAN_ARGUMENT_EXPRESSION_INVALID")
    if "literal" in value:
        _bounded(value["literal"], contract)
        return
    if set(value) != {"binding"} or not isinstance(value["binding"], dict) or set(value["binding"]) != {"step_id", "selector"}:
        raise ValueError("PLAN_ARGUMENT_EXPRESSION_INVALID")
    binding = value["binding"]
    if binding["step_id"] not in prior:
        raise ValueError("PLAN_DEPENDENCY_INVALID")
    _validate_selector(binding["selector"], contract, depth + 1)


def _path(value: Any) -> None:
    if not isinstance(value, list) or len(value) > FLOORS["maximum_selector_depth"] or any(not isinstance(item, (str, int)) or isinstance(item, bool) for item in value):
        raise ValueError("SELECTOR_PATH_INVALID")


def _validate_selector(selector: Any, contract: dict[str, Any], depth: int) -> None:
    if not isinstance(selector, dict) or selector.get("op") not in SELECTORS or selector["op"] not in contract["permitted_selectors"]:
        raise ValueError("SELECTOR_INVALID")
    op = selector["op"]
    allowed = {
        "field": {"op", "path"},
        "index": {"op", "path", "index", "project"},
        "unique": {"op", "path", "where", "project"},
        "join": {"op", "path", "project", "separator"},
        "template": {"op", "segments"},
    }[op]
    if set(selector) - allowed:
        raise ValueError("SELECTOR_INVALID")
    if op != "template":
        _path(selector.get("path", []))
    if "project" in selector:
        _path(selector["project"])
    if op == "index" and (not isinstance(selector.get("index"), int) or isinstance(selector["index"], bool) or selector["index"] < 0):
        raise ValueError("SELECTOR_INDEX_INVALID")
    if op == "unique" and "where" in selector:
        where = selector["where"]
        if not isinstance(where, dict) or set(where) != {"field", "equals"} or not isinstance(where["field"], str):
            raise ValueError("SELECTOR_WHERE_INVALID")
        _bounded(where["equals"], contract)
    if op == "join" and not isinstance(selector.get("separator", ""), str):
        raise ValueError("SELECTOR_JOIN_INVALID")
    if op == "template":
        segments = selector.get("segments")
        if not isinstance(segments, list) or not 1 <= len(segments) <= min(FLOORS["maximum_template_segments"], contract["maximum_template_segments"]):
            raise ValueError("SELECTOR_TEMPLATE_INVALID")
        for segment in segments:
            if not isinstance(segment, dict) or len(segment) != 1:
                raise ValueError("SELECTOR_TEMPLATE_INVALID")
            if "literal" in segment:
                if not isinstance(segment["literal"], str): raise ValueError("SELECTOR_TEMPLATE_INVALID")
            elif "selector" in segment:
                _validate_selector(segment["selector"], contract, depth + 1)
            else:
                raise ValueError("SELECTOR_TEMPLATE_INVALID")


def _bounded(value: Any, contract: dict[str, Any]) -> None:
    try: size = len(canonical(value).encode())
    except (TypeError, ValueError) as exc: raise ValueError("PLAN_LITERAL_INVALID") from exc
    if size > min(FLOORS["maximum_materialized_bytes"], contract["maximum_materialized_bytes"]):
        raise ValueError("PLAN_VALUE_LIMIT")

