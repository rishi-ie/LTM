"""Closed deterministic selectors over verified F7 receipts."""

from __future__ import annotations

from typing import Any

from ltm_four_level_f7.contracts import canonical


def select(source: dict[str, Any], selector: dict[str, Any], contract: dict[str, Any]) -> Any:
    op = selector["op"]
    if op == "template":
        parts = []
        for segment in selector["segments"]:
            value = segment.get("literal") if "literal" in segment else select(source, segment["selector"], contract)
            if not isinstance(value, (str, int, float)) or isinstance(value, bool): raise ValueError("SELECTOR_TEMPLATE_TYPE")
            parts.append(str(value))
        return _bounded("".join(parts), contract)
    value = _walk(source, selector.get("path", []))
    if op == "field": return _bounded(value, contract)
    if not isinstance(value, list) or len(value) > contract["maximum_intermediate_items"]: raise ValueError("SELECTOR_COLLECTION_INVALID")
    if op == "index":
        index = selector["index"]
        if index >= len(value): raise ValueError("SELECTOR_INDEX_MISSING")
        return _bounded(_walk(value[index], selector.get("project", [])), contract)
    if op == "unique":
        rows = value
        if "where" in selector:
            rows = [row for row in rows if isinstance(row, dict) and row.get(selector["where"]["field"]) == selector["where"]["equals"]]
        if len(rows) != 1: raise ValueError("SELECTOR_UNIQUE_REQUIRED")
        return _bounded(_walk(rows[0], selector.get("project", [])), contract)
    if op == "join":
        rows = [_walk(row, selector.get("project", [])) for row in value]
        if any(not isinstance(row, (str, int, float)) or isinstance(row, bool) for row in rows): raise ValueError("SELECTOR_JOIN_TYPE")
        return _bounded(selector.get("separator", "").join(map(str, rows)), contract)
    raise ValueError("SELECTOR_INVALID")


def resolve(expression: dict[str, Any], receipts: dict[str, dict[str, Any]], contract: dict[str, Any]) -> Any:
    if "literal" in expression: return expression["literal"]
    binding = expression["binding"]; receipt = receipts.get(binding["step_id"])
    if not receipt or receipt.get("status") != "succeeded": raise ValueError("PLAN_DEPENDENCY_UNVERIFIED")
    source = {"output": receipt["output"], "resource_usage": receipt["resource_usage"], "file_hash_before": receipt["file_hash_before"], "file_hash_after": receipt["file_hash_after"]}
    return select(source, binding["selector"], contract)


def _walk(value: Any, path: list[Any]) -> Any:
    for item in path:
        if isinstance(item, int) and not isinstance(item, bool):
            if not isinstance(value, list) or item < 0 or item >= len(value): raise ValueError("SELECTOR_PATH_MISSING")
            value = value[item]
        else:
            if not isinstance(value, dict) or item not in value: raise ValueError("SELECTOR_PATH_MISSING")
            value = value[item]
    return value


def _bounded(value: Any, contract: dict[str, Any]) -> Any:
    if len(canonical(value).encode()) > contract["maximum_materialized_bytes"]: raise ValueError("SELECTOR_VALUE_LIMIT")
    return value

