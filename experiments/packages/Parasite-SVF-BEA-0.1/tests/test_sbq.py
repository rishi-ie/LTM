from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
from parasite_v1.bea.contracts import BEARoot
from test_svf import FakeEncoder, root

from parasite_svf.compiler import compile_field_sbq, pool_vector, relation_geometry
from parasite_svf.contracts import ProjectionHeadManifest, SourceEnvelope, bytes_digest, digest
from parasite_svf.head import FrozenHead
from parasite_svf.sbq_runtime import make_request, project, run_program
from parasite_svf.sbq_verify import verify_projection


def zero_head() -> FrozenHead:
    dimension, hidden = 1548, 256
    arrays = (
        np.ones(dimension), np.zeros(dimension), np.zeros((hidden, dimension)),
        np.zeros(hidden), np.zeros((4, hidden)), np.zeros(4),
    )
    blob = b"".join(np.asarray(item, dtype="<f4").tobytes() for item in arrays)
    base = ProjectionHeadManifest(
        "", ("same_meaning", "entails", "contradicts", "unrelated"), dimension, hidden,
        20260818, "a"*64, "b"*64, bytes_digest(blob), 1.0, 0.5,
    )
    manifest = replace(base, manifest_sha256=digest(("sbq-head/1", base.payload())))
    return FrozenHead(manifest, arrays)


def test_canonical_pool_and_geometry():
    rows = np.eye(3, 384, dtype="<f4")
    assert pool_vector(rows).dtype == np.dtype("<f4")
    g, a = relation_geometry(rows)
    assert np.array_equal(g, g.T)
    assert np.allclose(np.diag(g), 1.0)
    assert np.allclose(a.sum(axis=1), 1.0)


def test_exhaustive_projection_bea_verification_and_replay():
    sources = (
        SourceEnvelope("a", b"The gate is active.", "ga"),
        SourceEnvelope("b", b"The gate is not active.", "gb"),
    )
    artifacts, _ = compile_field_sbq(sources, root(), encoder=FakeEncoder())
    subject = next(item for item in artifacts.field.sentences if item.source_id == "a")
    object_ = next(item for item in artifacts.field.sentences if item.source_id == "b")
    head = zero_head()
    request = make_request(artifacts, head, subject.sentence_id, object_.sentence_id,
                           "Do these contradict?", "case")
    question = np.zeros(384); question[0] = 1.0
    repo = Path(__file__).resolve().parents[4]
    bea_root = BEARoot.load(repo / "runtime/config/root-v19.json")
    program, field, bea_request = project(artifacts, request, head, question, bea_root)
    assert program.evaluated_pair_count == 2
    certificate = verify_projection(
        artifacts, request, head, question, program, field, bea_request
    )
    assert certificate.verified
    result = run_program("case", "contradicts", program, certificate, field, bea_request, bea_root)
    assert result.selected_relation == "contradicts"
    assert result.equilibrium_verified and result.replay_equal
