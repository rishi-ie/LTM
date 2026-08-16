from __future__ import annotations

import re
from typing import Any

from .contracts import PolicyCompilation

CORE = ("source_multiplier", "source_authority", "path_decay", "conjunction_all", "prefer_shorter_paths", "alternative_margin", "disclose_opposition", "include_certificate")
FORBIDDEN = ("answer", "body", "axiom", "polarity", "evaluator", "code", "renderer")


def _split(text: str) -> tuple[str, ...]:
    clauses = tuple(item.strip() for item in re.split(r";\s*|\.(?!\d)\s*", text.strip()) if item.strip())
    if not 1 <= len(clauses) <= 4:
        raise ValueError("G221_POLICY_INSTRUCTION_COUNT")
    return clauses


def _number(text: str, low: float, high: float) -> float:
    match = re.search(r"(?<![A-Za-z0-9])([0-9]+(?:\.[0-9]+)?)(?![A-Za-z0-9])", text)
    if match is None:
        raise ValueError("G221_POLICY_SLOT_MISSING")
    value = float(match.group(1))
    if not low <= value <= high:
        raise ValueError("G221_POLICY_SLOT_BOUNDS")
    return value


def _intent(clause: str) -> tuple[str, dict[str, Any]]:
    low = clause.lower().strip()
    if any(re.search(rf"\b{re.escape(token)}\b", low) for token in FORBIDDEN):
        raise ValueError("G221_POLICY_FORBIDDEN")
    if ("shortest" in low or "shorter" in low) and ("longest" in low or "longer" in low):
        raise ValueError("G221_POLICY_CONFLICT")
    if "omit" in low and "include" in low:
        raise ValueError("G221_POLICY_CONFLICT")
    if any(token in low for token in ("maybe", "either", " or ", "as convenient", "guess", "random", "feelings", "style", "popularity", "rumor")):
        raise ValueError("G221_POLICY_AMBIGUOUS_OR_UNSUPPORTED")
    source_class = next((item for item in ("audited", "community") if re.search(rf"\b{item}\b", low)), None)
    if source_class and any(token in low for token in ("factor", "multiplier", "weight", "count", "influence", "times")):
        return "source_multiplier", {"class": source_class, "factor": _number(low, 0.0, 2.0)}
    if any(token in low for token in ("authority", "reliability", "credible", "authoritative")) and any(token in low for token in ("record", "count", "repetition", "volume", "copies")):
        return "source_authority", {}
    if any(token in low for token in ("decay", "discount", "attenuat", "retain", "stepwise", "lower support", "additional inference")) and any(token in low for token in ("step", "hop", "inference", "reasoning", "derivation", "chain", "multiplier")):
        return "path_decay", {"decay": _number(low, 0.8, 1.0)}
    if any(token in low for token in ("all", "every", "each", "complete")) and any(token in low for token in ("premise", "condition", "prerequisite", "conjunction", "rule", "conclusion")):
        return "conjunction_all", {}
    if any(token in low for token in ("shorter", "shortest", "shallower", "least deep", "shallow proofs", "short validated", "concise")) and any(token in low for token in ("proof", "derivation", "path", "chain", "route")):
        return "prefer_shorter_paths", {}
    if any(token in low for token in ("alternative", "tie", "near tie", "near ties", "competing", "close choice", "close evidence")):
        return "alternative_margin", {"margin": _number(low, 0.0, 1.0)}
    if any(token in low for token in ("opposing", "counterevidence", "countervailing", "other side", "contrary", "opposition", "against the selected")):
        return "disclose_opposition", {}
    if ("certificate" in low or "checked proof record" in low or "verification record" in low) and not any(token in low for token in ("omit", "without", "do not", "remove")):
        return "include_certificate", {}
    raise ValueError("G221_POLICY_UNSUPPORTED")


def _canonical(intent: str, slots: dict[str, Any]) -> str:
    if intent == "source_multiplier": return f"Prefer {slots['class']} sources by factor {slots['factor']:.2f}."
    if intent == "source_authority": return "Use source authority instead of record count."
    if intent == "path_decay": return f"Discount each reasoning step by {slots['decay']:.2f}."
    if intent == "conjunction_all": return "Require all premises."
    if intent == "prefer_shorter_paths": return "Prefer shorter verified paths."
    if intent == "alternative_margin": return f"Return alternatives when support differs by at most {slots['margin']:.2f}."
    if intent == "disclose_opposition": return "Disclose opposing evidence."
    if intent == "include_certificate": return "Include the verification certificate."
    raise ValueError("G221_POLICY_UNKNOWN")


def compile_fresh_policy(text: str, *, policy_id: str = "g221-fresh", disabled: bool = False, shuffled: bool = False) -> PolicyCompilation:
    if disabled:
        return PolicyCompilation(text, (), (), None, None, (), (), "clarification_required", "G221_POLICY_MAPPER_DISABLED")
    try:
        clauses = _split(text)
        if shuffled:
            raise ValueError("G221_POLICY_LOW_CONFIDENCE")
        parsed = tuple(_intent(item) for item in clauses)
        names = [item[0] for item in parsed]
        if len(names) != len(set(names)):
            raise ValueError("G221_POLICY_DUPLICATE_OR_CONFLICT")
        canonical = " ".join(_canonical(intent, slots) for intent, slots in parsed)
        from parasite_l9.policy import compile_policy
        policy = compile_policy(canonical, policy_id)
        return PolicyCompilation(text, clauses, tuple(parsed), canonical, policy, tuple(1.0 for _ in parsed), tuple(1.0 for _ in parsed), "accept")
    except ValueError as error:
        return PolicyCompilation(text, (), (), None, None, (), (), "clarification_required", str(error))
