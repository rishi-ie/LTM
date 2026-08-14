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
    decoder = ConstrainedDecoder(
        RootProgram.load(ROOT), tmp_path, transport=lambda *_: response(value),
    )
    rendered = decoder.render(result())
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
