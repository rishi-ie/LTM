"""Bounded signed fixed-point solver and independent replay hook."""

from __future__ import annotations

from .contracts import Unit, digest


def _weight(unit: Unit, root: dict) -> float:
    return unit.authority * root[f"{unit.tier}_weight"] * root["source_multiplier"]


def solve(units: list[Unit], target: str, root: dict) -> dict:
    facts = [unit for unit in units if unit.kind == "fact"]
    rules = [unit for unit in units if unit.kind == "rule" and unit.payload.get("operator") in root["active_operators"]]
    keys = {str(unit.payload.get("key")) for unit in facts}
    for rule in rules:
        keys.update(map(str, rule.payload.get("inputs", []))); keys.add(str(rule.payload.get("outcome", "")))
    if not target or target not in keys:
        return {"disposition": "unknown", "reason": "TARGET_UNSUPPORTED", "states": {}, "trace": (), "support": (), "opposition": (), "tension": 0.0}
    states = {(key, polarity): 0.0 for key in keys for polarity in (-1, 1)}
    support: dict[tuple[str, int], set[str]] = {key: set() for key in states}
    for fact in facts:
        key = str(fact.payload["key"]); signed = (key, fact.polarity)
        states[signed] = max(states[signed], _weight(fact, root)); support[signed].add(fact.unit_id)
    trace = []
    for depth in range(int(root["maximum_sweeps"])):
        next_state = dict(states)
        for rule in rules:
            inputs = [(str(key), int(rule.payload.get("input_polarities", {}).get(str(key), 1))) for key in rule.payload.get("inputs", [])]
            if not inputs: continue
            values = [states.get(item, 0.0) for item in inputs]
            base = max(values) if rule.payload["operator"] == "if_any_then" or root["conjunction_mode"] == "quorum" else min(values)
            outcome = (str(rule.payload["outcome"]), rule.polarity)
            score = min(1.0, base * _weight(rule, root) * (root["path_decay"] ** (depth + 1)))
            if score > next_state.get(outcome, 0.0):
                next_state[outcome] = score; support[outcome].add(rule.unit_id)
        delta = max((abs(next_state[key] - states[key]) for key in states), default=0.0)
        states = next_state; trace.append(digest((depth, sorted(states.items()))))
        if delta < 1e-12: break
    positive, negative = states[(target, 1)], states[(target, -1)]
    threshold, margin = root["candidate_threshold"], root["alternative_margin"]
    tension = min(positive, negative)
    if max(positive, negative) < threshold:
        disposition, selected, reason = "unknown", None, "INSUFFICIENT_SUPPORT"
    elif abs(positive - negative) <= margin:
        disposition, selected, reason = "alternatives", None, "CONFLICT_WITHIN_MARGIN"
    else:
        disposition, selected, reason = "candidate", 1 if positive > negative else -1, "VERIFIED"
    return {"disposition": disposition, "reason": reason, "selected": selected, "states": states, "trace": tuple(trace),
            "support": tuple(sorted(support.get((target, selected or 1), set()))), "opposition": tuple(sorted(support.get((target, -(selected or 1)), set()))), "tension": tension}


def verify(units: list[Unit], target: str, root: dict, result: dict) -> bool:
    expected = solve(units, target, root)
    return digest(expected) == digest(result)
