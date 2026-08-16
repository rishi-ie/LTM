from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from parasite_v1.contracts import (
    CanonicalClaim,
    CanonicalGroundedResult,
    RootProgram,
    digest,
)
from parasite_v1.decoder import ConstrainedDecoder

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V18 = Path(__file__).resolve().parents[1] / "config" / "root-v18.json"


def result(disposition: str = "answer") -> CanonicalGroundedResult:
    claim = CanonicalClaim("claim", "realization", "Grounded answer.", ("evidence",))
    value = CanonicalGroundedResult(
        disposition, (claim,) if disposition in {"answer", "tension"} else (),
        ("Opposing answer.",) if disposition == "tension" else (),
        "No support." if disposition == "abstain" else None,
        ("evidence",), (), -1.0, 1.0, "1" * 64, "2" * 64, "3" * 64,
        "4" * 64, "5" * 64, "",
    )
    return replace(value, result_sha256=digest(value))


def response(value: dict) -> dict:
    return {"model": "MiniMax-M3", "id": "render-1", "choices": [{"message": {
        "tool_calls": [{"function": {
            "name": "submit_authorized_response", "arguments": json.dumps(value),
        }}]
    }}]}


def test_decoder_selects_only_canonical_realization(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    value = {"disposition": "answer", "selections": [{
        "claim_id": "claim", "realization_id": "realization", "evidence_ids": ["evidence"],
    }], "disclose_tension": False}
    calls = []

    def transport(*_):
        calls.append(1)
        return response(value)

    decoder = ConstrainedDecoder(RootProgram.load(ROOT), tmp_path, transport=transport)
    rendered = decoder.render(result())
    decoder.render(result())
    assert len(calls) == 2
    assert len(tuple((tmp_path / "audits").glob("*.json"))) == 1
    assert rendered.response_text == "Grounded answer."
    assert rendered.renderer == "minimax-m3/1"


def test_invalid_claim_repairs_once_then_falls_back(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    invalid = {"disposition": "answer", "selections": [{
        "claim_id": "invented", "realization_id": "invented", "evidence_ids": [],
    }], "disclose_tension": False}
    calls = []

    def transport(*_):
        calls.append(1)
        return response(invalid)

    rendered = ConstrainedDecoder(RootProgram.load(ROOT), tmp_path, transport=transport).render(result())
    assert len(calls) == 2
    assert rendered.renderer == "canonical-fallback/1"
    assert rendered.response_text == "Grounded answer."


def test_offline_fallback_covers_tension_and_abstention(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    decoder = ConstrainedDecoder(RootProgram.load(ROOT), tmp_path)
    assert "Conflicting evidence" in decoder.render(result("tension")).response_text
    assert decoder.render(result("abstain")).response_text == "No support."


def test_v18_drafts_then_independently_approves_grounded_sentences(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    replies = iter((
        {"model": "MiniMax-M2.7", "id": "draft", "choices": [{"message": {"tool_calls": [{"function": {
            "name": "submit_grounded_draft", "arguments": json.dumps({"sentences": [{
                "sentence_id": "s1", "text": "Grounded answer.",
                "claim_ids": ["claim"], "evidence_ids": ["evidence"],
            }]})}}]}}]},
        {"model": "MiniMax-M2.7", "id": "verify", "choices": [{"message": {"tool_calls": [{"function": {
            "name": "submit_sentence_verification", "arguments": json.dumps({
                "approved_sentence_ids": ["s1"], "rejected_sentence_ids": [],
            })}}]}}]},
    ))
    decoder = ConstrainedDecoder(
        RootProgram.load(ROOT_V18), tmp_path, transport=lambda *_: next(replies),
    )
    rendered = decoder.render(result())
    assert rendered.response_text == "Grounded answer."
    assert rendered.renderer == "minimax-m2.7/2"
    assert len(tuple((tmp_path / "audits").glob("*.json"))) == 2


def test_v18_rejection_falls_back_to_exact_claim(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    replies = iter((
        {"model": "MiniMax-M2.7", "id": "draft", "choices": [{"message": {"tool_calls": [{"function": {
            "name": "submit_grounded_draft", "arguments": json.dumps({"sentences": [{
                "sentence_id": "s1", "text": "An embellished answer.",
                "claim_ids": ["claim"], "evidence_ids": ["evidence"],
            }]})}}]}}]},
        {"model": "MiniMax-M2.7", "id": "verify", "choices": [{"message": {"tool_calls": [{"function": {
            "name": "submit_sentence_verification", "arguments": json.dumps({
                "approved_sentence_ids": [], "rejected_sentence_ids": ["s1"],
            })}}]}}]},
    ))
    rendered = ConstrainedDecoder(
        RootProgram.load(ROOT_V18), tmp_path, transport=lambda *_: next(replies),
    ).render(result())
    assert rendered.response_text == "Grounded answer."
    assert rendered.renderer == "canonical-fallback/1"
    assert "GROUNDING_VERIFICATION_FAILED" in rendered.diagnostics
