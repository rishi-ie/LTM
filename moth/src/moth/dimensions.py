"""Dimension-program loading, validation and construction matching."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .hashing import seal, verify_seal

PLACEHOLDER = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")


def load_dimension(path: str | Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if "dimension_sha256" not in value:
        value = seal_dimension(value)
    validate_dimension(value)
    return value


def seal_dimension(value: dict[str, Any]) -> dict[str, Any]:
    unsigned = dict(value)
    unsigned.pop("dimension_sha256", None)
    sealed = seal(unsigned, "dimension_sha256", "moth/dimension/1")
    validate_dimension(sealed)
    return sealed


def validate_dimension(value: dict[str, Any]) -> None:
    if not isinstance(value, dict):
        raise TypeError("DIMENSION_SCHEMA_INVALID")
    verify_seal(value, "dimension_sha256", "moth/dimension/1")
    if value.get("schema") != "moth-dimension/1" or not value.get("dimension_id"):
        raise ValueError("DIMENSION_SCHEMA_INVALID")
    types = set(value.get("types", ()))
    params = value.get("parameters", {})
    if any(item not in types for item in params.values()):
        raise ValueError("DIMENSION_PARAMETER_TYPE_INVALID")
    predicates = value.get("predicates", [])
    signatures: dict[str, tuple[str, ...]] = {}
    for predicate in predicates:
        name = predicate.get("predicate")
        signature = tuple(predicate.get("parameters", ()))
        if not name or any(item not in types for item in signature):
            raise ValueError("PREDICATE_SIGNATURE_INVALID")
        signatures[name] = signature
        declared = set(predicate.get("slots", {}))
        for construction in predicate.get("constructions", []):
            if set(PLACEHOLDER.findall(construction)) != declared:
                raise ValueError("PREDICATE_CONSTRUCTION_SLOT_INVALID")
    for left, right in value.get("incompatibilities", []):
        if left not in signatures or right not in signatures or signatures[left] != signatures[right]:
            raise ValueError("INCOMPATIBILITY_SIGNATURE_INVALID")
    weights = value.get("decision_weights", {})
    if set(weights) != {"approve", "request_changes", "reject", "unknown"}:
        raise ValueError("DECISION_WEIGHTS_INVALID")
    if any(not math.isfinite(float(item)) or not 0 <= float(item) <= 1 for item in weights.values()):
        raise ValueError("DECISION_WEIGHTS_INVALID")
    for question in value.get("questions", []):
        slots = set(question.get("slots", {}))
        if any(set(PLACEHOLDER.findall(item)) != slots for item in question.get("constructions", [])):
            raise ValueError("QUESTION_CONSTRUCTION_SLOT_INVALID")


def _slot_pattern(object_type: str) -> str:
    prefixes = {
        "change": r"Change\s+[A-Z][A-Za-z0-9_-]*",
        "requirement": r"Requirement\s+[A-Z0-9][A-Za-z0-9_-]*",
        "test": r"Test\s+[A-Z0-9][A-Za-z0-9_-]*",
        "risk": r"Risk\s+[A-Z0-9][A-Za-z0-9_-]*",
        "invariant": r"Invariant\s+[A-Z0-9][A-Za-z0-9_-]*",
        "dependency": r"Dependency\s+[A-Z0-9][A-Za-z0-9_-]*",
        "property": r"Property\s+[A-Z0-9][A-Za-z0-9_-]*",
        "claim": r"Claim\s+[A-Z0-9][A-Za-z0-9_-]*",
        "evidence": r"Evidence\s+[A-Z0-9][A-Za-z0-9_-]*",
    }
    return prefixes.get(object_type, r"[A-Z][A-Za-z0-9_-]*(?:\s+[A-Z][A-Za-z0-9_-]*){0,2}")


def construction_regex(template: str, slots: dict[str, str]) -> re.Pattern[str]:
    cursor = 0
    parts = [r"^\s*"]
    for match in PLACEHOLDER.finditer(template):
        parts.append(re.escape(template[cursor : match.start()]))
        name = match.group(1)
        parts.append(f"(?P<{name}>{_slot_pattern(slots[name])})")
        cursor = match.end()
    parts.append(re.escape(template[cursor:]))
    parts.append(r"\s*$")
    return re.compile("".join(parts), re.IGNORECASE)


def dimension_summary(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "dimension_id": value["dimension_id"],
        "revision": value["revision"],
        "hash": value["dimension_sha256"],
        "parameters": value["parameters"],
        "predicates": [item["predicate"] for item in value["predicates"]],
        "incompatibilities": value.get("incompatibilities", []),
        "decision_weights": value["decision_weights"],
    }
