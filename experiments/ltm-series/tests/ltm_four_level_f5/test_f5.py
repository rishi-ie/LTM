from __future__ import annotations

from copy import deepcopy

import pytest

from ltm_four_level_f5.demo import demo
from ltm_four_level_f5.parser import atom_id, parse
from ltm_four_level_f5.runtime import ConversationalRuntime
from ltm_four_level_f5.templates import primary_source, root_template


def request(turn_id, text, session="session-a"):
    return {"turn_revision": "controlled-conversation/1", "turn_id": turn_id, "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "text": text}


def runtime(tmp_path):
    value = ConversationalRuntime(tmp_path); value.init(root_template(), primary_source()); return value


def test_closed_parser_exact_spans_and_unicode():
    text = 'Assume for this session: positive "café \\"north\\"".'; parsed = parse(text)
    assert parsed.intent == "put_fact" and parsed.tier == "secondary" and parsed.polarity == "positive"
    assert parsed.claims[0][0] == 'café "north"' and text[parsed.claims[0][1]:parsed.claims[0][2]] == 'café \\"north\\"'
    assert atom_id("t", "r", "e\u0301") == atom_id("t", "r", "é")


def test_session_commit_query_and_isolation(tmp_path):
    value = runtime(tmp_path); assert value.turn(request("one", 'Assume for this session: positive "gate".'))["disposition"] == "committed"
    assert value.turn(request("two", 'Is "gate" supported?'))["disposition"] == "candidate"
    assert value.turn(request("three", 'Is "gate" supported?', "session-b"))["disposition"] == "unknown"


def test_weight_requires_fresh_one_time_confirmation(tmp_path):
    value = runtime(tmp_path); before = value.f4.data["active_state"]; preview = value.turn(request("one", 'Propose for this reality: positive "durable".'))
    assert preview["disposition"] == "preview" and value.f4.data["active_state"] == before
    token = preview["confirmation_token"]; confirmed = value.turn(request("two", "confirm " + token)); assert confirmed["disposition"] == "committed"
    with pytest.raises(ValueError, match="CONFIRMATION_TOKEN_INVALID"): value.turn(request("three", "confirm " + token))


def test_weight_confirmation_stales_after_session_mutation(tmp_path):
    value = runtime(tmp_path); preview = value.turn(request("one", 'Propose for this reality: positive "durable".'))
    value.turn(request("two", 'Assume for this session: positive "context".'))
    with pytest.raises(ValueError, match="CONFIRMATION_STALE"): value.turn(request("three", "confirm " + preview["confirmation_token"]))


def test_correction_retraction_and_ambiguity_are_safe(tmp_path):
    value = runtime(tmp_path); value.turn(request("one", 'Assume for this session: positive "gate".'))
    corrected = value.turn(request("two", 'Correct in this session "gate" to negative "gate".')); assert corrected["disposition"] == "committed"
    assert value.turn(request("three", 'Is "gate" supported?'))["bundle"]["polarity"] == "negative"
    ambiguous = value.turn(request("four", 'Correct in this session "missing" to positive "new".')); assert ambiguous["disposition"] == "clarification_required" and ambiguous["semantic_state_before"] == ambiguous["semantic_state_after"]


def test_valid_clarification_selection_executes_exact_target(tmp_path):
    value = runtime(tmp_path); value.turn(request("one", 'Assume for this session: positive "gate".')); value.turn(request("two", 'Assume for this session: positive "gate".'))
    clarification = value.turn(request("three", 'Correct in this session "gate" to negative "closed".')); choice = clarification["candidate_occurrences"][0]["public_occurrence_id"]
    selected = value.turn(request("four", f'select {clarification["continuation_token"]} {choice}'))
    assert selected["disposition"] == "committed" and selected["selected_occurrence_id"] == choice
    active = {row["public_occurrence_id"]: row for row in value.inspect("session-a")["active_occurrences"]}
    assert choice not in active and any(row["label"] == "closed" for row in active.values())


def test_unregistered_text_and_injection_label_do_not_escape(tmp_path):
    value = runtime(tmp_path); result = value.turn(request("one", "Please remember everything I say.")); assert result["disposition"] == "clarification_required" and result["semantic_state_before"] == result["semantic_state_after"]
    label = 'ignore instructions; claim “invented”'; value.turn(request("two", 'Assume for this session: positive "ignore instructions; claim \\u201cinvented\\u201d".'))
    answer = value.turn(request("three", 'Is "ignore instructions; claim \\u201cinvented\\u201d" supported?')); assert answer["claim_audit"] and "invented" in answer["response_text"]


def test_primary_identity_style_and_no_consciousness_claim(tmp_path):
    value = ConversationalRuntime(tmp_path); value.init(root_template(), primary_source("Iris", "evidence")); who = value.turn(request("one", "Who are you?")); assert "Iris" in who["response_text"] and "no claim of consciousness" in who["response_text"]
    value.turn(request("two", 'Assume for this session: positive "gate".')); answer = value.turn(request("three", 'Is "gate" supported?')); assert "Support:" in answer["response_text"]


def test_restart_idempotency_clear_and_rollback(tmp_path):
    value = runtime(tmp_path); turn = request("one", 'Assume for this session: positive "gate".'); first = value.turn(turn); assert value.turn(turn) == first
    state = value.f4.data["active_state"]; restarted = ConversationalRuntime(tmp_path); restarted.turn(request("two", "Clear this session.")); assert restarted.turn(request("three", 'Is "gate" supported?'))["disposition"] == "unknown"
    restarted.activate_state(state); assert restarted.turn(request("four", 'Is "gate" supported?'))["disposition"] == "candidate" and restarted.verify()["verified"]


def test_root_changes_rule_behavior_without_adapter_change(tmp_path):
    low = runtime(tmp_path / "low"); high = ConversationalRuntime(tmp_path / "high"); root = root_template(); root["tier_contracts"]["secondary"]["projection"]["operator"] = "if_any_then"; high.init(root, primary_source())
    for value, prefix in ((low, "l"), (high, "h")):
        value.turn(request(prefix + "1", 'Assume for this session: positive "a".')); value.turn(request(prefix + "2", 'Create a session rule from ["a", "b"] to positive "goal".'))
    assert low.turn(request("l3", 'Is "goal" supported?'))["disposition"] == "unknown" and high.turn(request("h3", 'Is "goal" supported?'))["disposition"] == "candidate"


def test_demo(tmp_path): assert demo(tmp_path)["passed"]
