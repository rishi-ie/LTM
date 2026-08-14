from __future__ import annotations

from ltm.compiler.compiler import NaturalLanguageCompiler
from ltm.compiler.contracts import SourceEnvelope
from ltm.compiler.root import compile_root

from .conftest import checkpoint_manifest_v3, root_document_v3


def test_v3_unknown_source_is_certified_provisional_carrier() -> None:
    root = compile_root(root_document_v3(), checkpoint_manifest_v3())
    source = SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="turn-1", tier="request", session_id="main", text="Could you explain nebula gardening?")
    first = NaturalLanguageCompiler(root=root).compile(source)
    second = NaturalLanguageCompiler(root=root).compile(source)
    assert first.disposition == "provisional"
    assert first.structurally_valid and not first.activation_eligible and first.field_lane == "provisional"
    assert len(first.nodes) == 1 and first.nodes[0].kind.value == "conversation_turn"
    assert first.nodes[0].attr("opaque") is True
    assert first.opaque_spans == ((0, len(source.text)),)
    assert not first.persistent_nodes and not first.persistent_relations
    assert first.topology_fingerprint == second.topology_fingerprint


def test_v3_weight_carrier_is_not_persistable() -> None:
    root = compile_root(root_document_v3(), checkpoint_manifest_v3())
    source = SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="weight-1", tier="weight", text="A private and uncertain observation.")
    result = NaturalLanguageCompiler(root=root).compile(source)
    assert result.disposition == "provisional"
    assert result.nodes[0].kind.value == "provenance_artifact"
    assert not result.persistent_nodes


def test_v3_rejects_missing_fallback_contract() -> None:
    document = root_document_v3()
    del document["compiler"]["fallback_carriers"]
    try:
        compile_root(document, checkpoint_manifest_v3())
    except ValueError as error:
        assert str(error) == "ROOT_FALLBACK_CARRIERS_INVALID"
    else:
        raise AssertionError("v3 root accepted without fallback carriers")


def test_v3_rejects_v2_checkpoint_schema() -> None:
    from .conftest import checkpoint_manifest
    try:
        compile_root(root_document_v3(), checkpoint_manifest())
    except ValueError as error:
        assert str(error) == "ROOT_V3_CHECKPOINT_REQUIRED"
    else:
        raise AssertionError("v3 root accepted a v2 checkpoint")
