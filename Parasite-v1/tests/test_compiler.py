from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from parasite_v1.compiler import SemanticCompiler, _span, segment_v1
from parasite_v1.contracts import RootProgram, SourceEnvelope

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V2 = Path(__file__).resolve().parents[1] / "config" / "root-v2.json"
ROOT_V3 = Path(__file__).resolve().parents[1] / "config" / "root-v3.json"


def encoder(texts: list[str]) -> np.ndarray:
    rows = []
    for text in texts:
        value = np.zeros(384, dtype=np.float32)
        value[sum(text.encode()) % 384] = 1.0
        rows.append(value)
    return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)


def response(tool: str, value: dict) -> dict:
    return {"model": "MiniMax-M3", "id": "response-1", "choices": [{"message": {
        "tool_calls": [{"function": {"name": tool, "arguments": json.dumps(value)}}]
    }}]}


def source(text: str) -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="doc:1", tier="weight", text=text,
    )


def test_document_compilation_is_grounded_directional_and_cached(tmp_path, monkeypatch) -> None:
    text = "Alpha implies beta."
    proposal = {"segments": [{
        "segment": {"start": 0, "end": len(text), "text": text},
        "inbound": [{"start": 0, "end": 5, "text": "Alpha"}],
        "outbound": [{"start": 14, "end": 18, "text": "beta"}],
        "context": [], "polarity": "positive", "modality": "asserted", "confidence": 0.99,
    }]}
    calls = []

    def transport(payload, _key):
        calls.append(payload)
        return response("submit_document_mumbranes", proposal)

    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(RootProgram.load(ROOT), tmp_path, encoder=encoder, transport=transport)
    first = compiler.compile_document(source(text))
    second = compiler.compile_document(source(text))
    assert len(calls) == 1
    assert first.disposition == second.disposition == "compiled"
    assert first.segments[0].directional_evidence_eligible
    assert first.arrays["outbound_mask"][0, 0] == 1


def test_invalid_compiler_output_is_opaque_after_one_repair(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    calls = []

    def transport(_payload, _key):
        calls.append(1)
        return response("submit_document_mumbranes", {"segments": [{"invalid": True}]})

    compiler = SemanticCompiler(RootProgram.load(ROOT), tmp_path, encoder=encoder, transport=transport)
    result = compiler.compile_document(source("Opaque text."))
    assert len(calls) == 2
    assert result.disposition == "opaque_preserved"
    assert not result.segments[0].directional_evidence_eligible
    assert result.arrays["content"].shape == (1, 384)


def test_prompt_separates_request_from_session_evidence(tmp_path, monkeypatch) -> None:
    text = "I live in Delhi. Where do I live?"
    value = {
        "start_spans": [{"start": 0, "end": 15, "text": "I live in Delhi"}],
        "goal_spans": [{"start": 26, "end": 32, "text": "I live"}],
        "constraints": [], "scope_id": "global", "requested_time": None,
        "policy_ids": [], "presentation": "brief",
        "assertions": [{"span": {"start": 0, "end": 15, "text": "I live in Delhi"},
                        "confidence": 0.99}],
        "preferences": [],
    }
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(
        RootProgram.load(ROOT), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_prompt_boundary", value),
    )
    boundary, evidence = compiler.compile_prompt(
        request_id="turn:1", prompt=text, tenant_id="local", reality_id="default",
    )
    assert boundary.goal_spans and evidence[0].kind == "assertion"


def test_segment_v1_preserves_exact_offsets() -> None:
    item = source("One sentence.\nSecond sentence!")
    spans = segment_v1(item)
    assert [span.text for span in spans] == ["One sentence.", "Second sentence!"]
    for span in spans:
        span.validate(item)


def test_question_cannot_become_session_evidence(tmp_path, monkeypatch) -> None:
    text = "Do I live in Delhi?"
    value = {
        "start_spans": [],
        "goal_spans": [{"start": 3, "end": 18, "text": "I live in Delhi"}],
        "constraints": [], "scope_id": "global", "requested_time": None,
        "policy_ids": [], "presentation": "brief",
        "assertions": [{
            "span": {"start": 3, "end": 19, "text": "I live in Delhi?"},
            "confidence": 1.0,
        }],
        "preferences": [],
    }
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(
        RootProgram.load(ROOT), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_prompt_boundary", value),
    )
    _, evidence = compiler.compile_prompt(
        request_id="turn:question", prompt=text, tenant_id="local", reality_id="default",
    )
    assert evidence == ()


def test_unique_exact_repair_recomputes_unicode_byte_offsets() -> None:
    item = source("État alpha → βeta.")
    repairs = []
    span = _span({"start": 99, "end": 103, "text": "βeta"}, item, repairs=repairs)
    assert span.char_start == item.text.index("βeta")
    assert span.byte_start == len(item.text[:span.char_start].encode("utf-8"))
    assert repairs[0]["code"] == "GROUNDING_OFFSET_REPAIRED"


def test_ambiguous_or_altered_text_stays_fail_closed() -> None:
    item = source("alpha and alpha.")
    try:
        _span({"start": 1, "end": 6, "text": "alpha"}, item)
    except ValueError as exc:
        assert str(exc) == "GROUNDING_AMBIGUOUS_TEXT"
    else:
        raise AssertionError("ambiguous text was accepted")
    try:
        _span({"start": 0, "end": 5, "text": "alpHa"}, item)
    except ValueError as exc:
        assert str(exc) == "GROUNDING_TEXT_NOT_FOUND"
    else:
        raise AssertionError("altered text was accepted")


def test_optional_empty_context_is_dropped_and_audited(tmp_path, monkeypatch) -> None:
    text = "Alpha implies beta."
    value = {"segments": [{
        "segment": {"start": 0, "end": len(text), "text": text},
        "inbound": [{"start": 0, "end": 5, "text": "Alpha"}],
        "outbound": [{"start": 14, "end": 18, "text": "beta"}],
        "context": [{"start": 0, "end": 0, "text": ""}],
        "polarity": "positive", "modality": "asserted", "confidence": 0.99,
    }]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(
        RootProgram.load(ROOT), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_document_mumbranes", value),
    )
    result = compiler.compile_document(source(text))
    assert result.disposition == "compiled"
    assert result.segments[0].context == ()
    audits = list((tmp_path / "audits").glob("*.json"))
    assert any("OPTIONAL_CONTEXT_DROPPED" in path.read_text() for path in audits)


def test_v2_compiles_fixed_segment_semantics_and_prompt_rows(tmp_path, monkeypatch) -> None:
    text = "If condition alpha is present, state beta follows."
    monkeypatch.setenv("MINIMAX_API_KEY", "test")

    def transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        if tool == "submit_segment_semantics":
            records = json.loads(payload["messages"][1]["content"])["segments"]
            return response(tool, {"segments": [{"segment_id": item["segment_id"], "relations": [{
                "inbound_texts": ["condition alpha is present"], "outbound_texts": ["state beta"],
                "context_texts": [], "relation_family": "conditional", "polarity": "positive",
                "modality": "conditional", "quotation": False, "confidence": 0.99,
                "ambiguity": "none", "identity_candidate_texts": [], "notes": [],
            }]} for item in records]})
        return response("submit_prompt_semantics", {
            "start_texts": ["If"], "goal_texts": ["follows."],
            "assertion_texts": [], "preference_texts": [], "confidence": 0.99,
            "presentation": "brief",
        })

    compiler = SemanticCompiler(RootProgram.load(ROOT_V2), tmp_path, encoder=encoder, transport=transport)
    compiled = compiler.compile_document(source(text))
    assert compiled.disposition == "compiled"
    assert compiled.segments[0].relation_families == ("conditional",)
    assert compiled.segments[0].inbound[0].text == "condition alpha is present"
    boundary, _ = compiler.compile_prompt(request_id="v2", prompt=text, tenant_id="local", reality_id="default")
    rows = compiler.prompt_mumbranes(boundary)
    assert rows and all(row.authority == 0.0 for row in rows)


def test_v3_resolves_endpoint_identities_and_full_secondary_sentences(
    tmp_path, monkeypatch
) -> None:
    text = "If condition alpha is present, state beta follows."
    prompt = (
        "I assert that if condition violet is present, state indigo follows. "
        "I prefer brief answers. What state follows?"
    )
    monkeypatch.setenv("MINIMAX_API_KEY", "test")

    def transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        if tool == "submit_segment_semantics":
            records = json.loads(payload["messages"][1]["content"])["segments"]
            return response(tool, {"segments": [{"segment_id": item["segment_id"], "relations": [{
                "inbound_texts": [item["text"]], "outbound_texts": [item["text"]],
                "context_texts": [], "relation_family": "conditional",
                "polarity": "positive", "modality": "conditional", "quotation": False,
                "confidence": 0.99, "ambiguity": "none",
                "identity_candidate_texts": ["condition alpha", "state beta"], "notes": [],
            }]} for item in records]})
        return response(tool, {
            "start_texts": ["What state follows?"], "goal_texts": ["state indigo follows"],
            "assertion_texts": ["if condition violet is present, state indigo follows"],
            "preference_texts": ["I prefer brief answers."], "confidence": 0.92,
            "presentation": "brief",
        })

    compiler = SemanticCompiler(
        RootProgram.load(ROOT_V3), tmp_path, encoder=encoder, transport=transport,
    )
    compiled = compiler.compile_document(source(text))
    segment = compiled.segments[0]
    assert segment.inbound_identity_texts == ("condition alpha",)
    assert segment.outbound_identity_texts == ("state beta",)
    assert len(segment.inbound_identity_keys[0]) == 64
    assert not np.array_equal(compiled.arrays["inbound"][0, 0], encoder([text])[0])
    _, evidence = compiler.compile_prompt(
        request_id="v3", prompt=prompt, tenant_id="local", reality_id="default",
    )
    assert [(item.kind, item.confidence) for item in evidence] == [
        ("assertion", 1.0), ("preference", 1.0),
    ]
    assert evidence[0].span.text.startswith("I assert that if")
