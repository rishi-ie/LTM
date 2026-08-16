from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from parasite_v1.compiler import SemanticCompiler, _span, segment_v1
from parasite_v1.contracts import RootProgram, SourceEnvelope

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V2 = Path(__file__).resolve().parents[1] / "config" / "root-v2.json"
ROOT_V3 = Path(__file__).resolve().parents[1] / "config" / "root-v3.json"
ROOT_V7 = Path(__file__).resolve().parents[1] / "config" / "root-v7.json"
ROOT_V10 = Path(__file__).resolve().parents[1] / "config" / "root-v10.json"
ROOT_V11 = Path(__file__).resolve().parents[1] / "config" / "root-v11.json"
ROOT_V12 = Path(__file__).resolve().parents[1] / "config" / "root-v12.json"
ROOT_V13 = Path(__file__).resolve().parents[1] / "config" / "root-v13.json"
ROOT_V14 = Path(__file__).resolve().parents[1] / "config" / "root-v14.json"
ROOT_V15 = Path(__file__).resolve().parents[1] / "config" / "root-v15.json"
ROOT_V16 = Path(__file__).resolve().parents[1] / "config" / "root-v16.json"
ROOT_V18 = Path(__file__).resolve().parents[1] / "config" / "root-v18.json"


def encoder(texts: list[str]) -> np.ndarray:
    rows = []
    for text in texts:
        value = np.zeros(384, dtype=np.float32)
        value[sum(text.encode()) % 384] = 1.0
        rows.append(value)
    return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)


def response(tool: str, value: dict, model: str = "MiniMax-M3") -> dict:
    return {"model": model, "id": "response-1", "choices": [{"message": {
        "tool_calls": [{"function": {"name": tool, "arguments": json.dumps(value)}}]
    }}]}


def source(text: str) -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="doc:1", tier="weight", text=text,
    )


def test_document_compilation_is_grounded_directional_without_response_reuse(tmp_path, monkeypatch) -> None:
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
    assert len(calls) == 2
    assert not (tmp_path / "document").exists()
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


def test_v15_prompt_preserves_exact_ordered_relation_cues(tmp_path, monkeypatch) -> None:
    text = "Who painted Head I and was the father of John?"
    value = {"start_texts": ["Head I"], "goal_texts": ["Who"],
             "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
             "presentation": "brief", "intent": "grounded_question",
             "answer_type": "person", "goal_mode": "open",
             "relation_cues": ["painted", "father of"]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(RootProgram.load(ROOT_V15), tmp_path, encoder=encoder,
                                transport=lambda *_: response("submit_prompt_semantics", value, "MiniMax-M2.7"))
    boundary, _ = compiler.compile_prompt(request_id="turn:v15", prompt=text,
                                          tenant_id="local", reality_id="default")
    assert boundary.goal_mode == "open"
    assert boundary.constraints == ("painted", "father of")


def test_v16_compiles_uniform_relation_and_generic_query(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    root = RootProgram.load(ROOT_V16)
    replies = iter((
        response("submit_segment_semantics", {"relations": [{
            "segment_id": "s0", "from_text": "Artemis", "from_occurrence": 0,
            "to_text": "Borealis", "to_occurrence": 0,
            "relation_text": "causes", "relation_occurrence": 0,
            "polarity": "positive", "modality": "asserted", "quotation": False,
        }]}, "MiniMax-M2.7"),
        response("submit_prompt_semantics", {
            "start_texts": ["Artemis", "Cinder"],
            "goal_texts": ["whether Artemis ultimately cause Cinder"],
            "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
            "presentation": "brief", "intent": "grounded_question",
            "answer_type": "boolean", "goal_mode": "open",
        }, "MiniMax-M2.7"),
    ))
    compiler = SemanticCompiler(
        root, tmp_path, encoder=encoder, transport=lambda *_: next(replies),
    )
    compiled = compiler.compile_document(source("Artemis causes Borealis."))
    boundary, _ = compiler.compile_prompt(
        request_id="turn:v16", prompt="Does Artemis ultimately cause Cinder?",
        tenant_id="local", reality_id="default",
    )
    row = compiled.segments[0]
    assert row.relation_families == ("semantic",)
    assert row.inbound[0].text == "Artemis" and row.outbound[0].text == "Borealis"
    assert row.context[0].text == "causes"
    assert boundary.start_spans[0].text == "Artemis"
    assert boundary.goal_spans[0].text == "Cinder"
    assert boundary.goal_mode == "explicit"
    assert boundary.constraints == ()


def test_v16_open_question_keeps_only_grounded_boundary_spans(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    value = {
        "start_texts": ["Learjet 60", "company"],
        "goal_texts": ["Which company"],
        "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
        "presentation": "brief", "intent": "grounded_question",
        "answer_type": "organization", "goal_mode": "open",
    }
    compiler = SemanticCompiler(
        RootProgram.load(ROOT_V16), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_prompt_semantics", value, "MiniMax-M2.7"),
    )
    boundary, _ = compiler.compile_prompt(
        request_id="turn:open",
        prompt="Which company owns the manufacturer of Learjet 60?",
        tenant_id="local", reality_id="default",
    )
    assert tuple(item.text for item in boundary.start_spans) == ("Learjet 60",)
    assert tuple(item.text for item in boundary.goal_spans) == ("Which company",)
    assert boundary.goal_mode == "open"


def test_v18_full_prompt_query_survives_failed_annotations(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    prompt = "Tell me what the field says about an ordinary rainy afternoon."
    compiler = SemanticCompiler(
        RootProgram.load(ROOT_V18), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_prompt_semantics", {"malformed": True}, "MiniMax-M2.7"),
    )
    boundary, _ = compiler.compile_prompt(
        request_id="turn:v18", prompt=prompt, tenant_id="local", reality_id="default",
    )
    rows = compiler.prompt_mumbranes(boundary)
    assert boundary.start_spans[0].text == prompt
    assert boundary.goal_spans[0].text == prompt
    assert boundary.semantic_spans == ()
    assert len(rows) == 1 and rows[0].kind == "query" and rows[0].span.text == prompt
    assert len(tuple((tmp_path / "audits").glob("*.json"))) >= 1


def test_segment_v1_preserves_exact_offsets() -> None:
    item = source("One sentence.\nSecond sentence!")
    spans = segment_v1(item)
    assert [span.text for span in spans] == ["One sentence.", "Second sentence!"]
    for span in spans:
        span.validate(item)


def test_v10_compiler_uses_local_document_anchor_and_two_relation_rows(tmp_path, monkeypatch) -> None:
    text = "Alpha Title\nAlpha Title is connected to Beta. Beta determines 2024."
    value = {"segments": [{"relations": []}, {"relations": [
        {"inbound_origin": "document_anchor", "inbound_text": "Alpha Title", "outbound_origin": "segment", "outbound_text": "Beta", "relation_family": "dependency", "polarity": "positive", "modality": "asserted", "quotation": False, "confidence": 0.99, "ambiguity": "none", "object_type": "entity"},
        {"inbound_origin": "segment", "inbound_text": "Beta", "outbound_origin": "segment", "outbound_text": "2024", "relation_family": "temporal", "polarity": "positive", "modality": "asserted", "quotation": False, "confidence": 0.99, "ambiguity": "none", "object_type": "date"},
    ]}]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    item = SourceEnvelope.from_text(tenant_id="local", reality_id="default", source_id="doc:v10", tier="weight", text=text, document_anchor_text="Alpha Title")
    compiler = SemanticCompiler(RootProgram.load(ROOT_V10), tmp_path, encoder=encoder,
                                transport=lambda *_: response("submit_segment_semantics", value))
    result = compiler.compile_document(item)
    assert result.disposition == "partially_compiled"
    assert result.segments[1].inbound_identity_texts[0] == "Alpha Title"
    assert len(result.segments[1].outbound) == 1


def test_v12_prompt_uses_intent_and_authority_zero_full_question_goal(tmp_path, monkeypatch) -> None:
    prompt = "What signal is activated when Aster Relay transfers control?"
    value = {
        "start_texts": ["Aster Relay"],
        "goal_texts": ["identify the signal activated during Aster Relay control transfer"],
        "assertion_texts": [], "preference_texts": [], "confidence": 0.7,
        "presentation": "brief", "answer_type": "entity", "intent": "grounded_question",
    }
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(
        RootProgram.load(ROOT_V12), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_prompt_semantics", value, "MiniMax-M2.7"),
    )
    boundary, evidence = compiler.compile_prompt(
        request_id="prompt:v12", prompt=prompt, tenant_id="local", reality_id="default",
    )
    assert boundary.start_spans[0].text == "Aster Relay"
    assert boundary.goal_spans[0].text == prompt
    assert evidence == ()


def test_v13_anchorless_single_sentence_uses_from_to_and_recompiles_semantically(tmp_path, monkeypatch) -> None:
    text = "Alpha leads directly to beta."
    value = {"relations": [{
        "segment_id": "s0", "from_text": "Alpha", "from_occurrence": 0,
        "to_text": "beta", "to_occurrence": 0, "relation_family": "causal",
        "polarity": "positive", "modality": "asserted", "quotation": False,
    }]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    calls = []
    def transport(payload, _key):
        calls.append(payload)
        return response("submit_segment_semantics", value, "MiniMax-M2.7")
    compiler = SemanticCompiler(RootProgram.load(ROOT_V13), tmp_path, encoder=encoder, transport=transport)
    first = compiler.compile_document(source(text))
    second = compiler.compile_document(source(text))
    assert len(calls) == 2
    assert first.disposition == second.disposition == "compiled"
    assert first.segments[0].inbound[0].text == "Alpha"
    assert first.segments[0].outbound[0].text == "beta"
    assert first.segments[0].directional_evidence_eligible
    assert first.evidence_sha256 == second.evidence_sha256


def test_v13_explicit_anchor_is_metadata_not_an_endpoint(tmp_path, monkeypatch) -> None:
    text = "Alpha Title\nAlpha Title controls Beta."
    value = {"relations": [{
        "segment_id": "s1", "from_text": "Alpha Title", "from_occurrence": 0,
        "to_text": "Beta", "to_occurrence": 0, "relation_family": "dependency",
        "polarity": "positive", "modality": "asserted", "quotation": False,
    }]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    item = SourceEnvelope.from_text(tenant_id="local", reality_id="default", source_id="doc:v13",
                                    tier="weight", text=text, document_anchor_text="Alpha Title")
    compiler = SemanticCompiler(RootProgram.load(ROOT_V13), tmp_path, encoder=encoder,
                                transport=lambda *_: response("submit_segment_semantics", value, "MiniMax-M2.7"))
    result = compiler.compile_document(item)
    assert result.segments[1].inbound_identity_texts == ("Alpha Title",)
    assert result.segments[1].outbound_identity_texts == ("Beta",)


def test_v14_open_prompt_uses_a_question_owned_goal_cue(tmp_path, monkeypatch) -> None:
    prompt = "Who follows node-0?"
    value = {"start_texts": ["node-0"], "goal_texts": ["Who"],
             "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
             "presentation": "brief", "answer_type": "entity", "intent": "grounded_question",
             "goal_mode": "open"}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(RootProgram.load(ROOT_V14), tmp_path, encoder=encoder,
                                transport=lambda *_: response("submit_prompt_semantics", value, "MiniMax-M2.7"))
    boundary, evidence = compiler.compile_prompt(request_id="prompt:v14", prompt=prompt,
                                                  tenant_id="local", reality_id="default")
    assert boundary.goal_mode == "open" and boundary.goal_spans[0].text == "Who" and evidence == ()
    assert compiler.prompt_mumbranes(boundary)[1].identity_key == "*"


def test_v15_compiler_keeps_a_grounded_relation_predicate(tmp_path, monkeypatch) -> None:
    text = "Aster Relay is the father of Bronze Gate."
    value = {"relations": [{
        "segment_id": "s0", "from_text": "Aster Relay", "from_occurrence": 0,
        "to_text": "Bronze Gate", "to_occurrence": 0,
        "relation_text": "father of", "relation_occurrence": 0,
        "from_type": "person", "to_type": "person", "relation_family": "kinship",
        "polarity": "positive", "modality": "asserted", "quotation": False,
    }]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    compiler = SemanticCompiler(RootProgram.load(ROOT_V15), tmp_path, encoder=encoder,
                                transport=lambda *_: response("submit_segment_semantics", value, "MiniMax-M2.7"))
    result = compiler.compile_document(source(text))
    assert result.disposition == "compiled"
    assert result.segments[0].context[0].text == "father of"
    assert result.segments[0].relation_families == ("kinship",)


def test_v11_compiler_accepts_the_root_selected_model(tmp_path, monkeypatch) -> None:
    root = RootProgram.load(ROOT_V11)
    value = {"segments": [{"relations": []}, {"relations": [{
        "inbound_origin": "document_anchor", "inbound_text": "Aster Relay",
        "outbound_origin": "segment", "outbound_text": "Bronze Gate",
        "relation_family": "causal", "polarity": "positive", "modality": "asserted",
        "quotation": False, "confidence": 1.0, "ambiguity": "none", "object_type": "entity",
    }]}]}
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    item = SourceEnvelope.from_text(tenant_id="local", reality_id="default", source_id="doc:v11",
                                    tier="weight", text="Aster Relay\nAster Relay transfers control to Bronze Gate.",
                                    document_anchor_text="Aster Relay")
    compiler = SemanticCompiler(root, tmp_path, encoder=encoder,
                                transport=lambda *_: response("submit_segment_semantics", value, root.model))
    result = compiler.compile_document(item)
    assert result.segments[1].directional_evidence_eligible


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


def test_v7_compact_positional_semantics_keep_structure_local(tmp_path, monkeypatch) -> None:
    text = (
        "If condition alpha is present, state beta follows.\n"
        "If state beta is present, state gamma follows."
    )
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    seen = []

    def transport(payload, _key):
        input_value = json.loads(payload["messages"][1]["content"])
        seen.append(input_value)
        return response("submit_segment_semantics", {"segments": [
            {"relations": [{
                "inbound_text": "condition alpha is present", "outbound_text": "state beta follows",
                "inbound_identity_text": "condition alpha", "outbound_identity_text": "state beta",
                "relation_family": "conditional", "polarity": "positive", "modality": "conditional",
                "quotation": False, "confidence": 0.99, "ambiguity": "none",
            }]},
            {"relations": [{
                "inbound_text": "state beta is present", "outbound_text": "state gamma follows",
                "inbound_identity_text": "state beta", "outbound_identity_text": "state gamma",
                "relation_family": "conditional", "polarity": "positive", "modality": "conditional",
                "quotation": False, "confidence": 0.99, "ambiguity": "none",
            }]},
        ]})

    compiled = SemanticCompiler(RootProgram.load(ROOT_V7), tmp_path, encoder=encoder, transport=transport).compile_document(source(text))
    assert compiled.disposition == "compiled"
    assert all("segment_id" not in item and set(item) == {"text"} for item in seen[0]["segments"])
    assert compiled.segments[0].outbound_identity_texts == ("state beta",)
    assert len(compiled.segments[0].outbound_identity_keys[0]) == 64


def test_v7_rejects_provider_structure_and_positional_mismatch(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    calls = []

    def transport(_payload, _key):
        calls.append(1)
        return response("submit_segment_semantics", {"segments": [{
            "segment_id": "provider-owned", "relations": [],
        }]})

    compiled = SemanticCompiler(RootProgram.load(ROOT_V7), tmp_path, encoder=encoder, transport=transport).compile_document(source("If condition alpha is present, state beta follows."))
    assert len(calls) == 2
    assert compiled.disposition == "opaque_preserved"
    assert "COMPILER_SCHEMA_INVALID" in compiled.diagnostics


def test_v7_explicit_conditional_derives_identity_locally(tmp_path, monkeypatch) -> None:
    text = "If state minimap-00 is present, state minimap-01 follows."
    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    value = {"segments": [{"relations": [{
        "inbound_text": "minimap-00", "outbound_text": "minimap-01",
        "inbound_identity_text": "state minimap-00", "outbound_identity_text": "state minimap-01",
        "relation_family": "conditional", "polarity": "positive", "modality": "conditional",
        "quotation": False, "confidence": 0.99, "ambiguity": "none",
    }]}]}
    compiled = SemanticCompiler(
        RootProgram.load(ROOT_V7), tmp_path, encoder=encoder,
        transport=lambda *_: response("submit_segment_semantics", value),
    ).compile_document(source(text))
    assert compiled.disposition == "compiled"
    assert compiled.segments[0].inbound_identity_texts == ("state minimap-00",)
    assert compiled.segments[0].outbound_identity_texts == ("state minimap-01",)
