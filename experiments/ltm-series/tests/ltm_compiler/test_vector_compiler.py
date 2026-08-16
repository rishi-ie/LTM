from __future__ import annotations

from pathlib import Path

import numpy as np

from ltm.compiler import RootVectorCompiler, SourceEnvelope
from ltm.compiler.contracts import TokenEncoding
from ltm.compiler.root import compile_root
from topology_field_ir.codec import read_vector_sidecar

from .conftest import checkpoint_manifest_v3, root_document_v3


class FakeEncoder:
    dimension = 4
    model_manifest_sha256 = "b" * 64

    def encode(self, source, _root):
        import re

        offsets = tuple(match.span() for match in re.finditer(r"\S+", source.text))
        rows = np.asarray([
            (index + 1.0, len(source.text[left:right]), left + 1.0, right + 1.0)
            for index, (left, right) in enumerate(offsets)
        ], dtype=np.float32)
        return TokenEncoding(offsets, tuple(range(len(offsets))), rows,
                             self.model_manifest_sha256, 1)


def vector_root_document():
    value = root_document_v3()
    value["profile_id"] = "compiler-vector-test"
    value["compiler"]["revision"] = "root-vector/1"
    value["compiler"]["vector"] = {
        "space_id": "test-minilm/1",
        "dimension": 4,
        "maximum_slots_per_mumbrane": 8,
        "hard_projection": True,
        "m3_enrichment": "disabled",
        "segmentation": "sentence-boundary/1",
    }
    return value


def _compiler(tmp_path: Path):
    root = compile_root(vector_root_document(), checkpoint_manifest_v3())
    return root, RootVectorCompiler(root=root, encoder_model="unused",
                                    artifact_root=tmp_path, encoder=FakeEncoder(),
                                    m3_enrichment="disabled")


def _source(text="alpha implies beta. Unknown nebula?"):
    return SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="turn-1",
                                    tier="request", session_id="main", text=text)


def test_total_vector_compilation_is_grounded_certified_and_deterministic(tmp_path) -> None:
    _root, compiler = _compiler(tmp_path)
    first = compiler.compile(_source())
    second = compiler.compile(_source())
    assert first.evidence_eligible and first.evidence_disposition == "compiled"
    assert first.bundle.fingerprint == second.bundle.fingerprint
    assert first.certificate.fingerprint == second.certificate.fingerprint
    assert len(first.bundle.mumbranes) == 2
    assert first.bundle.relations and first.bundle.relations[0].operator == "implies"
    assert first.bundle.opaque_ranges == ((5, 14), (18, 35))
    assert first.symbolic_projection.structurally_valid
    assert first.symbolic_projection.activation_eligible
    assert all(mumbrane.slots for mumbrane in first.bundle.mumbranes)
    for mumbrane in first.bundle.mumbranes:
        for vector in (mumbrane.address_vector, mumbrane.content_vector,
                       *(slot.vector for slot in mumbrane.slots)):
            row = read_vector_sidecar(Path(first.sidecar_path), vector.sidecar_sha256,
                                      vector.row_index, vector.row_sha256)
            assert np.isclose(np.linalg.norm(row), 1.0)


def test_unknown_text_compiles_as_opaque_vector_evidence(tmp_path) -> None:
    _root, compiler = _compiler(tmp_path)
    result = compiler.compile(_source("Nebula garden"))
    assert result.evidence_eligible
    assert len(result.bundle.mumbranes) == 1
    assert result.bundle.mumbranes[0].opaque
    assert result.bundle.opaque_ranges == ((0, 13),)
    assert result.symbolic_projection.disposition == "provisional"
    assert not result.activation_eligible


def test_m3_enrichment_failure_preserves_local_compilation(tmp_path) -> None:
    class FailedM3:
        fingerprint = "failed-m3"

        def build_candidates(self, *_args):
            raise RuntimeError("transport unavailable")

    root = compile_root(vector_root_document(), checkpoint_manifest_v3())
    compiler = RootVectorCompiler(root=root, encoder_model="unused", artifact_root=tmp_path,
                                  encoder=FakeEncoder(), m3_backend=FailedM3(),
                                  m3_enrichment="best_effort")
    result = compiler.compile(_source("alpha"))
    assert result.evidence_eligible
    assert "M3_BEST_EFFORT_FAILED" in str(result.ledger.entries)


def test_empty_source_and_sidecar_tampering_fail_closed(tmp_path) -> None:
    root, compiler = _compiler(tmp_path)
    empty = SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="empty",
                                     tier="request", session_id="main", text="   ")
    assert compiler.compile(empty).evidence_disposition == "quarantined"
    weight = SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="turn-1",
                                      tier="weight", text="alpha")
    result = compiler.compile(weight)
    path = Path(result.sidecar_path)
    path.write_bytes(path.read_bytes() + b"tamper")

    import sys
    sys.path.insert(
        0,
        str(Path(__file__).resolve().parents[4] / "experiments/packages/Parasite-v0.3/src"),
    )
    try:
        from parasite_v03.store import TopologyStore

        store = TopologyStore(tmp_path / "state")
        store.initialize(root={"tenant_id": "test", "reality_id": "test"},
                         root_sha256=root.root_sha256, checkpoint="fixture",
                         primary={"name": "test"}, compiler_mode="vector")
        import pytest
        with pytest.raises(ValueError, match="sidecar hash mismatch"):
            store.preview_evidence(weight, result)
    finally:
        sys.path.pop(0)


def test_vector_parasite_evidence_lifecycle(tmp_path, parasite_path) -> None:
    from parasite_v03.runtime import ParasiteRuntime

    root, compiler = _compiler(tmp_path / "compiler")
    runtime = ParasiteRuntime(tmp_path / "instance", encoder_model="unused",
                              checkpoint="unused", compiler_mode="vector",
                              m3_enrichment="disabled")
    runtime.store.initialize(root={"tenant_id": "test", "reality_id": "test"},
                             root_sha256=root.root_sha256, checkpoint="fixture",
                             primary={"name": "Vector Parasite"}, compiler_mode="vector",
                             m3_enrichment="disabled")
    runtime._root_program = root
    runtime._compiler = compiler
    result = runtime.turn(text="alpha implies beta", session_id="a", turn_id="turn-a")
    assert result["compilation"]["evidence_eligible"]
    assert result["receipt"]["disposition"] == "evidence_committed"
    assert runtime.inspect("a")["evidence_bundles"] == 1
    assert runtime.inspect("a")["request_evidence_bundles"] == 1
    assert runtime.inspect("b")["evidence_bundles"] == 0
    runtime.clear_session("a")
    assert runtime.inspect("a")["request_evidence_bundles"] == 0
    assert runtime.inspect("a")["evidence_bundles"] == 0

    weight = SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="weight-1",
                                      tier="weight", text="alpha")
    artifact = compiler.compile(weight)
    token = runtime.store.preview_evidence(weight, artifact)
    assert runtime.store.confirm(token)["disposition"] == "evidence_committed"
    assert runtime.inspect()["evidence_bundles"] == 1
    restarted = ParasiteRuntime(tmp_path / "instance", encoder_model="unused",
                                checkpoint="unused")
    assert restarted.compiler_mode == "vector"
    assert restarted.m3_enrichment == "disabled"
    assert restarted.inspect()["evidence_bundles"] == 1
