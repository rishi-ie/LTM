from dataclasses import replace
from pathlib import Path

import pytest
from parasite_v1.bea.contracts import BEARoot

from parasite_svf.contracts import SourceEnvelope
from parasite_svf.odq_bea import (
    compile_dimensional_field,
    execute,
    load_compiler,
    make_request,
    materialize,
)
from parasite_svf.odq_bea_verify import verify_projection

REPO = Path(__file__).resolve().parents[4]
ODQ = Path(__file__).resolve().parents[1] / "var/odq-1-r1"


def _run(texts, subject=0, object_=1, groups=None):
    groups = groups or [f"g{index}" for index in range(len(texts))]
    envelopes = tuple(
        SourceEnvelope(f"s{index}", text.encode(), groups[index])
        for index, text in enumerate(texts)
    )
    compiler = load_compiler(ODQ)
    field = compile_dimensional_field(envelopes, compiler)
    by_source = {item.source_id: item.sentence_id for item in field.sentences}
    request = make_request(field, "test", by_source[f"s{subject}"], by_source[f"s{object_}"])
    root = BEARoot.load(REPO / "runtime/config/root-v19.json")
    program, bea_field, bea_request = materialize(field, request, root)
    projection = verify_projection(
        envelopes,
        compiler.manifest,
        compiler.to_bytes(),
        field,
        request,
        program,
        bea_field,
        bea_request,
    )
    return execute("test", program, projection, bea_field, bea_request, root), (
        field,
        request,
        program,
        projection,
        bea_field,
        bea_request,
        envelopes,
        compiler,
        root,
    )


def test_unified_direct_transitive_unknown_tension_and_replay():
    direct, _ = _run(("Ada is both poet and baker.", "Ada is poet."))
    assert (direct.selected_relation, direct.disposition, direct.replay_equal) == (
        "entails",
        "answer",
        True,
    )
    transitive, state = _run(
        ("Ada is poet.", "Ada is reviewed.", "Every poet is baker.", "Every baker is reviewed.")
    )
    assert (transitive.selected_relation, transitive.disposition) == ("entails", "answer")
    assert any(factor.operator == "all_implies" for factor in state[4].factors)
    unknown, _ = _run(("Ada is poet.", "Ada is quantum-zorb."))
    assert (unknown.selected_relation, unknown.disposition) == (None, "unknown")
    tension, _ = _run(
        ("Ada is poet.", "Ada is baker.", "Every poet is baker.", "Ada is not baker.")
    )
    assert (tension.selected_relation, tension.disposition) == ("entails", "tension")


def test_direction_cycle_duplicate_normalization_and_corruption():
    reverse, _ = _run(("Ada is poet.", "Ada is both poet and baker."))
    assert (reverse.selected_relation, reverse.disposition) == (None, "unknown")
    result, state = _run(
        ("Ada is poet.", "Ada is baker.", "Every poet is baker.", "Every poet is baker."),
        groups=("a", "b", "same", "same"),
    )
    assert result.selected_relation == "entails"
    field, request, program, _projection, bea_field, bea_request, envelopes, compiler, _root = state
    corrupt = replace(program, program_sha256="0" * 64)
    rejected = verify_projection(
        envelopes,
        compiler.manifest,
        compiler.to_bytes(),
        field,
        request,
        corrupt,
        bea_field,
        bea_request,
    )
    assert not rejected.verified
    cyclic = tuple(
        SourceEnvelope(f"c{i}", text.encode(), f"cg{i}")
        for i, text in enumerate(
            ("Ada is poet.", "Ada is baker.", "Every poet is baker.", "Every baker is poet.")
        )
    )
    cyclic_field = compile_dimensional_field(cyclic, compiler)
    ids = {item.source_id: item.sentence_id for item in cyclic_field.sentences}
    cyclic_request = make_request(cyclic_field, "cycle", ids["c0"], ids["c1"])
    with pytest.raises(ValueError, match="ODQ_BEA_UNSUPPORTED_CYCLE"):
        materialize(cyclic_field, cyclic_request, state[-1])
