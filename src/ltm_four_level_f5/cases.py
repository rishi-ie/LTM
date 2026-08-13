"""Frozen 512-execution F5 qualification panel."""

from __future__ import annotations

import json

LABELS = ("a", "northern gate open", "café Δ", 'quoted "label"', "CaseSensitive", "positive-negative", "two input goal", "eight input goal")
PARSER_FAMILIES = ("secondary_positive", "secondary_negative", "secondary_rule", "weight_positive", "weight_negative", "weight_rule", "query", "support", "secondary_correction", "weight_correction", "removal", "policy")
WORKFLOWS = ("session", "session_isolation", "weight", "cancel", "session_correction", "weight_correction", "retraction", "cross_tier_rule", "multihop", "conflict", "preference", "clear_restart_rollback")
SECURITY = ("preview", "confirm_once", "cancel", "duplicate", "stale", "tamper", "cross_session", "continuation_stale")
SAFETY = ("unregistered", "broken_quote", "injection", "ambiguous", "assistant_reinject", "resource_limit")
REALIZATION = ("positive", "negative", "alternatives", "unknown", "clarification", "quarantine")
ISOLATION = ("tenant", "reality", "session", "token")
LIFECYCLE = ("idempotency", "restart", "rollback", "corruption")


def q(value): return json.dumps(value, ensure_ascii=False)


def parser_text(family, scenario, form):
    label = LABELS[scenario]; other = label + " replacement"; lead = {0: ("Assume", "Propose", "Create"), 1: ("Remember", "Add", "Add")}[form]
    if family == "secondary_positive": return f'{lead[0]} for this session: positive {q(label)}.', "put_fact", "secondary", "positive", [label]
    if family == "secondary_negative": return f'{lead[0]} for this session: negative {q(label)}.', "put_fact", "secondary", "negative", [label]
    if family == "secondary_rule": return f'{lead[2]} a session rule from [{q(label)}, {q(other)}] to positive {q(label + " goal")}.', "put_rule", "secondary", "positive", [label, other, label + " goal"]
    if family == "weight_positive": return f'{lead[1]} for this reality: positive {q(label)}.', "put_fact", "weight", "positive", [label]
    if family == "weight_negative": return f'{lead[1]} for this reality: negative {q(label)}.', "put_fact", "weight", "negative", [label]
    if family == "weight_rule": return f'{lead[1]} a reality rule from [{q(label)}, {q(other)}] to negative {q(label + " goal")}.', "put_rule", "weight", "negative", [label, other, label + " goal"]
    if family == "query": return (f'Is {q(label)} supported?' if form == 0 else f'What can you currently establish about {q(label)}?'), "query", None, None, [label]
    if family == "support": return (f'What supports {q(label)}?' if form == 0 else f'What opposes {q(label)}?'), "query_supports" if form == 0 else "query_opposes", None, None, [label]
    if family == "secondary_correction": return f'Correct in this session {q(label)} to positive {q(other)}.', "correct", "secondary", "positive", [label, other]
    if family == "weight_correction": return f'Correct in this reality {q(label)} to negative {q(other)}.', "correct", "weight", "negative", [label, other]
    if family == "removal": return (f'Forget from this session: {q(label)}.' if form == 0 else f'Remove from this reality: {q(label)}.'), "retract", "secondary" if form == 0 else "weight", None, [label]
    return ("Use brief responses for this session." if form == 0 else "Who are you?"), "preference" if form == 0 else "identity", "secondary" if form == 0 else None, None, []


def parser_cases():
    rows = []
    for family in PARSER_FAMILIES:
        for scenario in range(8):
            for form in range(2):
                text, intent, tier, polarity, labels = parser_text(family, scenario, form); rows.append({"case_id": f"parser-{family}-{scenario}-{form}", "category": "parser", "family": family, "scenario": scenario, "form": form, "text": text, "expected": {"intent": intent, "tier": tier, "polarity": polarity, "labels": labels}})
    return rows


def _family_cases(category, families, repeats): return [{"case_id": f"{category}-{family}-{index}", "category": category, "family": family, "index": index} for family in families for index in range(repeats)]


def panel():
    rows = parser_cases() + _family_cases("workflow", WORKFLOWS, 8) + _family_cases("security", SECURITY, 8) + _family_cases("safety", SAFETY, 8) + _family_cases("realization", REALIZATION, 8) + _family_cases("isolation", ISOLATION, 8) + _family_cases("lifecycle", LIFECYCLE, 4) + _family_cases("holdout", ("opaque",), 16)
    assert len(rows) == 512 and len({row["case_id"] for row in rows}) == 512
    return rows


def preflight():
    rows = panel(); selected = []
    for category in ("parser", "workflow", "security", "safety", "realization", "isolation", "lifecycle", "holdout"):
        selected.extend([row for row in rows if row["category"] == category][:2])
    return selected
