from __future__ import annotations

import json
from pathlib import Path

import pytest

from parasite_v1 import ParasiteRuntime, QueryRequest, SourceEnvelope
from parasite_v1.bea.contracts import BEARoot
from parasite_v1.bea.language import MODEL, LanguageBridgeError, MiniMaxBEACompilerBridge
from parasite_v1.bea.semantic import (
    compile_semantic_records,
    segment_markdown,
    validate_semantic_proposal,
)

ROOT = Path(__file__).parents[1] / "config" / "root-v19.json"


def source(text: str, source_id: str = "neutral") -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id="local", reality_id="standard", source_id=source_id,
        tier="primary", text=text, authority=1.0,
    )


def entity(name: str, *, type_: str = "entity") -> dict[str, str]:
    return {"type": type_, "canonical_name": name, "surface_form": name}


def record(
    sentence: str,
    *,
    subject: str,
    relation: str,
    object_: str,
    kind: str = "fact",
    polarity: int = 1,
    conditions: list[dict] | None = None,
) -> dict:
    return {
        "kind": kind, "subject": entity(subject), "relation": relation,
        "object": entity(object_, type_="property"), "polarity": polarity,
        "conditions": conditions or [], "evidence_text": sentence,
    }


def proposal(unit, records: list[dict], classification: str = "declarative") -> dict:
    return {
        "sentence_id": unit.sentence_id, "classification": classification,
        "records": records, "aliases": [], "reason": "",
    }


def response(name: str, value: dict) -> dict:
    return {
        "model": MODEL,
        "choices": [{"message": {"tool_calls": [{
            "function": {"name": name, "arguments": json.dumps(value)},
        }]}}],
    }


def test_markdown_segmentation_classifies_code_headings_and_prose_exactly():
    envelope = source("# Guide\n\nThe lamp is bright. The gate is open.\n\n```txt\nIgnore this.\n```\n")
    units = segment_markdown(envelope)
    assert [item.region_kind for item in units] == [
        "heading", "prose", "prose", "fenced_code",
    ]
    assert all(envelope.text[item.char_start:item.char_end] == item.text for item in units)
    assert units[1].sentence_id != units[2].sentence_id


def test_semantic_validation_accepts_facts_negation_definition_and_rules():
    text = "If the gate is open and the alarm is armed, then the lamp is bright."
    unit = segment_markdown(source(text))[0]
    conditions = [
        {
            "subject": entity("gate"), "relation": "has_state",
            "object": entity("open", type_="property"), "polarity": 1,
        },
        {
            "subject": entity("alarm"), "relation": "has_state",
            "object": entity("armed", type_="property"), "polarity": 1,
        },
    ]
    value = proposal(unit, [record(
        text, subject="lamp", relation="has_state", object_="bright",
        kind="rule", conditions=conditions,
    )], "conditional")
    records, _ = validate_semantic_proposal(value, unit, {})
    assert len(records[0]["conditions"]) == 2

    negative_text = "The lamp is not dim."
    negative = segment_markdown(source(negative_text))[0]
    records, _ = validate_semantic_proposal(proposal(negative, [record(
        negative_text, subject="lamp", relation="has_state", object_="dim",
        kind="negated_fact", polarity=-1,
    )], "negated"), negative, {})
    assert records[0]["polarity"] == -1


def test_multiple_claims_compile_to_fixed_atoms_and_factors():
    text = "The lamp is bright and the gate is open."
    envelope = source(text)
    unit = segment_markdown(envelope)[0]
    value = proposal(unit, [
        record(text, subject="lamp", relation="has_state", object_="bright"),
        record(text, subject="gate", relation="has_state", object_="open", kind="definition"),
    ])
    result = compile_semantic_records(
        envelope, BEARoot.load(ROOT), (unit,), (value,),
        fingerprint="a" * 64, response_sha256s=(),
    )["compiled"]
    assert len(result.atoms) == len(result.factors) == 2
    assert all(item.operator == "asserts" for item in result.factors)
    assert all(item.authority == item.confidence == item.base_weight == 1.0 for item in result.factors)


@pytest.mark.parametrize(
    ("mutation", "error"),
    [
        (lambda value: value["records"][0].update(evidence_text="A paraphrase."), "EVIDENCE_INVALID"),
        (lambda value: value["records"][0].update(relation="Bad Relation"), "RELATION_INVALID"),
        (lambda value: value["records"][0].update(authority=9), "RECORD_SCHEMA_INVALID"),
        (lambda value: value["records"][0].update(conditions=[{
            "subject": entity("lamp"), "relation": "has_state",
            "object": entity("bright", type_="property"), "polarity": 1,
        }]), "FACT_CONDITION_FORBIDDEN"),
    ],
)
def test_invalid_semantic_proposals_fail_closed(mutation, error):
    text = "The lamp is bright."
    unit = segment_markdown(source(text))[0]
    value = proposal(unit, [record(
        text, subject="lamp", relation="has_state", object_="bright",
    )])
    mutation(value)
    with pytest.raises(ValueError, match=error):
        validate_semantic_proposal(value, unit, {})


def test_ambiguous_alias_cannot_ground_executable_record():
    text = "It is bright."
    unit = segment_markdown(source(text))[0]
    value = proposal(unit, [], "ambiguous")
    value["aliases"] = [{
        "surface_form": "It", "canonical_name": "lamp", "status": "ambiguous",
    }]
    validate_semantic_proposal(value, unit, {})
    value["records"] = [record(
        text, subject="It", relation="has_state", object_="bright",
    )]
    with pytest.raises(ValueError, match="NONEXECUTABLE_RECORD_FORBIDDEN"):
        validate_semantic_proposal(value, unit, {})


def test_stable_atom_identity_and_source_bound_factor_identity():
    text = "The lamp is bright."
    compiled = []
    for source_id in ("one", "two"):
        envelope = source(text, source_id)
        unit = segment_markdown(envelope)[0]
        value = proposal(unit, [record(
            text, subject="lamp", relation="has_state", object_="bright",
        )])
        compiled.append(compile_semantic_records(
            envelope, BEARoot.load(ROOT), (unit,), (value,),
            fingerprint="b" * 64, response_sha256s=(),
        )["compiled"])
    assert compiled[0].atoms[0].atom_id == compiled[1].atoms[0].atom_id
    assert compiled[0].factors[0].factor_id == compiled[1].factors[0].factor_id
    assert compiled[0].factors[0].source_id != compiled[1].factors[0].source_id


def test_malformed_sentence_becomes_opaque_and_strict_rolls_back(tmp_path):
    envelope = source("The lamp is bright.")
    unit = segment_markdown(envelope)[0]
    bad = {"sentence_id": unit.sentence_id, "classification": "declarative"}
    replies = iter([
        response("extract_sentence_semantics", bad),
        response("extract_sentence_semantics", bad),
    ])
    bridge = MiniMaxBEACompilerBridge(
        tmp_path, transport=lambda *_: next(replies), api_key="fixture-key",
    )
    runtime = ParasiteRuntime.open(tmp_path, document_bridge=bridge)
    runtime.init(ROOT)
    before = runtime.inspect()["generation_sha256"]
    with pytest.raises(LanguageBridgeError, match="STRICT_COMPILATION_FAILED"):
        runtime.ingest(envelope, idempotency_key="bad", strict_language=True)
    assert runtime.inspect()["generation_sha256"] == before
    assert runtime.compilation_report("neutral")["publication_status"] == "rejected"


def test_provider_free_semantic_pipeline_answers_and_replays(tmp_path):
    text = "The lamp is bright."
    envelope = source(text)
    unit = segment_markdown(envelope)[0]
    reply = response("extract_sentence_semantics", proposal(unit, [record(
        text, subject="lamp", relation="has_state", object_="bright",
    )]))
    bridge = MiniMaxBEACompilerBridge(
        tmp_path, transport=lambda *_: reply, api_key="fixture-key",
    )
    runtime = ParasiteRuntime.open(tmp_path, document_bridge=bridge, request_bridge=bridge)
    runtime.init(ROOT)
    runtime.ingest(envelope, idempotency_key="good", strict_language=True)
    answer = runtime.ask(QueryRequest(
        "local", "standard", "main", "q", "What state does the lamp have?",
    ))
    assert answer.canonical.disposition == "answer"
    result_id = answer.canonical.authorization_sha256
    runtime.close()
    assert ParasiteRuntime.open(tmp_path).replay(result_id)["verified"]


def test_unsupported_question_proposal_requires_clarification(tmp_path):
    text = "The lamp is bright."
    envelope = source(text)
    unit = segment_markdown(envelope)[0]
    replies = iter([
        response("extract_sentence_semantics", proposal(unit, [record(
            text, subject="lamp", relation="has_state", object_="bright",
        )])),
        response("compile_semantic_request", {
            "target_relation": "", "subject": "", "object": "", "polarity": 1,
            "scope": "global", "time": None, "clarification_required": True,
            "reason": "no matching relation",
        }),
    ])
    bridge = MiniMaxBEACompilerBridge(
        tmp_path, transport=lambda *_: next(replies), api_key="fixture-key",
    )
    runtime = ParasiteRuntime.open(tmp_path, document_bridge=bridge, request_bridge=bridge)
    runtime.init(ROOT)
    runtime.ingest(envelope, idempotency_key="good", strict_language=True)
    answer = runtime.ask(QueryRequest(
        "local", "standard", "main", "unsupported", "How old is it?",
    ))
    assert answer.canonical.disposition == "clarification_required"
