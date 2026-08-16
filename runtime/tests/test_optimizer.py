from __future__ import annotations

from pathlib import Path

import numpy as np

from parasite_v1.contracts import FlowProblem, PromptBoundary, RootProgram, SourceSpan
from parasite_v1.field import LoadedMumbrane
from parasite_v1.optimizer import (
    build_problem,
    finite_difference,
    gradient,
    optimize,
    project_simplex,
    raw_v16_problem_features,
)
from parasite_v1.verifier import solve_oracle, verify

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V3 = Path(__file__).resolve().parents[1] / "config" / "root-v3.json"
ROOT_V13 = Path(__file__).resolve().parents[1] / "config" / "root-v13.json"
ROOT_V16 = Path(__file__).resolve().parents[1] / "config" / "root-v16.json"
ROOT_V18 = Path(__file__).resolve().parents[1] / "config" / "root-v18.json"


def problem() -> FlowProblem:
    return FlowProblem(
        "case", ("a", "b", "c"), np.array([1.0, 0.0, 0.0]),
        np.array([0.0, 0.0, 1.0]),
        np.array([[-4.0, 1.0, -4.0], [-4.0, -4.0, 1.0], [-4.0, -4.0, -4.0]]),
        4, 4.0, 1.0, 0.15,
    )


def test_simplex_and_gradient() -> None:
    projected = project_simplex(np.array([-1.0, 0.2, 2.0]))
    assert np.isclose(projected.sum(), 1.0) and np.all(projected >= 0)
    values = np.full((3, 3), 1 / 3, dtype=np.float64)
    assert np.allclose(gradient(problem(), values), finite_difference(problem(), values), atol=1e-5)


def test_optimizer_and_independent_oracle_select_connected_path() -> None:
    root = RootProgram.load(ROOT)
    result = optimize(problem(), root)
    oracle = solve_oracle(problem())
    assert result.selected_path == oracle.optimum_path == (0, 1, 2)
    assert oracle.verified
    accepted = [step.energy for step in result.trace if step.accepted]
    assert all(np.isfinite(accepted))


def test_reasoning_policy_energy_reverses_selected_latent_state() -> None:
    root = RootProgram.load(ROOT_V16)
    baseline = FlowProblem(
        "policy-baseline", ("baseline", "preferred"),
        np.array([1.0, 0.98]), np.array([1.0, 0.98]),
        np.full((2, 2), -4.0), 1, 4.0, 1.0, 0.15,
    )
    conditioned = FlowProblem(
        "policy-conditioned", ("baseline", "preferred"),
        np.array([1.0, 0.98]), np.array([1.0, 0.98]),
        np.full((2, 2), -4.0), 1, 4.0, 1.0, 0.15,
        policy_bias=np.array([0.0, np.log(2.0)]), policy_weight=0.25,
        reasoning_policy_ids=("policy:primary",),
        reasoning_policy_sha256="1" * 64,
    )
    before, after = optimize(baseline, root), optimize(conditioned, root)
    assert before.selected_path == solve_oracle(baseline).optimum_path == (0,)
    assert after.selected_path == solve_oracle(conditioned).optimum_path == (1,)
    assert after.energy < before.energy


def test_oracle_rejects_repeated_layered_path() -> None:
    cyclic = FlowProblem(
        "cycle", ("a", "b"), np.array([1.0, 0.0]), np.array([1.0, 0.0]),
        np.array([[-4.0, 1.0], [1.0, -4.0]]), 4, 4.0, 10.0, 0.0,
    )
    assert "UNSUPPORTED_CYCLE" in solve_oracle(cyclic).failure_codes


def test_oracle_abstains_when_start_and_goal_have_no_bridge() -> None:
    disconnected = FlowProblem(
        "missing", ("a", "b"), np.array([1.0, 0.0]), np.array([0.0, 1.0]),
        np.full((2, 2), -4.0), 4, 4.0, 1.0, 0.15,
    )
    certificate = solve_oracle(disconnected)
    assert not certificate.verified
    assert certificate.failure_codes == ("NO_SATISFIABLE_PATH",)


def test_v3_requires_exact_identity_before_vector_compatibility() -> None:
    vector = np.zeros(384, dtype=np.float32)
    vector[0] = 1.0
    span = SourceSpan(0, 1, 0, 1, "x")

    def mumbrane(identifier: str, inbound_key: str, outbound_key: str) -> LoadedMumbrane:
        return LoadedMumbrane(
            mumbrane_id=identifier, source_id=identifier, source_sha256="0" * 64,
            tier="weight", session_id=None, segment=span, content=vector,
            inbound=vector[None, :], outbound=vector[None, :],
            context=np.zeros((0, 384), dtype=np.float32), authority=1.0,
            confidence=1.0, directional_evidence_eligible=True,
            polarity="positive", modality="conditional",
            inbound_identity_texts=("in",), outbound_identity_texts=("out",),
            inbound_identity_keys=(inbound_key,), outbound_identity_keys=(outbound_key,),
        )

    prompt = PromptBoundary(
        "identity", "0" * 64, "x", (span,), (span,), (), "global", None, (),
        "brief", "1" * 64,
    )
    root = RootProgram.load(ROOT_V3)
    mismatched = build_problem(
        root, prompt, (mumbrane("a", "start", "bridge-a"),
                       mumbrane("b", "bridge-b", "goal")),
        vector[None, :], vector[None, :],
    )
    assert mismatched.compatibility[0, 1] < 0
    matched = build_problem(
        root, prompt, (mumbrane("a", "start", "bridge"),
                       mumbrane("b", "bridge", "goal")),
        vector[None, :], vector[None, :],
    )
    assert matched.compatibility[0, 1] == 1.0


def test_v16_uses_continuous_compatibility_not_relation_metadata() -> None:
    root = RootProgram.load(ROOT_V16)
    vectors = np.eye(4, 384, dtype=np.float32)
    span = SourceSpan(0, 1, 0, 1, "x")

    def row(identifier: str, inbound: int, outbound: int, family: str) -> LoadedMumbrane:
        return LoadedMumbrane(
            mumbrane_id=identifier, source_id=identifier, source_sha256="0" * 64,
            tier="weight", session_id=None, segment=span, content=vectors[3],
            inbound=vectors[inbound][None, :], outbound=vectors[outbound][None, :],
            context=vectors[3][None, :], authority=1.0, confidence=1.0,
            directional_evidence_eligible=True, polarity="positive", modality="asserted",
            relation_families=(family,), inbound_identity_texts=("in",),
            outbound_identity_texts=("out",), inbound_identity_keys=(identifier + "-in",),
            outbound_identity_keys=(identifier + "-out",),
        )

    prompt = PromptBoundary(
        "v16", "0" * 64, "question", (span,), (span,), (), "global", None, (),
        "brief", "1" * 64,
    )
    problem = build_problem(
        root, prompt,
        (row("first", 0, 1, "causal"), row("second", 1, 2, "authorship")),
        vectors[0][None, :], vectors[2][None, :],
        context_vectors=vectors[3][None, :],
    )
    assert problem.compatibility[0, 1] == 1.0
    assert problem.context_relevance.tolist() == [1.0, 1.0]
    raw = raw_v16_problem_features(
        root, prompt,
        (row("first", 0, 1, "causal"), row("second", 1, 2, "authorship")),
        vectors[0][None, :], vectors[2][None, :], vectors[3][None, :],
    )
    assert np.asarray(raw["compatibility"])[0, 1] == 1.0
    assert raw["mumbrane_ids"] == ("first", "second")
    assert optimize(problem, root).selected_path == solve_oracle(problem).optimum_path == (0, 1)


def test_v16_selects_three_hops_over_an_unrelated_full_field_distractor() -> None:
    root = RootProgram.load(ROOT_V16)
    problem = FlowProblem(
        "v16-three-hop", ("orion", "lyra", "cygnus", "atlas"),
        np.array([1.0, 0.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0, 0.0]),
        np.array([
            [-4.0, 1.0, -4.0, -4.0],
            [-4.0, -4.0, 1.0, -4.0],
            [-4.0, -4.0, -4.0, -4.0],
            [-4.0, -4.0, -4.0, -4.0],
        ]),
        4, 4.0, 1.0, 0.15, context_relevance=np.ones(4),
    )
    proposal = optimize(problem, root)
    oracle = solve_oracle(problem)
    assert proposal.selected_path == oracle.optimum_path == (0, 1, 2)
    assert 3 not in proposal.selected_path and oracle.verified


def test_v13_unresolved_contradiction_abstains() -> None:
    root = RootProgram.load(ROOT_V13)
    vector = np.zeros(384, dtype=np.float32)
    vector[0] = 1.0
    span = SourceSpan(0, 4, 0, 4, "goal")

    def row(identifier: str, polarity: str) -> LoadedMumbrane:
        return LoadedMumbrane(
            mumbrane_id=identifier, source_id=identifier, source_sha256="0" * 64,
            tier="weight", session_id=None, segment=span, content=vector,
            inbound=vector[None, :], outbound=vector[None, :],
            context=np.zeros((0, 384), dtype=np.float32), authority=1.0,
            confidence=1.0, directional_evidence_eligible=True,
            polarity=polarity, modality="asserted", outbound_spans=(span,),
        )

    problem = FlowProblem(
        "contradiction", ("positive",), np.array([1.0]), np.array([1.0]),
        np.array([[-4.0]]), 4, 4.0, 1.0, 0.15,
    )
    prompt = PromptBoundary(
        "contradiction", "0" * 64, "goal", (span,), (span,), (), "global", None,
        (), "brief", "1" * 64,
    )
    proposal = optimize(problem, root)
    _, result = verify(
        problem, proposal, root, prompt, "2" * 64,
        (row("positive", "positive"), row("negative", "negative")),
        goal_vectors=vector[None, :],
    )
    assert result.disposition == "abstain"
    assert result.abstention_reason == "CONTRADICTION_UNRESOLVED"


def test_v18_relation_free_content_is_eligible_and_canonicalized() -> None:
    root = RootProgram.load(ROOT_V18)
    vector = np.zeros(384, dtype=np.float32)
    vector[0] = 1.0
    span = SourceSpan(0, 28, 0, 28, "Rain made the garden fragrant.")
    row = LoadedMumbrane(
        mumbrane_id="prose", source_id="doc", source_sha256="0" * 64,
        tier="weight", session_id=None, segment=span, content=vector,
        inbound=np.zeros((0, 384), dtype=np.float32),
        outbound=np.zeros((0, 384), dtype=np.float32),
        context=np.zeros((0, 384), dtype=np.float32), authority=1.0,
        confidence=0.0, directional_evidence_eligible=False,
        polarity="positive", modality="opaque",
    )
    prompt = PromptBoundary(
        "v18-prose", "0" * 64, "What made the garden fragrant?", (span,), (span,),
        (), "global", None, (), "brief", "1" * 64, goal_mode="open",
    )
    built = build_problem(
        root, prompt, (row,), vector[None, :], vector[None, :],
        context_vectors=vector[None, :],
    )
    proposal = optimize(built, root)
    oracle, result = verify(
        built, proposal, root, prompt, "2" * 64, (row,), goal_vectors=vector[None, :],
    )
    assert built.mumbrane_ids == ("prose",)
    assert proposal.selected_path == oracle.optimum_path == (0,)
    assert result.claims[0].text == span.text
    assert result.claims[0].evidence_ids == ("prose",)


def test_v18_null_state_and_coherent_unique_assembly() -> None:
    root = RootProgram.load(ROOT_V18)
    null = FlowProblem(
        "v18-null", ("unrelated",), np.array([0.0]), np.array([0.0]),
        np.array([[-4.0]]), 4, 4.0, 1.0, 0.15, null_energy=0.0,
    )
    assert optimize(null, root).selected_path == solve_oracle(null).optimum_path == ()
    coherent = FlowProblem(
        "v18-pair", ("first", "second"), np.ones(2), np.ones(2),
        np.array([[-4.0, 1.0], [1.0, -4.0]]), 4, 4.0, 1.0, 0.15,
        null_energy=0.0,
    )
    proposal = optimize(coherent, root)
    oracle = solve_oracle(coherent)
    assert proposal.selected_path == oracle.optimum_path
    assert set(proposal.selected_path) == {0, 1}
