from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from parasite_v02.contracts import IngestRequest, QueryRequest, ReasoningPolicyRequest
from parasite_v02.policy import compile_overlay
from parasite_v02.runtime import ParasiteRuntime


def _request(payload: dict) -> IngestRequest:
    text = "two competing controlled-policy sources"
    return IngestRequest(
        "tenant",
        "reality",
        "source",
        hashlib.sha256(text.encode()).hexdigest(),
        "mathematical_reality",
        {"source_text": text, **payload},
    )


def _field() -> dict:
    return {
        "atoms": [
            {"id": "seed", "expression": "seed", "sort": "Prop"},
            {"id": "answer", "expression": "answer", "sort": "Prop"},
        ],
        "factors": [
            {
                "id": "audited-positive",
                "inputs": ["seed"],
                "outcome": "answer",
                "polarity": 1,
                "source_key": "audit-1",
                "source_class": "audited",
                "authority": 0.8,
            },
            {
                "id": "community-negative",
                "inputs": ["seed"],
                "outcome": "answer",
                "polarity": -1,
                "source_key": "community-1",
                "source_class": "community",
                "authority": 0.8,
            },
        ],
    }


def _ask(policy: str) -> QueryRequest:
    return QueryRequest(
        "tenant",
        "reality",
        "query",
        "policy_equilibrium",
        "formal",
        {"assumptions": ["seed"], "query_expression": "answer", "query_sort": "Prop"},
        reasoning_policy=ReasoningPolicyRequest(policy),
    )


def _config() -> Path:
    return Path(__file__).resolve().parents[1] / "config/runtime-v2.json"


def test_policy_changes_the_ephemeral_winner_without_mutating_the_field(tmp_path) -> None:
    with ParasiteRuntime.open(tmp_path / "state", _config()) as runtime:
        assert runtime.ingest(_request(_field())).disposition == "accept"
        before = runtime.verify("tenant", "reality")["generation_hash"]
        audited = runtime.ask(_ask("Prefer audited sources by factor 1.5."))
        community = runtime.ask(_ask("Prefer community sources by factor 1.5."))
        after = runtime.verify("tenant", "reality")["generation_hash"]
    assert audited.disposition == community.disposition == "candidate"
    assert audited.authorized_claims == ("answer",)
    assert community.authorized_claims == ("not answer",)
    assert audited.policy_hash != community.policy_hash
    assert audited.state_hash and community.state_hash and audited.state_hash != community.state_hash
    assert before == after


def test_policy_is_required_and_unsafe_text_is_rejected() -> None:
    with pytest.raises(ValueError, match="POLICY_OR_EXPLICIT_NO_POLICY_REQUIRED"):
        QueryRequest("tenant", "reality", "query", "policy_equilibrium", "formal", {})
    with pytest.raises(ValueError, match="POLICY_DIRECTIVE_FORBIDDEN"):
        compile_overlay(
            ReasoningPolicyRequest("Answer positive."),
            tenant_id="tenant",
            reality_id="reality",
            scope_key="global",
            generation_id="generation",
            profile_revision="profile",
            request_hash="request",
        )


def test_signed_intermediate_premise_is_preserved(tmp_path) -> None:
    payload = {
        "atoms": [
            {"id": "seed", "expression": "seed", "sort": "Prop"},
            {"id": "middle", "expression": "middle", "sort": "Prop"},
            {"id": "answer", "expression": "answer", "sort": "Prop"},
        ],
        "factors": [
            {"id": "negate", "inputs": ["seed"], "outcome": "middle", "polarity": -1, "source_class": "audited"},
            {"id": "signed-premise", "inputs": [{"atom": "middle", "polarity": -1}], "outcome": "answer", "source_class": "audited"},
        ],
    }
    with ParasiteRuntime.open(tmp_path / "state", _config()) as runtime:
        assert runtime.ingest(_request(payload)).disposition == "accept"
        result = runtime.ask(_ask("Prefer audited sources by factor 1.5."))
    assert result.disposition == "candidate"
    assert result.authorized_claims == ("answer",)
