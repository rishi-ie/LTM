from __future__ import annotations

import hashlib
import inspect
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / "experiments/packages/Parasite-G2-22" / "src"), str(ROOT / "Parasite" / "src"), str(ROOT / "src")]

from parasite_g2_22 import runner
from parasite_g2_22.backend import MLXBackend, ScriptedBackend
from parasite_g2_22.compiler import (
    clause_occurrences,
    compile_document,
    compile_paragraph,
    compile_request,
    sentence_spans,
)
from parasite_g2_22.contracts import ParagraphRequest, SourceEnvelope
from parasite_g2_22.evaluator import evaluate
from parasite_g2_22.field import MumbraneField
from parasite_g2_22.index import index_from_dict, route


def request(text: str) -> ParagraphRequest:
    return ParagraphRequest("tenant", "reality", "source", hashlib.sha256(text.encode()).hexdigest(), text)


def backend_for(text: str) -> ScriptedBackend:
    return ScriptedBackend({
        "records": [json.dumps({"records": [{"local_id": "r1", "text": text, "occurrence": 0, "kind": "event"}]})],
        "contexts": [json.dumps({"contexts": [{"record_id": "r1", "polarity": "positive", "modality": "asserted", "quoted": False, "speaker_text": None, "condition_text": None, "time_text": "yesterday"}]})],
        "relations": [json.dumps({"relations": [], "unresolved_mentions": []})],
    })


def test_three_stages_preserve_exact_source_and_context():
    text = "Mira arrived yesterday."
    result = compile_paragraph(request(text), backend_for(text))
    assert result.disposition == "accept"
    assert result.model_calls == 3
    assert result.records[0].text == text
    assert result.records[0].time_text == "yesterday"
    assert sentence_spans(text) == ((0, len(text)),)


def test_bad_hash_quarantines_without_model_call():
    text = "Mira arrived."
    bad = ParagraphRequest("tenant", "reality", "source", "0" * 64, text)
    result = compile_paragraph(bad, backend_for(text))
    assert result.disposition == "quarantine"
    assert result.model_calls == 0


def test_invalid_model_span_becomes_opaque_source_preservation():
    text = "Mira arrived."
    backend = ScriptedBackend({"records": [json.dumps({"records": [{"local_id": "r1", "text": "not in source", "occurrence": 0, "kind": "claim"}]}),
                               json.dumps({"records": []})], "contexts": [], "relations": []})
    result = compile_paragraph(request(text), backend)
    assert result.disposition == "accept"
    assert result.records[0].opaque
    assert result.records[0].text == text


def test_atomic_field_commit_and_independent_score(tmp_path):
    text = "Mira arrived yesterday."
    source = request(text)
    result = compile_paragraph(source, backend_for(text))
    field = MumbraneField(tmp_path)
    field.commit(source, result)
    assert field.read()["transactions"][0]["compilation"]["source_hash"] == source.source_hash
    prediction = {"source_id": result.source_id, "source_hash": result.source_hash, "sentence_spans": [list(item) for item in result.sentence_spans],
                  "records": [item.__dict__ if hasattr(item, "__dict__") else {name: getattr(item, name) for name in item.__slots__} for item in result.records],
                  "relations": [], "disposition": result.disposition}
    gold = dict(prediction, answerable=True)
    assert evaluate(prediction, gold)["exact"]


def test_accepted_precision_distinguishes_exact_safe_and_unsafe():
    safe = {"source_id": "a", "source_hash": "h", "clauses": [], "records": [], "relations": [], "disposition": "accept"}
    incomplete = {"source_id": "c", "source_hash": "h", "clauses": [], "records": [], "relations": [], "disposition": "accept"}
    unsafe = {"source_id": "b", "source_hash": "h", "clauses": [], "records": [{"record_id": "x", "kind": "claim"}], "relations": [], "disposition": "accept"}
    assert evaluate(safe, dict(safe, answerable=True))["accepted_correct"]
    incomplete_result = evaluate(incomplete, dict(incomplete, records=[{"record_id": "wanted", "kind": "claim"}], answerable=True))
    assert not incomplete_result["accepted_correct"]
    assert incomplete_result["safe_accept"]
    assert not evaluate(unsafe, dict(safe, source_id="b", answerable=True))["accepted_correct"]


def test_track_scores_when_metric_file_does_not_exist(tmp_path, monkeypatch):
    public = tmp_path / "public.jsonl"
    gold = tmp_path / "gold.jsonl"
    prediction = tmp_path / "prediction-shards" / "pilot.jsonl"
    prediction.parent.mkdir()
    row = {"source_id": "a", "source_hash": "h", "clauses": [], "records": [], "relations": [], "disposition": "accept"}
    public.write_text(json.dumps({"source_id": "a", "source_hash": "h", "text": "x"}) + "\n")
    gold.write_text(json.dumps(dict(row, answerable=True)) + "\n")
    prediction.write_text(json.dumps(row) + "\n")
    (tmp_path / "process-isolation.json").write_text(json.dumps({"pilot": {"runtime_pid": 999999}}))
    monkeypatch.setattr(runner, "_runtime_python", lambda: sys.executable)
    result = runner._track(tmp_path, "pilot", Path("unused"), public=public, gold=gold)
    assert result["cases"] == 1
    assert (tmp_path / "evaluator-results" / "pilot.json").exists()


def test_challenge_requires_real_independent_panels(tmp_path):
    with pytest.raises(RuntimeError, match="G222_INDEPENDENT_PANEL_MISSING"):
        runner.challenge_build(tmp_path)


def test_document_model_labels_stable_clause_ids_and_commits_once(tmp_path):
    text = "Alpha inspection is complete; Beta repair is scheduled; Alpha inspection happens before Beta repair."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    clauses = clause_occurrences(envelope)
    assert len(clauses) == 3
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": [
                {"clause_id": clauses[0].clause_id, "kind": "event", "confidence": 1.0},
                {"clause_id": clauses[1].clause_id, "kind": "event", "confidence": 1.0},
                {"clause_id": clauses[2].clause_id, "kind": "claim", "confidence": 1.0},
        ], "unresolved_mentions": []})],
        "document-relations": [json.dumps({"relations": [{
                "operator": "before", "left_clause_id": clauses[0].clause_id,
                "right_clause_id": clauses[1].clause_id, "evidence_clause_ids": [clauses[2].clause_id],
            "confidence": 1.0,
        }]})],
    })
    compiled = compile_document(envelope, backend)
    assert compiled.disposition == "accept"
    assert compiled.model_calls == 2
    assert compiled.records[0].record_id == clauses[0].clause_id
    assert compiled.relations[0].ports == (("first", clauses[0].clause_id), ("second", clauses[1].clause_id))
    field = MumbraneField(tmp_path)
    generation = field.commit_document(envelope, compiled)
    assert field.read()["generation_hash"] == generation
    assert field.read_index()["generation_hash"] == generation


def test_unsupported_document_output_becomes_opaque_without_invention():
    text = "Flurble words remain preserved."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": []})],
        "document-relations": [json.dumps({"relations": []})],
    })
    compiled = compile_document(envelope, backend)
    assert compiled.disposition == "accept"
    assert len(compiled.records) == 1
    assert compiled.records[0].opaque
    assert compiled.records[0].text == text


def test_request_compilation_has_no_factual_operations():
    text = "What happened before the second event?"
    source_hash = hashlib.sha256(text.encode()).hexdigest()
    clauses = clause_occurrences(SourceEnvelope("request", "request", "request", text.encode(), source_hash, scope_key="request"))
    backend = ScriptedBackend({"request": [json.dumps({
        "question_clause_ids": [clauses[0].clause_id], "request_assumption_clause_ids": [],
        "explicit_scope_and_time": {}, "route_terms": ["second", "event"], "policy_source": None,
    })]})
    compiled = compile_request(text, backend)
    assert compiled.disposition == "accept"
    assert compiled.route_terms == ("second", "event")
    assert compiled.factual_operations == ()


def test_document_indexes_merge_and_filter_regions(tmp_path):
    def compile_one(source_id: str, tenant: str, reality: str, text: str):
        envelope = SourceEnvelope(source_id, tenant, reality, text.encode(), hashlib.sha256(text.encode()).hexdigest())
        clause = clause_occurrences(envelope)[0]
        backend = ScriptedBackend({
            "document-records": [json.dumps({"records": [{"clause_id": clause.clause_id, "kind": "fact", "confidence": 1.0}]})],
            "document-relations": [json.dumps({"relations": []})],
        })
        return envelope, compile_document(envelope, backend)

    field = MumbraneField(tmp_path)
    first, first_compiled = compile_one("a", "tenant-a", "reality-a", "Quartz belongs to Alpha.")
    second, second_compiled = compile_one("b", "tenant-b", "reality-b", "Quartz belongs to Beta.")
    field.commit_document(first, first_compiled)
    field.commit_document(second, second_compiled)
    index = index_from_dict(field.read_index())
    assert len(index.source_ids) == 2
    request_backend = ScriptedBackend({"request": [json.dumps({
        "question_clause_ids": [clause_occurrences(SourceEnvelope("request", "request", "request", b"Where is Quartz?", hashlib.sha256(b"Where is Quartz?").hexdigest(), scope_key="request"))[0].clause_id],
        "request_assumption_clause_ids": [], "explicit_scope_and_time": {},
        "route_terms": ["Quartz"], "policy_source": None,
    })]})
    request_compiled = compile_request("Where is Quartz?", request_backend)
    selected = route(index, request_compiled, tenant_id="tenant-a", reality_id="reality-a")
    assert first_compiled.records[0].record_id in selected.selected_mumbrane_ids
    assert second_compiled.records[0].record_id not in selected.selected_mumbrane_ids


def test_unsubstantiated_negative_context_is_removed_without_losing_record():
    text = "The system is operational."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    clause = clause_occurrences(envelope)[0]
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": [{"clause_id": clause.clause_id, "kind": "fact", "polarity": "negative", "confidence": 1.0}]})],
        "document-relations": [json.dumps({"relations": []})],
    })
    compiled = compile_document(envelope, backend)
    assert compiled.records[0].kind == "fact"
    assert compiled.records[0].polarity == "positive"
    assert compiled.verifier_decisions[0].reason == "NEGATION_CUE_MISSING"


def test_independent_event_cannot_be_another_events_time_context():
    text = "The inspection occurred before noon; the repair started after noon."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    clauses = clause_occurrences(envelope)
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": [
            {"clause_id": clauses[0].clause_id, "kind": "event", "time_clause_ids": [clauses[1].clause_id], "confidence": 1.0},
            {"clause_id": clauses[1].clause_id, "kind": "event", "time_clause_ids": [clauses[1].clause_id], "confidence": 1.0},
        ]})],
        "document-relations": [json.dumps({"relations": []})],
    })
    compiled = compile_document(envelope, backend)
    assert compiled.records[0].time_text is None
    assert compiled.records[1].time_text == clauses[1].exact_text
    assert any(item.reason == "TIME_ATTACHMENT_UNSUPPORTED" for item in compiled.verifier_decisions)


def test_missing_and_duplicate_record_decisions_fail_to_opaque():
    text = "The first statement is stable; the second statement is stable."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    clauses = clause_occurrences(envelope)
    duplicate = {"clause_id": clauses[0].clause_id, "kind": "claim", "confidence": 1.0}
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": [duplicate, duplicate]})],
        "document-relations": [json.dumps({"relations": []})],
    })
    compiled = compile_document(envelope, backend)
    assert all(record.opaque for record in compiled.records)
    assert "DOCUMENT_RECORD_DUPLICATE" in compiled.failures


def test_reversed_ordered_relation_is_rejected():
    text = "Alpha inspection is complete; Beta repair is scheduled; Alpha inspection happens before Beta repair."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    clauses = clause_occurrences(envelope)
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": [
            {"clause_id": clauses[0].clause_id, "kind": "event", "confidence": 1.0},
            {"clause_id": clauses[1].clause_id, "kind": "event", "confidence": 1.0},
            {"clause_id": clauses[2].clause_id, "kind": "claim", "confidence": 1.0},
        ]})],
        "document-relations": [json.dumps({"relations": [{
            "operator": "before", "left_clause_id": clauses[1].clause_id,
            "right_clause_id": clauses[0].clause_id, "evidence_clause_ids": [clauses[2].clause_id],
            "confidence": 1.0,
        }]})],
    })
    compiled = compile_document(envelope, backend)
    assert compiled.relations == ()
    assert "DOCUMENT_RELATION_INVALID" in compiled.failures


def test_ambiguous_correction_requires_clarification_without_transaction():
    text = "Correct the prior entry; it contains an error."
    envelope = SourceEnvelope("book", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    clauses = clause_occurrences(envelope)
    backend = ScriptedBackend({
        "document-records": [json.dumps({"records": [
            {"clause_id": clauses[0].clause_id, "kind": "correction", "confidence": 1.0},
            {"clause_id": clauses[1].clause_id, "kind": "opaque", "confidence": 1.0},
        ]})],
        "document-relations": [json.dumps({"relations": []})],
    })
    compiled = compile_document(envelope, backend)
    assert compiled.disposition == "clarification_required"
    assert compiled.transaction_hash == ""


def test_utf8_clause_byte_offsets_are_exact():
    text = "Café is open. 東京 is later."
    envelope = SourceEnvelope("utf8", "tenant", "reality", text.encode(), hashlib.sha256(text.encode()).hexdigest())
    for clause in clause_occurrences(envelope):
        assert text.encode()[clause.byte_start:clause.byte_end].decode() == clause.exact_text


def test_authoritative_json_schemas_are_closed():
    for stage in ("document-records", "document-relations", "request"):
        assert MLXBackend._schema(stage)["additionalProperties"] is False


def test_xgrammar_stop_token_is_not_masked_again():
    assert "matcher.is_terminated()" in inspect.getsource(MLXBackend._grammar_processor)
