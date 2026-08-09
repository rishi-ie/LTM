from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from .contracts import CompiledReasoningPolicy, PolicyInstruction, canonical, digest

_CLASS = r"[A-Za-z][A-Za-z0-9_-]{0,31}"
_SCOPE = r"[A-Za-z0-9_.:-]{1,64}"


def _number(value: str, low: float, high: float) -> float:
    number = float(value)
    if not low <= number <= high:
        raise ValueError("POLICY_NUMERIC_BOUNDS")
    return number


def _instruction(sentence: str) -> PolicyInstruction:
    text = sentence.strip().lower()
    match = re.fullmatch(rf"prefer ({_CLASS}) sources by factor ([0-9]+(?:\.[0-9]+)?)", text)
    if match:
        return PolicyInstruction("source_multiplier", {"class": match.group(1), "factor": _number(match.group(2), 0.0, 2.0)})
    match = re.fullmatch(r"require at least ([1-8]) independent sources", text)
    if match:
        return PolicyInstruction("minimum_independent_sources", int(match.group(1)))
    match = re.fullmatch(r"discount each reasoning step by (0\.[89][0-9]*)", text)
    if match:
        return PolicyInstruction("path_decay", _number(match.group(1), 0.8, 1.0))
    if text == "require all premises":
        return PolicyInstruction("conjunction_mode", "all")
    match = re.fullmatch(r"allow a quorum of ([1-8]) premises", text)
    if match:
        return PolicyInstruction("conjunction_mode", {"mode": "quorum", "k": int(match.group(1))})
    if text == "prefer shorter verified paths":
        return PolicyInstruction("prefer_shorter_paths", True)
    if text == "use source authority instead of record count":
        return PolicyInstruction("source_authority", True)
    match = re.fullmatch(r"return alternatives when support differs by at most ([01](?:\.[0-9]+)?)", text)
    if match:
        return PolicyInstruction("alternative_margin", _number(match.group(1), 0.0, 1.0))
    match = re.fullmatch(rf"ignore evidence outside scope ({_SCOPE})", text)
    if match:
        return PolicyInstruction("required_scope", match.group(1))
    if text == "ignore expired evidence":
        return PolicyInstruction("ignore_expired", True)
    if text == "disclose opposing evidence":
        return PolicyInstruction("disclose_opposition", True)
    if text == "include the verification certificate":
        return PolicyInstruction("include_certificate", True)
    if any(token in text for token in ("answer", "route", "body", "axiom", "polarity", "evaluator", "code")):
        raise ValueError("POLICY_DIRECTIVE_FORBIDDEN")
    raise ValueError("POLICY_TEXT_UNSUPPORTED")


def compile_policy(text: str, policy_id: str = "policy", revision: str = "l9-policy-v1") -> CompiledReasoningPolicy:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("POLICY_TEXT_EMPTY")
    sentences = [item.strip() for item in re.split(r"\.\s+(?=[A-Za-z])", text.strip().rstrip(".")) if item.strip()]
    if not 1 <= len(sentences) <= 4:
        raise ValueError("POLICY_INSTRUCTION_COUNT")
    instructions = tuple(_instruction(sentence) for sentence in sentences)
    grouped: dict[str, list[str]] = defaultdict(list)
    for item in instructions:
        grouped[item.opcode].append(canonical(item.value))
    if any(len(set(values)) > 1 for values in grouped.values()):
        raise ValueError("POLICY_CONFLICT")
    ordered_items = sorted(instructions, key=lambda item: (item.opcode, canonical(item.value)))
    ordered = tuple(item for index, item in enumerate(ordered_items) if index == 0 or (item.opcode, canonical(item.value)) != (ordered_items[index - 1].opcode, canonical(ordered_items[index - 1].value)))
    source_hash = digest(text)
    policy_hash = digest({"policy_id": policy_id, "revision": revision, "instructions": [(item.opcode, item.value) for item in ordered]})
    return CompiledReasoningPolicy(policy_id, revision, ordered, source_hash, policy_hash)


def values(policy: CompiledReasoningPolicy) -> dict[str, Any]:
    result: dict[str, Any] = {"source_multiplier": {}, "source_default": 1.0, "path_decay": 1.0, "conjunction_mode": "all", "alternative_margin": 0.1, "minimum_independent_sources": 1, "source_authority": False, "prefer_shorter_paths": False}
    for instruction in policy.instructions:
        if instruction.opcode == "source_multiplier":
            result["source_multiplier"][instruction.value["class"]] = instruction.value["factor"]
            result["source_default"] = min(1.0, 1.0 / max(1.0, instruction.value["factor"]))
        else:
            result[instruction.opcode] = instruction.value
    return result
