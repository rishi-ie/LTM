from __future__ import annotations

from dataclasses import replace

import pytest

from ltm.compiler.compiler import NaturalLanguageCompiler
from ltm.compiler.contracts import (
    CandidateIR,
    ScoreBreakdown,
    SourceGrounding,
    SourceSegment,
    SpanHypothesis,
    TypedSpanHypothesis,
    digest,
)
from ltm.compiler.decoder import BoundedExactDecoder
from ltm.compiler.materialize import MaterializedTopology, RootValidator
from ltm.compiler.root import compile_root

from .conftest import checkpoint_manifest, root_document


def test_root_index_is_replayable_and_fingerprinted(tmp_path) -> None:
    first = compile_root(root_document(), checkpoint_manifest(), destination=tmp_path / "root")
    second = compile_root(root_document(), checkpoint_manifest())
    assert first.root_sha256 == second.root_sha256
    assert first.mumbrane_program.archive_sha256 == second.mumbrane_program.archive_sha256
    changed = checkpoint_manifest(); changed["semantic_vectors"]["node:fact"] = (1.0, 0.5, 0.25, 0.125)
    assert compile_root(root_document(), changed).root_sha256 != first.root_sha256


@pytest.mark.parametrize("mutate,code", [
    (lambda root: root["compiler"].update(unexpected=True), "ROOT_COMPILER_FIELD_UNKNOWN"),
    (lambda root: root["compiler"]["types"]["fact"].update(parents=["fact"]), "ROOT_TYPE_INHERITANCE_INVALID"),
    (lambda root: root["compiler"]["attention"].update(maximum_decoder_states=0), "ROOT_RESOURCE_LIMIT_INVALID"),
])
def test_root_rejects_invalid_contracts(mutate, code) -> None:
    document = root_document(); mutate(document)
    with pytest.raises(ValueError, match=code):
        compile_root(document, checkpoint_manifest())


def test_deterministic_compiler_is_canonical_and_certified(root, source) -> None:
    compiler = NaturalLanguageCompiler(root=root)
    first = compiler.compile(source)
    second = compiler.compile(source)
    assert first.disposition == "accepted"
    assert first.activation_eligible and first.certificate and first.certificate.valid
    assert first.nodes and first.relations
    assert first.transaction_id == second.transaction_id
    assert first.topology_fingerprint == second.topology_fingerprint
    assert first.ledger.fingerprint == second.ledger.fingerprint
    decisions = {(entry.stage, entry.decision) for entry in first.ledger.entries}
    assert ("decode", "proven") in decisions
    assert ("validate", "certified") in decisions
    assert all(node.attr("evidence_refs") for node in first.nodes)


def test_unknown_policy_only_commits_closed_subset(source) -> None:
    root = compile_root(root_document(unknown_policy="opaque"), checkpoint_manifest())
    result = NaturalLanguageCompiler(root=root).compile(source)
    assert result.disposition == "accepted"
    text = replace(source, content=b"alpha implies beta. unresolved text", source_sha256=digest(b"alpha implies beta. unresolved text"))
    partial = NaturalLanguageCompiler(root=root).compile(text)
    assert partial.disposition == "accepted_closed_subset"
    reject = compile_root(root_document(unknown_policy="reject"), checkpoint_manifest())
    assert NaturalLanguageCompiler(root=reject).compile(text).disposition == "clarification_required"


def test_decoder_fails_closed_when_the_search_bound_is_hit(root, source) -> None:
    grounding = SourceGrounding(source.source_id, source.source_sha256, (SourceSegment(0, 5, 0, 1),), "alpha", "alpha", source.text)
    span = SpanHypothesis("span", grounding, ())
    score = ScoreBreakdown(calibrated=1.0, threshold=0.9, margin=0.1, backend="fixture")
    typed = TypedSpanHypothesis("typed", "span", "fact", score)
    candidates = CandidateIR("candidate-ir/2", source.source_sha256, root.root_sha256, "fixture", (span,), (typed,), (), (), ())
    tiny_root = replace(root, limits=replace(root.limits, maximum_decoder_states=1))
    decoded = BoundedExactDecoder().decode(candidates, tiny_root)
    assert not decoded.complete
    assert decoded.unresolved == ("DECODER_STATE_LIMIT_EXCEEDED",)


def test_validator_rejects_tampered_topology(root, source) -> None:
    compiler = NaturalLanguageCompiler(root=root)
    artifact = compiler.compile(source)
    assert artifact.certificate
    bad_relation = replace(artifact.relations[0], arguments=artifact.relations[0].arguments[:1])
    with pytest.raises(ValueError, match="wrong arity"):
        RootValidator().validate(root, CandidateIR("candidate-ir/2", source.source_sha256, root.root_sha256,
                                                   artifact.backend_fingerprint, (), (), (), (), ()),
                                 # The certificate only comes after materialization; this verifies the independent G1 gate.
                                 type("Decoded", (), {"complete": True})(),
                                 MaterializedTopology(artifact.nodes, (bad_relation,), ()),
                                 MaterializedTopology(artifact.persistent_nodes, (), ()))
