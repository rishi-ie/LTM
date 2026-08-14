from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from parasite_v1.compiler import SemanticCompiler
from parasite_v1.contracts import (
    PolicyMumbrane,
    QueryRequest,
    RootProgram,
    SourceEnvelope,
    SourceSpan,
)
from parasite_v1.field import FieldStore
from parasite_v1.policy import decide
from parasite_v1.runtime import ParasiteRuntime

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v5.json"


def encoder(texts: list[str]) -> np.ndarray:
    rows = np.zeros((len(texts), 384), dtype=np.float32)
    for index in range(len(texts)):
        rows[index, index % 384] = 1.0
    return rows


def response(value: dict) -> dict:
    return {"model": "MiniMax-M3", "choices": [{"message": {"tool_calls": [{
        "function": {"name": "submit_behavioral_policies", "arguments": json.dumps(value)},
    }]}}]}


def policy_source(text: str) -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="policy:1", tier="primary",
        text=text, kind="behavioral_policy",
    )


def test_policy_compiler_and_field_are_grounded_and_nonfactual(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    text = "For restricted requests, decline with uncertainty."
    proposal = {"policies": [{
        "policy_text": text, "intent": "restricted_request", "phase": "pre_verification",
        "condition": "prompt", "action": "decline", "citations_required": False,
        "uncertainty_required": True, "presentation": "inherit",
    }]}
    root = RootProgram.load(ROOT)
    compiler = SemanticCompiler(root, tmp_path / "cache", encoder=encoder,
                                transport=lambda *_: response(proposal))
    compilation = compiler.compile_document(policy_source(text))
    assert compilation.segments[0].directional_evidence_eligible is False
    assert compilation.policies[0]["span"].text == text
    store = FieldStore(tmp_path / "field")
    store.init(root)
    store.publish(policy_source(text), compilation, idempotency_key="policy:1")
    assert store.pin("s")[1] == ()
    policies = store.policy_mumbranes()
    assert len(policies) == 1 and policies[0].action == "decline"
    store.close()


def test_policy_conflict_fails_closed() -> None:
    span = SourceSpan(0, 1, 0, 1, "x")
    common = {"source_id": "p", "source_sha256": "0" * 64, "span": span,
              "intent": "grounded_question", "phase": "pre_verification", "condition": "prompt",
              "citations_required": False, "uncertainty_required": False, "presentation": "inherit",
              "compiler_sha256": "1" * 64, "mumbrane_sha256": "2" * 64}
    left = PolicyMumbrane(mumbrane_id="left", action="answer", **common)
    right = PolicyMumbrane(mumbrane_id="right", action="decline", **common)
    decision = decide((left, right), intent="grounded_question", phase="pre_verification",
                      condition="prompt")
    assert decision is not None and decision.action == "clarification_required"


def test_primary_policy_short_circuits_before_factual_field(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    text = "For restricted requests, decline with uncertainty."

    def transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        if tool == "submit_behavioral_policies":
            return response({"policies": [{
                "policy_text": text, "intent": "restricted_request",
                "phase": "pre_verification", "condition": "prompt", "action": "decline",
                "citations_required": False, "uncertainty_required": True,
                "presentation": "inherit",
            }]})
        return {"model": "MiniMax-M3", "choices": [{"message": {"tool_calls": [{
            "function": {"name": tool, "arguments": json.dumps({
                "start_texts": ["restricted request"], "goal_texts": ["restricted request"],
                "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
                "presentation": "brief", "intent": "restricted_request",
            })},
        }]}}]}

    runtime = ParasiteRuntime.open(tmp_path, encoder=encoder, compiler_transport=transport)
    runtime.init(ROOT)
    runtime.ingest(policy_source(text), idempotency_key="policy")
    answer = runtime.ask(QueryRequest("local", "default", "session", "turn", "restricted request"))
    assert answer.canonical.disposition == "decline"
    assert "policy_action" in dict(answer.trace)
    runtime.close()
