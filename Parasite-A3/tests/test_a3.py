from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from parasite_a3.adapters import AdapterError, build_adapter
from parasite_a3.contracts import SemanticQuery
from parasite_a3.decoder import refused_similarity, retrieved_result
from parasite_a3.differential import build_fixtures, optimizer_differential, policy_compile_audit
from parasite_a3.embedding import TestEmbedder
from parasite_a3.index import SemanticIndex
from parasite_a3.policy_experiment import frozen_manifest, policy_corpus_build
from parasite_a3.segment import segment_source, source_hash


def test_segmentation_uses_utf8_byte_offsets_and_is_bounded():
    text = "éclair one two\n\n" + "word " * 9
    rows = segment_source(text, max_wordpieces=3)
    assert rows[0][1] == 0
    assert text.encode()[rows[0][1]:rows[0][2]].decode() == rows[0][0]
    assert all(len(row[0].split()) <= 3 for row in rows)


def test_index_filters_reality_and_preserves_generation(tmp_path):
    index = SemanticIndex(tmp_path, TestEmbedder())
    records = index.compile("source:1", "alpha fact", tenant="tenant:1", reality="reality:1") + index.compile("source:2", "alpha other", tenant="tenant:1", reality="reality:2")
    generation = index.commit(records)
    query = SemanticQuery("query:1", "alpha", "tenant:1", "reality:1")
    found = index.retrieve(query)
    assert found and all(item.source_hash == source_hash("alpha fact") for item in found)
    assert found[0].generation == generation
    assert index.load(generation)[0].exact_text == "alpha fact"


def test_query_does_not_mutate_generation(tmp_path):
    index = SemanticIndex(tmp_path, TestEmbedder()); generation = index.commit(index.compile("source:1", "alpha"))
    before = (tmp_path / "generations" / generation / "source-mumbranes.jsonl").read_bytes()
    index.retrieve(SemanticQuery("query:1", "alpha", "default", "standard"))
    assert before == (tmp_path / "generations" / generation / "source-mumbranes.jsonl").read_bytes()


def test_adapter_requires_explicit_registered_adapter():
    source = type("S", (), {"source_hash": "a" * 64, "exact_text": "A is true"})()
    query = SemanticQuery("query:1", "A", "default", "standard", lane="adapter", adapter_id="boolean")
    bundle = build_adapter(query, (source,))
    assert bundle.ephemeral and bundle.factors
    with pytest.raises(AdapterError):
        build_adapter(SemanticQuery("query:2", "A", "default", "standard", lane="adapter", adapter_id="missing"), (source,))


def test_decoder_refuses_similarity_as_proof():
    assert refused_similarity(()).verification_status == "refused"
    assert retrieved_result(()).abstention_reason == "SEMANTIC_RETRIEVAL_ONLY"


def test_policy_and_optimizer_differential_artifacts_are_measured(tmp_path):
    fixture = tmp_path / "fixtures.json"
    policy_report = tmp_path / "policy.jsonl"
    state_report = tmp_path / "states.jsonl"
    assert build_fixtures(fixture)["cases"] == 52
    assert policy_compile_audit(policy_report)["exact"] is True
    result = optimizer_differential(fixture, state_report)
    assert result["cases"] == 52
    assert result["state_agreement"] < 1.0  # unsupported historical policy semantics are reported, never hidden
    assert state_report.read_text().count("case_id") == 52


def test_policy_core_freezes_the_historical_eighty_case_panel(tmp_path):
    frozen = frozen_manifest(tmp_path)
    corpus = policy_corpus_build(tmp_path)
    assert frozen["panel_cases"] == 80
    assert corpus["count"] >= 80
    assert all(len(value) == 64 for value in frozen["hashes"].values())
