from __future__ import annotations

import json

import pytest

from ltm_i2.schemas import SCHEMA, ConversationTurn, load_jsonl


def row():
    return {"schema": SCHEMA, "public": {"case_id": "c1", "source_id": "s1", "session_id": "main", "turn_id": "t1", "tier": "request", "text": "what is amber?", "provenance": "human"}, "gold": {"disposition": "clarification_required", "activation_eligible": False, "topology_fingerprint": "", "persistence_fingerprint": "", "utility": True}}


def test_runtime_view_never_contains_gold():
    turn = ConversationTurn.parse(row())
    assert "gold" not in turn.public and turn.public["text"] == "what is amber?"


def test_contract_requires_all_frozen_gold_fields():
    value = row()
    del value["gold"]["utility"]
    with pytest.raises(ValueError, match="I2_CONVERSATION_CONTRACT_INCOMPLETE"):
        ConversationTurn.parse(value)


def test_jsonl_rejects_duplicate_sources(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_text("\n".join(json.dumps(row()) for _ in range(2)), encoding="utf-8")
    with pytest.raises(ValueError, match="I2_CASE_OR_SOURCE_ID_NOT_UNIQUE"):
        load_jsonl(path)
