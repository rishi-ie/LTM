from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "Parasite-G2-22" / "src"), str(ROOT / "Parasite" / "src"), str(ROOT / "src")]

from parasite_g2_22 import runner
from parasite_g2_22.backend import ScriptedBackend
from parasite_g2_22.compiler import compile_paragraph, sentence_spans
from parasite_g2_22.contracts import ParagraphRequest
from parasite_g2_22.evaluator import evaluate
from parasite_g2_22.field import MumbraneField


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


def test_challenge_requires_real_independent_panels(tmp_path):
    with pytest.raises(RuntimeError, match="G222_INDEPENDENT_PANEL_MISSING"):
        runner.challenge_build(tmp_path)
