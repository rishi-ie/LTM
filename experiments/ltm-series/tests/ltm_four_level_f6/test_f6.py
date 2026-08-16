from __future__ import annotations

from pathlib import Path

import pytest

from ltm_four_level_f6.candidates import proposition_id, propose, split_turn
from ltm_four_level_f6.demo import demo, _classifier
from ltm_four_level_f6.gate import gate
from ltm_four_level_f6.model import ReplayBridge, default_snapshot, manifest
from ltm_four_level_f6.references import resolve
from ltm_four_level_f6.runtime import NaturalRuntime


def request(turn_id, text, session="session-a", **extra): return {"turn_revision": "natural-conversation/1", "turn_id": turn_id, "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "text": text, **extra}
def runtime(tmp_path):
    value = NaturalRuntime(tmp_path, bridge=ReplayBridge(_classifier)); value.init(); return value


def test_model_manifest_and_exact_snapshot():
    value = manifest(default_snapshot(), hash_weights=True); assert value["snapshot_revision"] == "cdbee75f17c01a7cc42f958dc650907174af0554" and len(value["files"]) == 8 and all(row["sha256"] for row in value["files"].values())


def test_compound_proposal_has_three_ordered_actions():
    turn = request("one", "Hi. The gate is open, so can we travel north?"); proposal = propose(turn, ReplayBridge(_classifier)); assert [row.act for row in proposal.actions] == ["greeting", "assertion", "question"] and gate(proposal, turn["text"])[0] == "accepted"


def test_proposition_identity_is_reality_and_source_bound():
    args = (("claim", "gate open"),); assert proposition_id("t", "r", "state", args) == proposition_id("t", "r", "state", args) and proposition_id("t", "r", "state", args) != proposition_id("t", "other", "state", args)


def test_session_assertion_query_and_isolation(tmp_path):
    value = runtime(tmp_path); value.turn(request("one", "The northern gate is open.")); assert value.turn(request("two", "Is the northern gate open?"))["disposition"] == "candidate" and value.turn(request("three", "Is the northern gate open?", "session-b"))["disposition"] == "unknown"


def test_uncertain_statement_is_non_evidential(tmp_path):
    value = runtime(tmp_path); before = value.f5.f4.data["active_state"]; result = value.turn(request("one", "Maybe the gate is open.")); assert result["disposition"] == "uncertain" and value.f5.f4.data["active_state"] == before


def test_weight_requires_preview_and_confirmation(tmp_path):
    value = runtime(tmp_path); before = value.f5.f4.data["active_state"]; preview = value.turn(request("one", "Remember permanently that the gate is open.")); assert preview["disposition"] == "preview" and value.f5.f4.data["active_state"] == before
    assert value.turn(request("two", "Confirm it."))["disposition"] == "committed" and value.turn(request("three", "Is the gate open?", "session-b"))["disposition"] == "candidate"


def test_reference_ambiguity_and_scope_filter():
    rows = [{"occurrence_id": "a", "label": "the gate", "recency": 2}, {"occurrence_id": "b", "label": "the gate", "recency": 1}]; assert resolve("forget the gate", rows)[0] == "ambiguous"


def test_atomic_compound_failure_does_not_publish(tmp_path):
    value = runtime(tmp_path); before = value.data["active_generation"]; result = value.turn(request("one", "The gate is open. Do an external tool action.")); assert result["disposition"] == "quarantine" and value.data["active_generation"] == before


def test_idempotency_restart_and_generation_verification(tmp_path):
    value = runtime(tmp_path); turn = request("one", "The gate is open."); first = value.turn(turn); assert value.turn(turn) == first
    restarted = NaturalRuntime(tmp_path, bridge=ReplayBridge(_classifier)); assert restarted.verify()["verified"] and restarted.turn(request("two", "Is the gate open?"))["disposition"] == "candidate"


def test_controlled_f5_path_remains_available(tmp_path):
    value = runtime(tmp_path); result = value.turn(request("one", "Who are you?", mode="controlled")); assert result["disposition"] == "identity" and "Parasite F6" in result["response_text"]


def test_cross_reality_rejected(tmp_path):
    value = runtime(tmp_path); bad = request("one", "Hi."); bad["reality_id"] = "other"
    with pytest.raises(ValueError, match="ISOLATION"): value.turn(bad)


def test_demo(tmp_path): assert demo(tmp_path, ReplayBridge(_classifier))["passed"]
