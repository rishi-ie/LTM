from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "experiments/packages/Parasite-G2-20" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from parasite_g2_20.compiler import compile_paragraph, sentence_spans
from parasite_g2_20.contracts import ParagraphRequest
from parasite_g2_20.evaluator import gold_for
from parasite_g2_20.field import PropositionField


def request(text: str) -> ParagraphRequest:
    return ParagraphRequest("t", "r", "s", hashlib.sha256(text.encode()).hexdigest(), text)


def test_sentence_spans_and_source_fidelity():
    text = "Mira arrived. The report supports the claim that the sample was stable."
    spans = sentence_spans(text)
    assert [text[a:b] for a, b in spans] == ["Mira arrived.", "The report supports the claim that the sample was stable."]
    result = compile_paragraph(request(text), attention=None, repository_root=ROOT)
    assert result.disposition == "accept"
    assert all(text[p.start:p.end] == p.text for p in result.propositions)
    assert result.encoder_forwards == 1


def test_bad_source_hash_quarantines():
    text = "A fact."
    bad = ParagraphRequest("t", "r", "s", "0" * 64, text)
    result = compile_paragraph(bad, attention=None, repository_root=ROOT)
    assert result.disposition == "quarantine"
    assert "SOURCE_HASH_MISMATCH" in result.failures


def test_field_atomic_replay(tmp_path):
    text = "A fact."
    result = compile_paragraph(request(text), attention=None, repository_root=ROOT)
    field = PropositionField(tmp_path)
    field.commit(request(text), result)
    first = field.read()
    assert first["transactions"][0]["compilation"]["source_hash"] == request(text).source_hash
    assert field.read() == json.loads(json.dumps(first))


def test_independent_gold_does_not_import_runtime_compiler():
    text = "The report supports the claim that the sample was stable."
    row = {"source_id": "x", "text": text}
    gold = gold_for(row)
    assert gold["direct_relations"][0]["operator"] == "supports"
    assert "parasite_g2_20.compiler" not in gold_for.__globals__
