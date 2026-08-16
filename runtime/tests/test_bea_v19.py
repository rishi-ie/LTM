from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from parasite_v1 import ParasiteRuntime, SourceEnvelope
from parasite_v1.bea.solver import solve
from parasite_v1.bea.verifier import verify

ROOT = Path(__file__).parents[1] / "config" / "root-v19.json"


def _runtime(tmp_path, **options):
    runtime = ParasiteRuntime.open(tmp_path, **options)
    runtime.init(ROOT)
    return runtime


def _line(**value):
    return json.dumps(value, separators=(",", ":"))


def _atom(atom_id, predicate, arguments, text):
    return _line(
        type="atom", id=atom_id, predicate=predicate, arguments=arguments, sort="Prop", text=text
    )


def _factor(factor_id, operator, inputs, atom_id, polarity=1, confidence=1.0, weight=1.0):
    return _line(
        type="factor",
        id=factor_id,
        operator=operator,
        inputs=inputs,
        outcome={"atom": atom_id, "polarity": polarity},
        confidence=confidence,
        weight=weight,
    )


def _ingest(runtime, source_id, lines, *, scope="global", valid_from=None, valid_to=None):
    source = SourceEnvelope.from_text(
        tenant_id="local",
        reality_id="standard",
        source_id=source_id,
        tier="primary",
        text="\n".join(lines),
        media_type="application/x-parasite-field-ndjson",
        authority=1.0,
        scope_id=scope,
        valid_from=valid_from,
        valid_to=valid_to,
    )
    return runtime.ingest(source, idempotency_key=f"ingest:{source_id}")


def _request(
    runtime,
    predicate,
    arguments,
    *,
    request_id="q",
    scope="global",
    valid_at=None,
    clamps=(),
    policy=(),
):
    return runtime.prepare_request(
        {
            "schema": "parasite-request/1",
            "target": {"predicate": predicate, "arguments": list(arguments), "sort": "Prop"},
            "clamps": list(clamps),
            "scope_id": scope,
            "valid_at": valid_at,
            "policy": list(policy),
            "maximum_sweeps": 256,
        },
        request_id=request_id,
        session_id="main",
    )


def test_direct_composition_certificate_and_provider_free_replay(tmp_path):
    runtime = _runtime(tmp_path)
    _ingest(
        runtime,
        "facts",
        [
            _atom("a", "state", ["seed", "ready"], "The seed is ready."),
            _atom("b", "state", ["result", "complete"], "The result is complete."),
            _factor("assert-a", "asserts", [], "a"),
        ],
    )
    _ingest(
        runtime,
        "rules",
        [
            _factor("a-implies-b", "all_implies", [{"atom": "a", "polarity": 1}], "b"),
        ],
    )
    assert (
        json.loads(next((tmp_path / "bea" / "compiled").glob("*.json")).read_text())["revision"]
        == "compiled-source/2"
    )
    generation_record = json.loads(
        next((tmp_path / "bea" / "generations").glob("*.json")).read_text()
    )
    assert generation_record["revision"] == "field-generation/2"
    generation = runtime.inspect()["generation_sha256"]
    answer = runtime.ask_program(_request(runtime, "state", ["result", "?answer"]))

    assert answer.canonical.disposition == "answer"
    assert answer.response.response_text == "The result is complete."
    assert answer.certificate.verified
    assert answer.certificate.objective == 0.0
    assert set(answer.certificate.selected.supporting_factor_ids) == {"assert-a", "a-implies-b"}
    assert set(answer.certificate.decisive_factor_ids) == {"assert-a", "a-implies-b"}
    assert all(
        next_step.objective <= step.objective + 1e-10
        for step, next_step in zip(answer.certificate.trajectory, answer.certificate.trajectory[1:])
    )
    assert runtime.inspect()["generation_sha256"] == generation
    assert runtime.replay(answer.canonical.authorization_sha256)["verified"]
    assert runtime.certificate(answer.canonical.authorization_sha256)["verified"]
    runtime.close()
    reopened = ParasiteRuntime.open(tmp_path)
    assert reopened.verify()["verified"]
    assert reopened.replay(answer.canonical.authorization_sha256)["verified"]


def test_tension_alternatives_unknown_scope_time_and_conjunction(tmp_path):
    runtime = _runtime(tmp_path)
    _ingest(
        runtime,
        "base",
        [
            _atom("claim", "status", ["system", "safe"], "The system is safe."),
            _atom("blue", "color", ["object", "blue"], "The object is blue."),
            _atom("green", "color", ["object", "green"], "The object is green."),
            _atom("missing", "status", ["missing", "true"], "Missing premise."),
            _atom("derived", "status", ["derived", "true"], "Derived conclusion."),
            _factor("safe-positive", "asserts", [], "claim", 1),
            _factor("blue-fact", "asserts", [], "blue", 1),
            _factor("green-fact", "asserts", [], "green", 1),
            _factor(
                "needs-missing",
                "all_implies",
                [
                    {"atom": "claim", "polarity": 1},
                    {"atom": "missing", "polarity": 1},
                ],
                "derived",
                1,
            ),
        ],
    )
    _ingest(runtime, "opposition", [_factor("safe-negative", "asserts", [], "claim", -1)])
    _ingest(
        runtime,
        "secret",
        [
            _atom("secret-atom", "secret", ["code", "seven"], "The code is seven."),
            _factor("secret-fact", "asserts", [], "secret-atom", 1),
        ],
        scope="private",
    )
    _ingest(
        runtime,
        "timed",
        [
            _atom("timed-atom", "window", ["offer", "open"], "The offer is open."),
            _factor("timed-fact", "asserts", [], "timed-atom", 1),
        ],
        valid_from=10,
        valid_to=20,
    )

    assert (
        runtime.ask_program(
            _request(runtime, "status", ["system", "safe"], request_id="tension")
        ).canonical.disposition
        == "tension"
    )
    assert (
        runtime.ask_program(
            _request(runtime, "color", ["object", "?answer"], request_id="alts")
        ).canonical.disposition
        == "alternatives"
    )
    assert (
        runtime.ask_program(
            _request(runtime, "status", ["derived", "true"], request_id="missing")
        ).canonical.disposition
        == "unknown"
    )
    assert (
        runtime.ask_program(
            _request(runtime, "secret", ["code", "seven"], request_id="global")
        ).canonical.disposition
        == "unknown"
    )
    assert (
        runtime.ask_program(
            _request(runtime, "secret", ["code", "seven"], request_id="private", scope="private")
        ).canonical.disposition
        == "answer"
    )
    assert (
        runtime.ask_program(
            _request(runtime, "window", ["offer", "open"], request_id="expired", valid_at=21)
        ).canonical.disposition
        == "unknown"
    )
    assert (
        runtime.ask_program(
            _request(runtime, "window", ["offer", "open"], request_id="valid", valid_at=15)
        ).canonical.disposition
        == "answer"
    )


def test_source_normalization_policy_cycle_and_tamper_rejection(tmp_path):
    runtime = _runtime(tmp_path)
    _ingest(
        runtime,
        "one-source",
        [
            _atom("vote", "vote", ["proposal", "yes"], "The proposal has support."),
            _factor("vote-1", "asserts", [], "vote", 1, weight=0.6),
            _factor("vote-2", "asserts", [], "vote", 1, weight=0.6),
        ],
    )
    policy = ({"opcode": "minimum_independent_sources", "value": 2},)
    answer = runtime.ask_program(_request(runtime, "vote", ["proposal", "yes"], policy=policy))
    assert answer.canonical.disposition == "unknown"
    state = next(item for item in answer.certificate.state.atom_states if item.atom_id == "vote")
    assert state.positive == pytest.approx(0.6)

    cycle = _runtime(tmp_path / "cycle")
    _ingest(
        cycle,
        "cycle",
        [
            _atom("x", "cycle", ["x"], "X."),
            _atom("y", "cycle", ["y"], "Y."),
            _factor("x-y", "all_implies", [{"atom": "x", "polarity": 1}], "y"),
            _factor("y-x", "all_implies", [{"atom": "y", "polarity": 1}], "x"),
        ],
    )
    cycled = cycle.ask_program(_request(cycle, "cycle", ["x"], request_id="cycle"))
    assert cycled.canonical.disposition == "unsupported_cycle"
    assert cycled.certificate.verified

    field = runtime._bea.store.load_generation()
    request = _request(runtime, "vote", ["proposal", "yes"], request_id="tamper")
    proposed = solve(field, request, runtime.root)
    altered_state = replace(proposed.state, atom_states=proposed.state.atom_states[:-1])
    rejected = verify(field, request, runtime.root, replace(proposed, state=altered_state))
    assert rejected.disposition == "quarantine"
    assert not rejected.verified
    objective_rejected = verify(
        field, request, runtime.root, replace(proposed, objective=proposed.objective + 1.0)
    )
    assert objective_rejected.disposition == "quarantine"


def test_policy_reversal_and_irrelevant_addition_invariance(tmp_path):
    runtime = _runtime(tmp_path)
    _ingest(
        runtime,
        "atoms",
        [
            _atom("choice-a", "choice", ["item", "a"], "Choice A."),
            _atom("choice-b", "choice", ["item", "b"], "Choice B."),
            _atom("noise", "noise", ["irrelevant"], "Irrelevant evidence."),
        ],
    )
    _ingest(runtime, "source-a", [_factor("support-a", "asserts", [], "choice-a", weight=0.9)])
    _ingest(runtime, "source-b", [_factor("support-b", "asserts", [], "choice-b", weight=0.8)])
    baseline = runtime.ask_program(
        _request(runtime, "choice", ["item", "?answer"], request_id="base")
    )
    assert baseline.certificate.selected.atom_id == "choice-a"

    _ingest(runtime, "irrelevant", [_factor("noise-fact", "asserts", [], "noise")])
    unchanged = runtime.ask_program(
        _request(runtime, "choice", ["item", "?answer"], request_id="noise")
    )
    assert unchanged.certificate.selected.atom_id == "choice-a"

    policy = ({"opcode": "source_multiplier", "value": {"source-a": 0.5}},)
    reversed_answer = runtime.ask_program(
        _request(runtime, "choice", ["item", "?answer"], request_id="reversed", policy=policy)
    )
    assert reversed_answer.certificate.selected.atom_id == "choice-b"
    assert reversed_answer.canonical.disposition == "answer"


def test_atomic_failure_retraction_opaque_bridge_and_decoder_fallback(tmp_path):
    runtime = _runtime(
        tmp_path,
        decoder_transport=lambda _bundle: {
            "text": "Invented.",
            "claim_ids": ["invented"],
            "evidence_ids": [],
        },
    )
    first = _ingest(
        runtime,
        "source",
        [
            _atom("fact", "fact", ["value"], "A grounded fact."),
            _factor("fact-assert", "asserts", [], "fact"),
        ],
    )
    answer = runtime.ask_program(_request(runtime, "fact", ["value"]))
    assert answer.response.renderer == "bea-deterministic/1"
    assert answer.response.diagnostics == ("DECODER_PROPOSAL_REJECTED",)

    before = runtime.inspect()["generation_sha256"]
    with pytest.raises(ValueError, match="BEA_DANGLING_FACTOR_REFERENCE"):
        _ingest(runtime, "bad", [_factor("bad-factor", "asserts", [], "absent")])
    assert runtime.inspect()["generation_sha256"] == before

    old = runtime._bea.store.load_generation(first.generation_sha256)
    retracted = runtime.retract("source", idempotency_key="retract:source")
    assert retracted.generation_sha256 != first.generation_sha256
    assert runtime._bea.store.load_generation(old.generation_sha256) == old
    assert (
        runtime.ask_program(
            _request(runtime, "fact", ["value"], request_id="after")
        ).canonical.disposition
        == "unknown"
    )

    text = SourceEnvelope.from_text(
        tenant_id="local",
        reality_id="standard",
        source_id="opaque",
        tier="primary",
        text="Unstructured prose remains evidence but is not executable.",
        authority=1.0,
    )
    runtime.ingest(text, idempotency_key="opaque")
    assert runtime.inspect()["opaque_evidence_count"] == 1


def test_compiled_artifact_tamper_is_detected(tmp_path):
    runtime = _runtime(tmp_path)
    _ingest(
        runtime,
        "facts",
        [
            _atom("fact", "fact", ["value"], "A grounded fact."),
            _factor("fact-assert", "asserts", [], "fact"),
        ],
    )
    artifact = next((tmp_path / "bea" / "compiled").glob("*.json"))
    value = json.loads(artifact.read_text())
    value["disposition"] = "tampered"
    artifact.write_text(json.dumps(value))
    verification = runtime.verify()
    assert not verification["verified"]
    assert "COMPILED_SOURCE_HASH_MISMATCH" in verification["failure_codes"]


def test_text_request_fails_closed_without_optional_bridge(tmp_path):
    runtime = _runtime(tmp_path)
    from parasite_v1 import QueryRequest

    answer = runtime.ask(QueryRequest("local", "standard", "main", "text-q", "What is true?"))
    assert answer.canonical.disposition == "clarification_required"
    assert answer.certificate.verified


def test_optional_request_proposal_is_exactly_validated(tmp_path):
    proposal = {
        "schema": "parasite-request/1",
        "target": {"predicate": "fact", "arguments": ["value"], "sort": "Prop"},
        "clamps": [],
        "scope_id": "global",
        "valid_at": None,
        "policy": [],
        "maximum_sweeps": 256,
    }
    runtime = _runtime(tmp_path, compiler_transport=lambda _prompt: proposal)
    _ingest(
        runtime,
        "facts",
        [
            _atom("fact", "fact", ["value"], "A grounded fact."),
            _factor("fact-assert", "asserts", [], "fact"),
        ],
    )
    from parasite_v1 import QueryRequest

    answer = runtime.ask(QueryRequest("local", "standard", "main", "text-q", "What is true?"))
    assert answer.canonical.disposition == "answer"

    runtime._bea.compiler_transport = lambda _prompt: {**proposal, "unexpected": True}
    rejected = runtime.ask(QueryRequest("local", "standard", "main", "bad-q", "Guess"))
    assert rejected.canonical.disposition == "clarification_required"


def test_optional_document_proposal_requires_exact_grounding(tmp_path):
    text = "The system is safe."
    span = {
        "char_start": 0,
        "char_end": len(text),
        "byte_start": 0,
        "byte_end": len(text.encode()),
        "text": text,
    }
    proposal = {
        "fingerprint": "0" * 64,
        "records": [
            {
                "record": {
                    "type": "atom",
                    "id": "safe",
                    "predicate": "safety",
                    "arguments": ["system", "safe"],
                    "sort": "Prop",
                    "text": text,
                },
                "grounding": span,
            },
            {
                "record": json.loads(_factor("safe-fact", "asserts", [], "safe")),
                "grounding": span,
            },
        ],
    }
    runtime = _runtime(tmp_path, compiler_transport=lambda _value: proposal)
    source = SourceEnvelope.from_text(
        tenant_id="local",
        reality_id="standard",
        source_id="prose",
        tier="primary",
        text=text,
        authority=1.0,
    )
    runtime.ingest(source, idempotency_key="prose")
    answer = runtime.ask_program(_request(runtime, "safety", ["system", "safe"]))
    assert answer.canonical.disposition == "answer"
    assert answer.canonical.claims[0].text == text


def test_frozen_provider_free_qualification_panel():
    from parasite_v1.bea.qualify import run

    report = run()
    assert report["status"] == "passed"
    assert report["exactness"] == report["optimizer_verifier_agreement"] == 1.0
    assert report["provider_free_replay_agreement"] == 1.0
    assert report["accepted_precision"] == 1.0
    assert report["incorrect_accepted"] == 0
    assert report["accepted_objective_increases"] == 0


def test_default_v19_bootstrap_is_restart_safe(tmp_path):
    from parasite_v1.cli import _bootstrap

    workspace = tmp_path / "default-v19"
    _bootstrap(workspace)
    _bootstrap(workspace)
    runtime = ParasiteRuntime.open(workspace)
    assert runtime.root.revision == "parasite-root/bea-19"
    assert runtime.verify()["verified"]
