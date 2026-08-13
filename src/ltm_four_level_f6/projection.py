"""Exact F6 action to public F5 command projection."""

from __future__ import annotations

import json
import re

from ltm_r2.codec import digest

from .candidates import proposition_id


def _label(prop_id: str) -> str: return "f6:" + prop_id


def project(action, source: str, turn: dict, occurrences: dict, candidates: list[dict], resolution: tuple[str, tuple[str, ...], float]) -> dict:
    span_text = action.spans[0].text(source) if action.spans else ""; state, ids, margin = resolution; target = occurrences[ids[0]] if state == "existing" and len(ids) == 1 else None
    frame = "rule" if action.operation == "put_rule" else "state"; prop = target["proposition_id"] if target and action.operation in {"query", "retract"} else proposition_id(turn["tenant_id"], turn["reality_id"], frame, (("claim", span_text.casefold()),)) if span_text else None
    label = _label(prop) if prop else None; command = None
    if action.operation == "put_fact": command = f'{"Propose for this reality" if action.scope == "weight" else "Assume for this session"}: {action.polarity} {json.dumps(label)}.'
    elif action.operation == "put_rule" and len(action.spans) == 2:
        premise = action.spans[0].text(source); outcome = action.spans[1].text(source); p_state, p_ids, _ = __import__("ltm_four_level_f6.references", fromlist=["resolve"]).resolve(premise, candidates)
        input_prop = occurrences[p_ids[0]]["proposition_id"] if p_state == "existing" and len(p_ids) == 1 else proposition_id(turn["tenant_id"], turn["reality_id"], "state", (("claim", premise.casefold()),))
        prop = proposition_id(turn["tenant_id"], turn["reality_id"], "state", (("claim", outcome.casefold()),)); label = _label(prop)
        command = f'{"Propose a reality rule" if action.scope == "weight" else "Create a session rule"} from [{json.dumps(_label(input_prop))}] to {action.polarity} {json.dumps(label)}.'
    elif action.operation == "query": command = f'Is {json.dumps(label)} supported?'
    elif action.operation == "correct" and target and len(action.spans) == 2:
        new_text = action.spans[1].text(source); prop = proposition_id(turn["tenant_id"], turn["reality_id"], "state", (("claim", new_text.casefold()),)); label = _label(prop)
        command = f'Correct in this {"reality" if target["tier"] == "weight" else "session"} {json.dumps(_label(target["proposition_id"]))} to {action.polarity} {json.dumps(label)}.'
    elif action.operation == "retract" and target: command = f'{"Remove from this reality" if target["tier"] == "weight" else "Forget from this session"}: {json.dumps(_label(target["proposition_id"]))}.'
    elif action.operation == "clear": command = "Clear this session."
    elif action.operation == "identity": command = "Who are you?"
    elif action.operation == "capabilities": command = "What can you do?"
    elif action.operation == "reality": command = "Which reality is active?"
    elif action.operation == "preference": command = "Use evidence responses for this session." if "evidence" in source.casefold() or "detail" in source.casefold() else "Use brief responses for this session."
    elif action.operation in {"confirm", "cancel"}: command = action.operation
    certificate = {"projection_revision": "f6-to-f5/1", "action_id": action.action_id, "source_spans": [{"start": span.start, "end": span.end, "role": span.role} for span in action.spans], "proposition_id": prop, "resolved_occurrence_ids": list(ids), "generated_f5_turn": command, "reference_margin": margin}; certificate["projection_hash"] = digest(certificate)
    return {"command": command, "certificate": certificate, "display_label": span_text, "proposition_id": prop, "target": target}
