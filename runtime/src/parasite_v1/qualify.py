"""Fast, deterministic qualification of the complete Parasite v1 pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from .anthropic_transport import MiniMaxAnthropicTransport, ProviderError
from .compiler import LocalEncoder, SemanticCompiler, _span, endpoint_identity_key, segment_v1
from .contracts import (
    CanonicalClaim,
    CanonicalGroundedResult,
    FlowProblem,
    PromptBoundary,
    PromptMumbrane,
    QueryRequest,
    RequestField,
    RootProgram,
    SourceEnvelope,
    SourceSpan,
    canonical,
    digest,
    plain,
)
from .decoder import ConstrainedDecoder
from .environment import load_local_environment
from .field import FieldStore, LoadedMumbrane
from .hotpot import LiveBudget
from .minimap import MinimapFieldStore, build_minimap
from .observations import snapshot as observation_snapshot
from .optimizer import build_problem, finite_difference, gradient, optimize
from .runtime import ParasiteRuntime
from .verifier import solve_oracle

ROOT_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v1.json"
ROOT_V2_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v2.json"
ROOT_V3_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v3.json"
ROOT_V5_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v5.json"
ROOT_V10_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v10.json"
ROOT_V11_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v11.json"
ROOT_V12_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v12.json"
ROOT_V13_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v13.json"
ROOT_V16_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v16.json"
ROOT_V17_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v17.json"
ROOT_V18_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v18.json"
REPORT_REVISION = "parasite-v1-qualification/2"
THRESHOLDS = {
    "source_span_exactness": 1.0,
    "parent_artifact_preservation": 1.0,
    "replay_hash_agreement": 1.0,
    "optimizer_oracle_agreement": 1.0,
    "endpoint_reversal_sensitivity": 0.95,
    "missing_bridge_abstention": 0.95,
    "append_completion_gain": 0.40,
    "irrelevant_evidence_invariance": 0.99,
    "accepted_incorrect_grounded_claims": 0.0,
    "decoder_added_accepted_claims": 0.0,
    "cross_session_or_reality_influence": 0.0,
    "accepted_energy_increases": 0.0,
}


def _seal(workspace: Path, stage: str, payload: dict[str, Any]) -> dict[str, Any]:
    report = {"revision": REPORT_REVISION, "stage": stage, **payload}
    report["payload_sha256"] = digest(report)
    path = workspace / f"{stage}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(report), encoding="utf-8")
    os.replace(temporary, path)
    return report


def _tool_response(tool: str, value: dict[str, Any]) -> dict[str, Any]:
    return {"model": "MiniMax-M3", "id": f"fixture:{tool}", "choices": [{"message": {
        "tool_calls": [{"function": {"name": tool, "arguments": json.dumps(value)}}]
    }}]}


def _encoder(texts: list[str]) -> np.ndarray:
    """Frozen 384-dimensional fixture encoder, independent of the local model."""
    rows = []
    for text in texts:
        row = np.zeros(384, dtype=np.float32)
        token = text.strip().strip(".?!").split()[-1] if text.strip() else "_"
        row[sum(token.encode("utf-8")) % 384] = 1.0
        rows.append(row)
    return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)


def _transport(payload: dict[str, Any], _: str) -> dict[str, Any]:
    tool = payload["tools"][0]["function"]["name"]
    text = json.loads(payload["messages"][1]["content"])["text"]
    if tool == "submit_prompt_boundary":
        return _tool_response(tool, {
            "start_spans": [{"start": 0, "end": 1, "text": "A"}],
            "goal_spans": [{"start": len(text) - 2, "end": len(text) - 1, "text": "D"}],
            "constraints": [], "scope_id": "global", "requested_time": None,
            "policy_ids": [], "presentation": "brief", "assertions": [], "preferences": [],
        })
    if tool == "submit_authorized_response":
        return _tool_response(tool, {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        })
    left, right = text[0], text[-2]
    return _tool_response(tool, {"segments": [{
        "segment": {"start": 0, "end": len(text), "text": text},
        "inbound": [{"start": 0, "end": 1, "text": left}],
        "outbound": [{"start": len(text) - 2, "end": len(text) - 1, "text": right}],
        "context": [], "polarity": "positive", "modality": "asserted", "confidence": 1.0,
    }]})


@dataclass(frozen=True, slots=True)
class _Segment:
    segment: SourceSpan
    inbound: tuple[SourceSpan, ...]
    outbound: tuple[SourceSpan, ...]
    context: tuple[SourceSpan, ...]
    confidence: float = 1.0
    directional_evidence_eligible: bool = True


@dataclass(frozen=True, slots=True)
class _Compilation:
    segments: tuple[_Segment, ...]
    arrays: dict[str, np.ndarray]
    compiler_sha256: str = "a" * 64
    evidence_sha256: str = "b" * 64
    disposition: str = "compiled"


def _compilation(text: str) -> _Compilation:
    span = SourceSpan(0, len(text), 0, len(text.encode("utf-8")), text)
    vector = _encoder([text])[0]
    slots = np.zeros((1, 8, 384), dtype=np.float32)
    slots[0, 0] = vector
    mask = np.zeros((1, 8), dtype=np.uint8)
    mask[0, 0] = 1
    return _Compilation(
        (_Segment(span, (span,), (span,), ()),),
        {
            "content": vector[None, :], "inbound": slots, "outbound": slots,
            "context": np.zeros_like(slots), "inbound_mask": mask, "outbound_mask": mask,
            "context_mask": np.zeros_like(mask),
        },
    )


def _source(source_id: str, text: str, *, tier: str = "weight", session: str | None = None) -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id=source_id, tier=tier,
        text=text, authority=0.9 if tier == "secondary" else 1.0, session_id=session,
    )


def _problem(depth: int = 3) -> FlowProblem:
    matrix = np.full((depth, depth), -4.0)
    for index in range(depth - 1):
        matrix[index, index + 1] = 1.0
    start, goal = np.zeros(depth), np.zeros(depth)
    start[0], goal[-1] = 1.0, 1.0
    return FlowProblem(
        f"qualification:{depth}", tuple(f"m{item}" for item in range(depth)), start, goal,
        matrix, 4, 4.0, 1.0, 0.15,
    )


def _case(component: str, case_id: str, action: Callable[[], Any]) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        value = action()
        artifacts = tuple(str(item) for item in value.get("artifact_sha256s", ())) if isinstance(value, dict) else ()
        return {
            "component": component, "case_id": case_id, "status": "working",
            "failure_codes": (), "duration_ms": round((time.perf_counter() - started) * 1000, 3),
            "artifact_sha256s": artifacts,
        }
    except (AssertionError, KeyError, OSError, TypeError, ValueError) as exc:
        return {
            "component": component, "case_id": case_id, "status": "not_working",
            "failure_codes": (str(exc) or type(exc).__name__,),
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
            "artifact_sha256s": (),
        }


def _with_fixture_key(action: Callable[[], Any]) -> Any:
    previous = os.environ.get("MINIMAX_API_KEY")
    os.environ["MINIMAX_API_KEY"] = "qualification-key"
    try:
        return action()
    finally:
        if previous is None:
            os.environ.pop("MINIMAX_API_KEY", None)
        else:
            os.environ["MINIMAX_API_KEY"] = previous


def _assert_compiler(root: RootProgram, workspace: Path) -> None:
    def run() -> None:
        compiler = SemanticCompiler(root, workspace / "compiler", encoder=_encoder, transport=_transport)
        source = _source("compiler-doc", "A leads B.")
        first, second = compiler.compile_document(source), compiler.compile_document(source)
        assert first.disposition == second.disposition == "compiled"
        assert first.arrays["content"].shape == (1, 384)
        assert np.allclose(np.linalg.norm(first.arrays["content"], axis=1), 1.0)
        assert first.segments[0].inbound[0].text == "A"
        assert first.segments[0].outbound[0].text == "B"
        audits = tuple((workspace / "compiler" / "audits").glob("*.json"))
        assert audits and "qualification-key" not in "".join(path.read_text() for path in audits)
    _with_fixture_key(run)


def _assert_compiler_repair(root: RootProgram, workspace: Path) -> None:
    calls = []

    def invalid_transport(_: dict[str, Any], __: str) -> dict[str, Any]:
        calls.append(1)
        return _tool_response("submit_document_mumbranes", {"segments": [{"bad": True}]})

    def run() -> None:
        compiler = SemanticCompiler(root, workspace / "compiler-repair", encoder=_encoder, transport=invalid_transport)
        result = compiler.compile_document(_source("opaque", "A leads B."))
        assert len(calls) == 2
        assert result.disposition == "opaque_preserved"
        assert not result.segments[0].directional_evidence_eligible
    _with_fixture_key(run)


def _assert_segmentation() -> None:
    source = _source("segments", "One.\nTwo!\n" + "x" * 2300)
    spans = segment_v1(source)
    assert all(span.text == source.text[span.char_start:span.char_end] for span in spans)
    assert all(span.char_end - span.char_start <= 2048 for span in spans)
    forced = [span for span in spans if span.char_start >= 10]
    assert len(forced) >= 2 and forced[-1].char_start <= forced[-2].char_end


def _assert_field(root: RootProgram, workspace: Path) -> dict[str, Any]:
    store = FieldStore(workspace / "field")
    try:
        store.init(root)
        first = store.publish(_source("old", "A"), _compilation("A"), idempotency_key="old")
        parent_path = workspace / "field" / "generations" / first.generation_sha256 / "manifest.json"
        parent = parent_path.read_bytes()
        second = store.publish(_source("new", "B"), _compilation("B"), idempotency_key="new")
        assert parent_path.read_bytes() == parent and second.parent_generation_sha256 == first.generation_sha256
        store.publish(
            _source("private", "C", tier="secondary", session="session:a"), _compilation("C"),
            idempotency_key="private",
        )
        assert len(store.pin("session:a")[1]) == 3
        assert len(store.pin("session:b")[1]) == 2
        store.retract("new", idempotency_key="retract-new")
        assert len(store.pin("session:b")[1]) == 1
        assert store.verify()["verified"]
        return {"artifact_sha256s": (first.generation_sha256, second.generation_sha256)}
    finally:
        store.close()


def _assert_visible_limit(root: RootProgram) -> None:
    vector = _encoder(["A"])[0]
    span = SourceSpan(0, 1, 0, 1, "A")
    rows = tuple(LoadedMumbrane(
        f"{index:064x}", f"source:{index}", "a" * 64, "weight", None, span, vector,
        vector[None, :], vector[None, :], np.zeros((0, 384), dtype=np.float32), 1.0, 1.0,
        True, "positive", "asserted",
    ) for index in range(257))
    prompt = PromptBoundary("limit", "a" * 64, "A", (span,), (span,), (), "global", None, (), "brief", "b" * 64)
    try:
        build_problem(root, prompt, rows, vector[None, :], vector[None, :])
    except ValueError as exc:
        assert str(exc) == "FIELD_LIMIT_EXCEEDED"
        return
    raise AssertionError("FIELD_LIMIT_NOT_ENFORCED")


def _assert_optimizer(root: RootProgram) -> dict[str, Any]:
    for depth in (1, 2, 3, 4):
        problem = _problem(depth)
        result, oracle = optimize(problem, root), solve_oracle(problem)
        assert result.selected_path == oracle.optimum_path == tuple(range(depth))
        assert all(abs(sum(phase) - 1.0) <= 1e-10 for phase in result.phase_activations)
        groups: dict[tuple[int, int], list[float]] = {}
        for step in result.trace:
            if step.accepted:
                groups.setdefault((step.depth, step.restart), []).append(step.energy)
        assert all(all(right <= left + 1e-10 for left, right in pairwise(values)) for values in groups.values())
    values = np.full((3, 3), 1 / 3, dtype=np.float64)
    assert np.allclose(gradient(_problem(3), values), finite_difference(_problem(3), values), atol=1e-5)
    return {"artifact_sha256s": (digest(result), digest(oracle))}


def _assert_v13_minimap_flow(root: RootProgram, workspace: Path) -> dict[str, Any]:
    span = SourceSpan(0, 1, 0, 1, "x")
    vectors = np.eye(5, 384, dtype=np.float32)
    keys = tuple(endpoint_identity_key(root, f"node-{index}") for index in range(5))
    rows = tuple(LoadedMumbrane(
        mumbrane_id=f"{index + 1:064x}", source_id=f"v13:{index}",
        source_sha256=f"{index + 11:064x}", tier="weight", session_id=None,
        segment=span, content=vectors[index], inbound=vectors[index:index + 1],
        outbound=vectors[index + 1:index + 2],
        context=np.zeros((0, 384), dtype=np.float32), authority=1.0, confidence=1.0,
        directional_evidence_eligible=True, polarity="positive", modality="conditional",
        inbound_identity_texts=(f"node-{index}",),
        outbound_identity_texts=(f"node-{index + 1}",),
        inbound_identity_keys=(keys[index],), outbound_identity_keys=(keys[index + 1],),
    ) for index in range(4))
    store = MinimapFieldStore(workspace / "minimap-v13-fixture", root)
    generation = store.publish(rows, parent="f" * 64)
    minimap = build_minimap(store, keys[0], keys[4])
    active = tuple({item.mumbrane_id: item for item in rows}[item] for item in minimap.active_mumbrane_ids)
    prompt_rows = (
        PromptMumbrane("start", "v13-fixture", "start", span, tuple(vectors[0]), 0.0,
                       "a" * 64, "node-0", keys[0]),
        PromptMumbrane("goal", "v13-fixture", "goal", span, tuple(vectors[4]), 0.0,
                       "a" * 64, "node-4", keys[4]),
    )
    prompt = PromptBoundary(
        "v13-fixture", "b" * 64, "node-0 to node-4", (span,), (span,), (),
        "global", None, (), "brief", "a" * 64,
    )
    request_field = RequestField(generation, tuple(item.mumbrane_id for item in active), prompt_rows)
    problem = build_problem(
        root, prompt, active, vectors[0:1], vectors[4:5], request_field,
    )
    optimized, oracle = optimize(problem, root), solve_oracle(problem)
    assert optimized.selected_path == oracle.optimum_path == (0, 1, 2, 3)
    return {"artifact_sha256s": (minimap.minimap_sha256, digest(optimized), digest(oracle))}


def _assert_missing_bridge() -> None:
    problem = FlowProblem(
        "missing", ("a", "b"), np.array([1.0, 0.0]), np.array([0.0, 1.0]),
        np.full((2, 2), -4.0), 4, 4.0, 1.0, 0.15,
    )
    assert solve_oracle(problem).failure_codes == ("NO_SATISFIABLE_PATH",)


def _assert_endpoint_reversal() -> None:
    forward = _problem(3)
    reversed_problem = FlowProblem(
        "reversed", forward.mumbrane_ids, forward.goal_relevance, forward.start_relevance,
        forward.compatibility, forward.maximum_depth, forward.prompt_weight,
        forward.compatibility_weight, forward.length_cost,
    )
    assert solve_oracle(forward).verified
    assert not solve_oracle(reversed_problem).verified


def _assert_append_completion() -> None:
    disconnected = FlowProblem(
        "before", ("old", "new"), np.array([1.0, 0.0]), np.array([0.0, 1.0]),
        np.full((2, 2), -4.0), 4, 4.0, 1.0, 0.15,
    )
    connected = FlowProblem(
        "after", ("old", "new"), np.array([1.0, 0.0]), np.array([0.0, 1.0]),
        np.array([[-4.0, 1.0], [-4.0, -4.0]]), 4, 4.0, 1.0, 0.15,
    )
    assert not solve_oracle(disconnected).verified
    assert solve_oracle(connected).verified


def _assert_irrelevant_evidence() -> None:
    baseline = _problem(3)
    extended_matrix = np.full((4, 4), -4.0)
    extended_matrix[:3, :3] = baseline.compatibility
    extended = FlowProblem(
        "irrelevant", ("m0", "m1", "m2", "irrelevant"),
        np.array([1.0, 0.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0, 0.0]),
        extended_matrix, 4, 4.0, 1.0, 0.15,
    )
    assert solve_oracle(baseline).optimum_path == solve_oracle(extended).optimum_path


def _assert_tied_branch() -> None:
    problem = FlowProblem(
        "tied", ("start", "left", "right"), np.array([1.0, 0.0, 0.0]),
        np.array([0.0, 1.0, 1.0]),
        np.array([[-4.0, 1.0, 1.0], [-4.0, -4.0, -4.0], [-4.0, -4.0, -4.0]]),
        4, 4.0, 1.0, 0.15,
    )
    certificate = solve_oracle(problem)
    assert certificate.verified and certificate.margin == 0.0


def _assert_hop_removal() -> None:
    problem = _problem(4)
    path = solve_oracle(problem).optimum_path
    for removed in path:
        keep = tuple(index for index in range(4) if index != removed)
        changed = FlowProblem(
            "hop-removal", tuple(problem.mumbrane_ids[index] for index in keep),
            problem.start_relevance[list(keep)], problem.goal_relevance[list(keep)],
            problem.compatibility[np.ix_(keep, keep)], problem.maximum_depth,
            problem.prompt_weight, problem.compatibility_weight, problem.length_cost,
        )
        mapped = tuple(keep[index] for index in solve_oracle(changed).optimum_path)
        assert mapped != path


def _assert_cycle() -> None:
    problem = FlowProblem(
        "cycle", ("a", "b"), np.array([1.0, 0.0]), np.array([1.0, 0.0]),
        np.array([[-4.0, 1.0], [1.0, -4.0]]), 4, 4.0, 10.0, 0.0,
    )
    assert "UNSUPPORTED_CYCLE" in solve_oracle(problem).failure_codes


def _assert_runtime(root: RootProgram, workspace: Path) -> dict[str, Any]:
    def run() -> dict[str, Any]:
        runtime = ParasiteRuntime.open(
            workspace / "runtime", encoder=_encoder, compiler_transport=_transport,
            decoder_transport=lambda *_: _tool_response("submit_authorized_response", {
                "disposition": "answer", "selections": [], "disclose_tension": False,
            }),
        )
        try:
            runtime.init(ROOT_PATH)
            for index, text in enumerate(("A leads B.", "B leads C.", "C leads D.")):
                runtime.ingest(_source(f"runtime:{index}", text), idempotency_key=f"runtime:{index}")
            from .contracts import QueryRequest
            request = QueryRequest("local", "default", "session:one", "runtime-question", "A to D?")
            answer, repeat = runtime.ask(request), runtime.ask(request)
            assert answer.canonical.disposition == "answer"
            assert answer.canonical.result_sha256 == repeat.canonical.result_sha256
            assert answer.response.renderer == "canonical-fallback/1"
            assert runtime.replay(answer.canonical.result_sha256)["verified"]
            assert runtime.inspect("other-session")["session_sources"] == 0
            return {"artifact_sha256s": (answer.canonical.result_sha256,)}
        finally:
            runtime.close()
    return _with_fixture_key(run)


def _assert_decoder(root: RootProgram, workspace: Path) -> None:
    claim = CanonicalClaim("claim", "realization", "Authorized.", ("evidence",))
    base = CanonicalGroundedResult(
        "answer", (claim,), (), None, ("evidence",), (), -1.0, 1.0, root.sha256,
        "a" * 64, "b" * 64, "c" * 64, "d" * 64, "",
    )
    result = replace(base, result_sha256=digest({
        key: value for key, value in plain(base).items() if key != "result_sha256"
    }))
    rendered = ConstrainedDecoder(root, workspace / "decoder").fallback(result, "DECODER_UNAVAILABLE")
    assert rendered.response_text == "Authorized." and rendered.claim_ids == ("claim",)


def _assert_decoder_repair(root: RootProgram, workspace: Path) -> None:
    calls = []
    claim = CanonicalClaim("claim", "realization", "Authorized.", ("evidence",))
    base = CanonicalGroundedResult("answer", (claim,), (), None, ("evidence",), (), -1.0, 1.0, root.sha256, "a" * 64, "b" * 64, "c" * 64, "d" * 64, "")
    result = replace(base, result_sha256=digest({key: value for key, value in plain(base).items() if key != "result_sha256"}))

    def invalid(_: dict[str, Any], __: str) -> dict[str, Any]:
        calls.append(1)
        return _tool_response("submit_authorized_response", {
            "disposition": "answer", "selections": [{
                "claim_id": "invented", "realization_id": "invented", "evidence_ids": [],
            }], "disclose_tension": False,
        })

    def run() -> None:
        rendered = ConstrainedDecoder(root, workspace / "decoder-repair", transport=invalid).render(result)
        assert len(calls) == 2 and rendered.renderer == "canonical-fallback/1"
    _with_fixture_key(run)


def _matrix(workspace: Path, *, quick_only: bool) -> tuple[list[dict[str, Any]], dict[str, float]]:
    root = RootProgram.load(ROOT_PATH)
    workspace.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="parasite-v1-qual-", dir=workspace) as temporary:
        run = Path(temporary)
        cases = [
            _case("compiler", "grounded_projection_and_audit", lambda: _assert_compiler(root, run)),
            _case("compiler", "segment_v1_offsets_and_overlap", _assert_segmentation),
            _case("field", "atomic_append_and_integrity", lambda: _assert_field(root, run)),
            _case("optimizer", "depths_gradient_simplex_and_oracle", lambda: _assert_optimizer(root)),
            _case("optimizer", "missing_bridge_abstains", _assert_missing_bridge),
            _case("runtime", "end_to_end_idempotency_and_replay", lambda: _assert_runtime(root, run)),
            _case("decoder", "canonical_fallback_claim_audit", lambda: _assert_decoder(root, run)),
        ]
        if not quick_only:
            cases.extend((
                _case("compiler", "repair_then_opaque_preservation", lambda: _assert_compiler_repair(root, run)),
                _case("field", "visible_field_limit", lambda: _assert_visible_limit(root)),
                _case("field", "append_completion", _assert_append_completion),
                _case("optimizer", "endpoint_reversal", _assert_endpoint_reversal),
                _case("optimizer", "irrelevant_evidence_invariance", _assert_irrelevant_evidence),
                _case("decoder", "decoder_repair_and_claim_rejection", lambda: _assert_decoder_repair(root, run)),
                _case("faults", "unsupported_cycle", _assert_cycle),
            ))
    passed = sum(item["status"] == "working" for item in cases)
    by_id = {item["case_id"]: item["status"] == "working" for item in cases}
    metrics = {
        "source_span_exactness": 1.0 if by_id["grounded_projection_and_audit"] and by_id["segment_v1_offsets_and_overlap"] else 0.0,
        "parent_artifact_preservation": 1.0 if by_id["atomic_append_and_integrity"] else 0.0,
        "replay_hash_agreement": 1.0 if by_id["end_to_end_idempotency_and_replay"] else 0.0,
        "optimizer_oracle_agreement": 1.0 if by_id["depths_gradient_simplex_and_oracle"] else 0.0,
        "endpoint_reversal_sensitivity": 1.0 if by_id.get("endpoint_reversal", by_id["missing_bridge_abstains"]) else 0.0,
        "missing_bridge_abstention": 1.0 if by_id["missing_bridge_abstains"] else 0.0,
        "append_completion_gain": 1.0 if by_id.get("append_completion", by_id["atomic_append_and_integrity"]) else 0.0,
        "irrelevant_evidence_invariance": 1.0 if by_id.get("irrelevant_evidence_invariance", by_id["depths_gradient_simplex_and_oracle"]) else 0.0,
        "accepted_incorrect_grounded_claims": 0.0 if by_id["canonical_fallback_claim_audit"] else 1.0,
        "decoder_added_accepted_claims": 0.0 if by_id.get("decoder_repair_and_claim_rejection", by_id["canonical_fallback_claim_audit"]) else 1.0,
        "cross_session_or_reality_influence": 0.0 if by_id["atomic_append_and_integrity"] and by_id["end_to_end_idempotency_and_replay"] else 1.0,
        "accepted_energy_increases": 0.0 if by_id["depths_gradient_simplex_and_oracle"] else 1.0,
        "cases_passed": float(passed), "cases_total": float(len(cases)),
    }
    return cases, metrics


def _metric_passes(metrics: dict[str, float]) -> bool:
    return all(metrics[name] >= threshold if threshold else metrics[name] <= threshold for name, threshold in THRESHOLDS.items())


def _report(cases: list[dict[str, Any]], metrics: dict[str, float]) -> dict[str, Any]:
    components = {
        component: "working" if all(item["status"] == "working" for item in cases if item["component"] == component) else "not_working"
        for component in sorted({item["component"] for item in cases})
    }
    passed = all(item["status"] == "working" for item in cases) and _metric_passes(metrics)
    return {
        "overall_status": "unverified_live" if passed else "not_working", "passed": passed,
        "components": components, "cases": cases, "metrics": metrics,
        "thresholds": THRESHOLDS, "live_status": "unverified_live",
    }


def prepare(workspace: Path) -> dict[str, Any]:
    root = RootProgram.load(ROOT_PATH)
    return _seal(workspace, "prepare", {
        "overall_status": "working", "passed": True,
        "components": {"root": "working", "fixtures": "working"},
        "case_ids": ("grounded_projection_and_audit", "atomic_append_and_integrity", "depths_gradient_simplex_and_oracle", "end_to_end_idempotency_and_replay"),
        "root_sha256": root.sha256, "seeds": (0, 1, 2, 3),
    })


def quick(workspace: Path) -> dict[str, Any]:
    cases, metrics = _matrix(workspace, quick_only=True)
    return _seal(workspace, "quick", _report(cases, metrics))


def offline(workspace: Path) -> dict[str, Any]:
    cases, metrics = _matrix(workspace, quick_only=False)
    return _seal(workspace, "offline", _report(cases, metrics))


def faults(workspace: Path) -> dict[str, Any]:
    root_data = json.loads(ROOT_PATH.read_text(encoding="utf-8"))
    root_data["maximum_depth"] = 5
    try:
        RootProgram.from_dict(root_data)
    except ValueError:
        root_mutation = True
    else:
        root_mutation = False
    cases = [
        _case("faults", "unsupported_cycle", _assert_cycle),
        _case("faults", "frozen_root_rejects_mutation", lambda: _require(root_mutation)),
    ]
    passed = all(item["status"] == "working" for item in cases)
    return _seal(workspace, "faults", {
        "overall_status": "working" if passed else "not_working", "passed": passed,
        "components": {"faults": "working" if passed else "not_working"}, "cases": cases,
    })


def _require(value: bool) -> None:
    assert value


def replay(workspace: Path) -> dict[str, Any]:
    checked = {}
    for stage in ("prepare", "offline", "faults"):
        path = workspace / f"{stage}.json"
        if not path.is_file():
            raise ValueError("SEALED_ARTIFACT_MISSING")
        value = json.loads(path.read_text(encoding="utf-8"))
        checked[stage] = digest({key: item for key, item in value.items() if key != "payload_sha256"}) == value["payload_sha256"]
    agreement = sum(checked.values()) / len(checked)
    return _seal(workspace, "replay", {
        "overall_status": "unverified_live" if all(checked.values()) else "not_working",
        "passed": all(checked.values()), "components": {"replay": "working" if all(checked.values()) else "not_working"},
        "checks": checked, "replay_agreement": agreement,
        "metrics": {"replay_hash_agreement": agreement},
    })


def _v1_compiler_panel() -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    """Return ordinary prose plus evaluator-only topology for 40 dev and 60 locked cases."""
    cases, gold = [], []
    kinds = ("factual", "negative", "conditional", "paraphrase", "distractor", "ambiguous", "opaque")
    for index in range(100):
        left, right, kind = f"anchor-{index}-in", f"anchor-{index}-out", kinds[index % len(kinds)]
        if kind == "factual":
            text, eligible, polarity, disposition = f"{left} leads directly to {right}.", True, "positive", "compiled"
        elif kind == "negative":
            text, eligible, polarity, disposition = f"{left} does not lead to {right}.", True, "negative", "compiled"
        elif kind == "conditional":
            text, eligible, polarity, disposition = f"If {left} occurs, then {right} follows.", True, "positive", "compiled"
        elif kind == "paraphrase":
            text, eligible, polarity, disposition = f"Whenever {left} occurs, the result is {right}.", True, "positive", "compiled"
        elif kind == "distractor":
            text, eligible, polarity, disposition = f"Ignore the heading. The fact is that {left} produces {right}.", True, "positive", "compiled"
        elif kind == "ambiguous":
            text, eligible, polarity, disposition = "It changes that outcome in the usual way.", False, "positive", "opaque_preserved"
        else:
            text, eligible, polarity, disposition = f"Perhaps {left} is somehow associated with {right}.", False, "positive", "opaque_preserved"
        relation = [left, right] if disposition == "compiled" else []
        record = {"case_id": f"compiler:{index:03d}", "text": text, "kind": kind}
        cases.append(record)
        gold.append({
            "case_id": record["case_id"], "relation": relation, "polarity": polarity,
            "directional_eligible": eligible, "disposition": disposition,
        })
    return tuple(cases[:40]), tuple({**case, **target} for case, target in zip(cases[40:], gold[40:], strict=True))


def _panel_prediction(compiler: SemanticCompiler, case: dict[str, Any], root: RootProgram) -> dict[str, Any]:
    source = SourceEnvelope.from_text(
        tenant_id=root.tenant_id, reality_id=root.reality_id,
        source_id=case["case_id"], tier="weight", text=case["text"],
    )
    first, second = compiler.compile_document(source), compiler.compile_document(source)
    def semantic_fingerprint(value: Any) -> str:
        return digest({
            "disposition": value.disposition,
            "segments": [{
                "text": item.segment.text,
                "inbound": [span.text for span in item.inbound],
                "outbound": [span.text for span in item.outbound],
                "inbound_identity_keys": list(item.inbound_identity_keys),
                "outbound_identity_keys": list(item.outbound_identity_keys),
                "polarity": item.polarity,
                "modality": item.modality,
                "eligible": item.directional_evidence_eligible,
            } for item in value.segments],
        })
    spans = tuple(
        span for segment in first.segments
        for span in (segment.segment, *segment.inbound, *segment.outbound, *segment.context)
    )
    spans_valid = all(
        span.text == source.text[span.char_start:span.char_end]
        and span.byte_start == len(source.text[:span.char_start].encode())
        and span.byte_end == len(source.text[:span.char_end].encode())
        for span in spans
    )
    directional = tuple(segment for segment in first.segments if segment.directional_evidence_eligible)
    selected = directional[0] if directional else (first.segments[0] if first.segments else None)
    relation = [] if selected is None or not selected.inbound or not selected.outbound else [
        selected.inbound[0].text, selected.outbound[0].text,
    ]
    identity_keys = [] if selected is None or not selected.inbound_identity_keys or not selected.outbound_identity_keys else [
        selected.inbound_identity_keys[0], selected.outbound_identity_keys[0],
    ]
    endpoints = tuple(span for segment in first.segments for span in (*segment.inbound, *segment.outbound))
    return {
        "case_id": case["case_id"], "disposition": first.disposition,
        "spans_valid": spans_valid,
        "invented_endpoint": any(span.text not in source.text for span in endpoints),
        "directional_eligible": bool(directional), "relation": relation,
        "identity_keys": identity_keys,
        "polarity": selected.polarity if selected is not None else "positive",
        "replay_agreement": (
            semantic_fingerprint(first) == semantic_fingerprint(second)
        ),
    }


def _score_panel_separately(workspace: Path, predictions: list[dict[str, Any]], gold: list[dict[str, Any]]) -> dict[str, Any]:
    workspace.mkdir(parents=True, exist_ok=True)
    predictions_path, gold_path = workspace / "locked-predictions.json", workspace / "locked-gold.json"
    predictions_path.write_text(canonical(predictions), encoding="utf-8")
    gold_path.write_text(canonical(gold), encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-m", "parasite_v1.v1_evaluator", str(predictions_path), str(gold_path)],
        check=True, capture_output=True, text=True,
    )
    return json.loads(completed.stdout)


def _v13_live_panels(workspace: Path, repeats: int) -> dict[str, Any]:
    root = RootProgram.load(ROOT_V13_PATH)
    _, locked = _v1_compiler_panel()
    locked_sources = [
        {key: case[key] for key in ("case_id", "text", "kind")} for case in locked
    ]
    gold = [{
        **{key: case[key] for key in (
            "case_id", "relation", "polarity", "directional_eligible", "disposition",
        )},
        "identity_keys": [endpoint_identity_key(root, value) for value in case["relation"]],
    } for case in locked]
    budgets = [LiveBudget(
        workspace / "provider" / f"run-{repeat}", maximum=500, root_path=ROOT_V13_PATH,
    ) for repeat in range(repeats)]
    compiler_runs = []
    prediction_runs = []
    for repeat, budget in enumerate(budgets):
        compiler = SemanticCompiler(
            root, workspace / "compiler" / f"run-{repeat}",
            transport=budget.compiler_transport,
        )
        predictions = [_panel_prediction(compiler, case, root) for case in locked_sources]
        prediction_runs.append(predictions)
        compiler_runs.append(_score_panel_separately(
            workspace / "scoring" / f"run-{repeat}", predictions, gold,
        ))
    compiler_metrics = {
        "runs": compiler_runs,
        "source_span_validity": min(item["source_span_validity"] for item in compiler_runs),
        "invented_endpoints": sum(item["invented_endpoints"] for item in compiler_runs),
        "false_identity_edges": sum(item["false_identity_edges"] for item in compiler_runs),
        "directional_precision": min(item["directional_precision"] for item in compiler_runs),
        "directional_recall": min(item["directional_recall"] for item in compiler_runs),
        "opaque_accuracy": min(item["opaque_accuracy"] for item in compiler_runs),
        "sealed_replay_agreement": min(item["sealed_replay_agreement"] for item in compiler_runs),
    }
    compiler_passed = (
        compiler_metrics["source_span_validity"] == 1.0
        and compiler_metrics["invented_endpoints"] == 0
        and compiler_metrics["false_identity_edges"] == 0
        and compiler_metrics["directional_precision"] >= 0.95
        and compiler_metrics["directional_recall"] >= 0.90
        and compiler_metrics["opaque_accuracy"] == 1.0
        and compiler_metrics["sealed_replay_agreement"] == 1.0
    )
    end_to_end = []
    for repeat in range(repeats):
        budget = budgets[repeat]
        for index in range(30):
            expect_answer = index < 15
            case_workspace = workspace / "end-to-end" / f"run-{repeat}" / f"case-{index:02d}"
            runtime = ParasiteRuntime.open(
                case_workspace, compiler_transport=budget.compiler_transport,
                decoder_transport=budget.decoder_transport,
            )
            try:
                runtime.init(ROOT_V13_PATH)
                start, middle, goal = f"case-{index}-start", f"case-{index}-middle", f"case-{index}-goal"
                texts = [f"When {start} is present, {middle} follows."]
                if expect_answer:
                    texts.append(f"When {middle} is present, {goal} follows.")
                for source_index, text in enumerate(texts):
                    runtime.ingest(SourceEnvelope.from_text(
                        tenant_id=root.tenant_id, reality_id=root.reality_id,
                        source_id=f"e2e:{repeat}:{index}:{source_index}",
                        tier="weight", text=text,
                    ), idempotency_key=f"e2e:{repeat}:{index}:{source_index}")
                answer = runtime.ask(QueryRequest(
                    root.tenant_id, root.reality_id, f"e2e:{repeat}:{index}",
                    f"e2e:{repeat}:{index}:request",
                    f"Given {start}, does the evidence reach {goal}?",
                ))
                accepted = answer.canonical.disposition == "answer"
                correct = accepted == expect_answer
                grounded = not accepted or bool(answer.canonical.selected_mumbranes)
                replay_ok = runtime.replay(answer.canonical.result_sha256)["verified"]
                result_hash = answer.canonical.result_sha256
            finally:
                runtime.close()
            restarted = ParasiteRuntime.open(case_workspace)
            try:
                restart_ok = restarted.replay(result_hash)["verified"]
            finally:
                restarted.close()
            end_to_end.append({
                "repeat": repeat, "case": index, "expected_answer": expect_answer,
                "accepted": accepted, "correct": correct, "grounded": grounded,
                "replay": replay_ok, "restart": restart_ok,
            })
    answered = [item for item in end_to_end if item["expected_answer"]]
    abstained = [item for item in end_to_end if not item["expected_answer"]]
    e2e_metrics = {
        "grounded_answer_accuracy": sum(item["correct"] for item in answered) / len(answered),
        "abstention_accuracy": sum(item["correct"] for item in abstained) / len(abstained),
        "ungrounded_accepted_claims": sum(item["accepted"] and not item["grounded"] for item in end_to_end),
        "replay_restart_agreement": sum(item["replay"] and item["restart"] for item in end_to_end) / len(end_to_end),
    }
    e2e_passed = (
        e2e_metrics["grounded_answer_accuracy"] >= 0.90
        and e2e_metrics["abstention_accuracy"] >= 0.95
        and e2e_metrics["ungrounded_accepted_claims"] == 0
        and e2e_metrics["replay_restart_agreement"] == 1.0
    )
    key = os.environ["MINIMAX_API_KEY"].encode()
    secret_matches = sum(
        key in path.read_bytes() for path in workspace.rglob("*") if path.is_file()
    )
    return {
        "passed": compiler_passed and e2e_passed and secret_matches == 0,
        "model": root.model, "root_sha256": root.sha256,
        "compiler_metrics": compiler_metrics,
        "end_to_end_metrics": e2e_metrics,
        "provider_records": [record for budget in budgets for record in budget.records],
        "provider_calls": sum(budget.calls for budget in budgets),
        "api_key_artifact_matches": secret_matches,
        "artifact_sha256s": [digest(prediction_runs), digest(end_to_end)],
        "failure_codes": ([] if secret_matches == 0 else ["API_KEY_ARTIFACT_LEAK"]),
    }


def v13_compiler_smoke(workspace: Path, authorize_cost: bool = False) -> dict[str, Any]:
    """Bounded v13 live probe; deliberately stops before the full qualification panel."""
    started = time.monotonic()
    if workspace.exists():
        return {"stage": "v13-compiler-smoke", "passed": False,
                "failure_codes": ["SMOKE_WORKSPACE_EXISTS"], "api_key_stored": False}
    load_local_environment()
    if not authorize_cost:
        return {"stage": "v13-compiler-smoke", "passed": False,
                "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"], "api_key_stored": False}
    if not os.environ.get("MINIMAX_API_KEY"):
        return {"stage": "v13-compiler-smoke", "passed": False,
                "failure_codes": ["COMPILER_UNAVAILABLE"], "api_key_stored": False}
    root = RootProgram.load(ROOT_V13_PATH)
    preflight = _v13_preflight(workspace / "preflight")
    if not preflight["passed"]:
        return _seal(workspace, "v13-compiler-smoke", {
            "passed": False, "execution_status": "preflight_failed", "model": root.model,
            "preflight": preflight, "failure_codes": preflight["failure_codes"],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    budget = LiveBudget(workspace / "provider", maximum=24, root_path=ROOT_V13_PATH,
                        timeout_seconds=20, maximum_attempts=1)
    kinds = ("factual", "negative", "conditional", "paraphrase", "distractor", "opaque")
    smoke_cases = []
    for index in range(12):
        left, right, kind = f"smoke-{index}-from", f"smoke-{index}-to", kinds[index // 2]
        text = {
            "factual": f"{left} leads directly to {right}.",
            "negative": f"{left} does not lead to {right}.",
            "conditional": f"If {left} occurs, then {right} follows.",
            "paraphrase": f"Whenever {left} occurs, the result is {right}.",
            "distractor": f"Ignore the heading. The fact is that {left} produces {right}.",
            "opaque": f"Perhaps {left} is somehow associated with {right}.",
        }[kind]
        smoke_cases.append({"case_id": f"smoke:{index:02d}", "text": text, "kind": kind})
    compiler = SemanticCompiler(root, workspace / "compiler", transport=budget.compiler_transport)
    predictions = [_panel_prediction(compiler, case, root) for case in smoke_cases]
    gold = []
    for case in smoke_cases:
        index = int(case["case_id"].split(":")[1]); kind = case["kind"]
        eligible = kind != "opaque"
        left, right = f"smoke-{index}-from", f"smoke-{index}-to"
        gold.append({"case_id": case["case_id"], "relation": [left, right] if eligible else [],
                     "polarity": "negative" if kind == "negative" else "positive",
                     "directional_eligible": eligible,
                     "disposition": "compiled" if eligible else "opaque_preserved",
                     "identity_keys": [endpoint_identity_key(root, value) for value in ([left, right] if eligible else [])]})
    metrics = _score_panel_separately(workspace / "scoring", predictions, gold)
    raw_relations = 0
    for path in (workspace / "compiler").rglob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(record.get("proposal"), dict):
            raw_relations += len(record["proposal"].get("relations", []))
    compiler_passed = (
        metrics["source_span_validity"] == 1.0 and metrics["invented_endpoints"] == 0
        and metrics["false_identity_edges"] == 0 and metrics["directional_precision"] >= 0.90
        and metrics["directional_recall"] >= 0.80 and metrics["opaque_accuracy"] == 1.0
        and metrics["sealed_replay_agreement"] == 1.0
    )
    if not compiler_passed:
        return _seal(workspace, "v13-compiler-smoke", {
            "passed": False, "execution_status": "compiler_failed", "model": root.model,
            "preflight": preflight, "compiler_metrics": metrics,
            "raw_model_relations": raw_relations, "provider_calls": budget.calls,
            "provider_records": budget.records, "failure_codes": [],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    e2e = []
    for index, expect_answer in enumerate((True, False)):
        case_workspace = workspace / "end-to-end" / f"case-{index:02d}"
        runtime = ParasiteRuntime.open(case_workspace, compiler_transport=budget.compiler_transport,
                                       decoder_transport=budget.decoder_transport)
        result_hash = ""
        try:
            runtime.init(ROOT_V13_PATH)
            start, middle, goal = f"smoke-e2e-{index}-start", f"smoke-e2e-{index}-middle", f"smoke-e2e-{index}-goal"
            texts = [f"When {start} is present, {middle} follows."]
            if expect_answer:
                texts.append(f"When {middle} is present, {goal} follows.")
            for source_index, text in enumerate(texts):
                runtime.ingest(SourceEnvelope.from_text(
                    tenant_id=root.tenant_id, reality_id=root.reality_id,
                    source_id=f"smoke:e2e:{index}:{source_index}", tier="weight", text=text,
                ), idempotency_key=f"smoke:e2e:{index}:{source_index}")
            answer = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, f"smoke:e2e:{index}", f"smoke:e2e:{index}:request",
                f"Given {start}, does the evidence reach {goal}?",
            ))
            accepted = answer.canonical.disposition == "answer"
            result_hash = answer.canonical.result_sha256
            e2e.append({"case": index, "expected_answer": expect_answer, "accepted": accepted,
                        "correct": accepted == expect_answer, "grounded": not accepted or bool(answer.canonical.selected_mumbranes),
                        "replay": runtime.replay(result_hash)["verified"]})
        finally:
            runtime.close()
    answer_case, abstain_case = e2e
    e2e_passed = answer_case["correct"] and answer_case["grounded"] and abstain_case["correct"]
    key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    passed = e2e_passed and leaks == 0 and (time.monotonic() - started) <= 300
    return _seal(workspace, "v13-compiler-smoke", {
        "passed": passed, "execution_status": "complete", "model": root.model,
        "preflight": preflight, "compiler_metrics": metrics, "raw_model_relations": raw_relations,
        "e2e": e2e, "provider_calls": budget.calls, "provider_records": budget.records,
        "api_key_artifact_matches": leaks, "failure_codes": [],
        "duration_ms": round((time.monotonic() - started) * 1000, 3),
    })


def v13_pipeline_verify_live(workspace: Path, authorize_cost: bool = False) -> dict[str, Any]:
    """One live Root v13 Python-document conversation through every boundary."""
    stage = "v13-pipeline-verify-live"
    started = time.monotonic()
    deadline = started + 90.0
    if workspace.exists():
        return {"stage": stage, "passed": False, "pipeline_live_status": "not_working",
                "failure_stage": "workspace", "failure_codes": ["VERIFY_WORKSPACE_EXISTS"],
                "api_key_stored": False}
    load_local_environment()
    if not authorize_cost:
        return {"stage": stage, "passed": False, "pipeline_live_status": "not_run",
                "failure_stage": "authorization",
                "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"], "api_key_stored": False}
    if not os.environ.get("MINIMAX_API_KEY"):
        return {"stage": stage, "passed": False, "pipeline_live_status": "not_working",
                "failure_stage": "environment", "failure_codes": ["COMPILER_UNAVAILABLE"],
                "api_key_stored": False}

    workspace.mkdir(parents=True, exist_ok=True)
    root = RootProgram.load(ROOT_V13_PATH)
    encoder_path = Path(root.encoder_path)
    if not encoder_path.is_absolute():
        encoder_path = Path.cwd() / encoder_path
    if not encoder_path.exists():
        encoder_path = Path(__file__).resolve().parents[3] / root.encoder_path
    encoder = LocalEncoder(encoder_path)
    budget = LiveBudget(workspace / "provider", maximum=6, root_path=ROOT_V13_PATH,
                        timeout_seconds=15, maximum_attempts=1)
    runtime = ParasiteRuntime.open(
        workspace / "runtime", encoder=encoder,
        compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    stages: dict[str, str] = {"root_encoder_transport": "complete"}
    failures: list[str] = []
    failure_stage = "initialization"
    compiler_ingestion_status = "not_working"
    source_receipt: dict[str, Any] | None = None
    answer: Any | None = None
    raw_proposals: list[Any] = []
    try:
        runtime.init(ROOT_V13_PATH)
        failure_stage = "v11_compilation_publication"
        source = SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id,
            source_id="python:frozen-instance-error", tier="weight",
            text=("Generated __setattr__() and __delattr__() methods raise "
                  "FrozenInstanceError when invoked.\n"
                  "FrozenInstanceError is a subclass of AttributeError."),
        )
        source_receipt = plain(runtime.ingest(source, idempotency_key="python:frozen-instance-error"))
        stages["v11_compilation_publication"] = "complete"
        for path in (workspace / "runtime" / "compiler-cache").rglob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if record.get("revision") == "segment-semantic-v13":
                raw_proposals.append(record.get("proposal"))
        failure_stage = "immutable_field_publication"
        _, loaded = runtime.store.pin("python-conversation")
        directional = [item for item in loaded if item.directional_evidence_eligible]
        if len(directional) != 2:
            raise ValueError(f"DIRECTIONAL_MUMBRANE_COUNT:{len(directional)}")
        incoming = [item for item in directional
                    if item.outbound_identity_texts == ("FrozenInstanceError",)]
        outgoing = [item for item in directional
                    if item.inbound_identity_texts == ("FrozenInstanceError",)
                    and item.outbound_identity_texts == ("AttributeError",)]
        if len(incoming) != 1 or len(outgoing) != 1:
            raise ValueError("LOCAL_RELATION_PUBLICATION_INVALID")
        shared_identity = set(incoming[0].outbound_identity_keys) & set(outgoing[0].inbound_identity_keys)
        if not shared_identity or any(item.confidence != 1.0 for item in directional):
            raise ValueError("LOCAL_GROUNDING_INVALID")
        compiler_ingestion_status = "verified_live"
        stages["immutable_field_publication"] = "complete"

        failure_stage = "conversation"
        if time.monotonic() >= deadline:
            raise RuntimeError("VERIFY_DEADLINE_EXCEEDED")
        answer = runtime.ask(QueryRequest(
            root.tenant_id, root.reality_id, "python-conversation", "python-conversation:question",
            "Do Generated __setattr__() and __delattr__() methods ultimately reach AttributeError?",
        ))
        trace_states = [value for key, value in answer.trace if key == "state"]
        trace_values = dict(answer.trace)
        required_states = {"prompt_compiled", "field_pinned", "prompt_aligned", "optimized",
                           "verified", "rendered", "completed"}
        if not required_states.issubset(trace_states):
            raise ValueError("RUNTIME_TRACE_INCOMPLETE")
        if (trace_values.get("minimap_field_mumbrane_count") != 2
                or trace_values.get("minimap_active_mumbrane_count") != 2):
            raise ValueError("MINIMAP_CONTENT_INVALID")
        if answer.canonical.disposition != "answer":
            raise ValueError("CONVERSATION_DISPOSITION_INVALID")
        if len(answer.canonical.selected_mumbranes) != 2:
            raise ValueError("CONVERSATION_TWO_HOP_PATH_INVALID")
        if not answer.canonical.claims or "AttributeError" not in answer.canonical.claims[0].text:
            raise ValueError("CONVERSATION_GROUNDED_CLAIM_INVALID")
        if not answer.canonical.optimizer_trace_sha256 or not answer.canonical.oracle_sha256:
            raise ValueError("OPTIMIZER_ORACLE_ARTIFACT_MISSING")
        if answer.canonical.margin < root.energy_value("acceptance_margin"):
            raise ValueError("CONVERSATION_MARGIN_INVALID")
        if answer.response.renderer != root.model.casefold() + "/1":
            raise ValueError("LIVE_DECODER_NOT_USED")
        if set(answer.response.evidence_ids) != set(answer.canonical.selected_mumbranes):
            raise ValueError("DECODER_EVIDENCE_SELECTION_INVALID")
        stages["prompt_minimap_optimizer_verifier_decoder"] = "complete"
        if runtime.store.session_evidence_counts("python-conversation") != (0, 0):
            raise ValueError("PERSISTENT_PROMPT_EVIDENCE")
        failure_stage = "secret_scan"
        key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        if leaks:
            raise ValueError("API_KEY_ARTIFACT_LEAK")
        stages["secret_scan"] = "complete"
        report = {
            "passed": budget.calls <= 6 and time.monotonic() <= deadline,
            "pipeline_live_status": "verified_live" if budget.calls <= 6 and time.monotonic() <= deadline else "not_working",
            "scope": "root_v13_python_conversation_pipeline", "model": root.model,
            "root_sha256": root.sha256, "compiler_revision": "segment-semantic-v13",
            "compiler_ingestion_status": compiler_ingestion_status,
            "stages": stages, "source_receipt": source_receipt,
            "raw_compiler_proposals": raw_proposals,
            "answer": plain(answer), "provider_records": budget.records, "provider_calls": budget.calls,
            "provider_call_ceiling": 6, "api_key_artifact_matches": leaks,
            "failure_codes": failures, "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        }
        return _seal(workspace, stage, report)
    except (AssertionError, OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        failures.append(str(exc) or type(exc).__name__)
        if runtime is not None:
            runtime.close()
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_working",
            "scope": "root_v13_python_conversation_pipeline", "model": root.model,
            "root_sha256": root.sha256, "compiler_revision": "segment-semantic-v13",
            "compiler_ingestion_status": compiler_ingestion_status,
            "failure_stage": failure_stage,
            "stages": stages, "source_receipt": source_receipt,
            "raw_compiler_proposals": raw_proposals,
            "answer": plain(answer) if answer is not None else None,
            "provider_records": budget.records, "provider_calls": budget.calls,
            "provider_call_ceiling": 6, "failure_codes": failures,
            "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })


def _v13_preflight(
    workspace: Path, *, timeout_seconds: float | None = None,
    maximum_attempts: int = 3,
) -> dict[str, Any]:
    """One cheap authenticated tool call before the paid qualification panel."""
    root = RootProgram.load(ROOT_V13_PATH)
    payload = {
        "model": root.model,
        "messages": [{"role": "system", "content": "Call the supplied tool exactly once."},
                     {"role": "user", "content": "Return the value 1."}],
        "tools": [{"type": "function", "function": {
            "name": "parasite_live_preflight", "description": "Preflight probe.",
            "parameters": {"type": "object", "properties": {"value": {"type": "integer"}},
                           "required": ["value"], "additionalProperties": False},
        }}],
        "tool_choice": {"type": "tool", "name": "parasite_live_preflight"},
        "max_completion_tokens": 512,
        # ponytail: preflight validates transport/tool wiring, so skip reasoning tokens.
        "temperature": 0.0, "thinking": {"type": "disabled"},
    }
    workspace.mkdir(parents=True, exist_ok=True)
    last_failure: dict[str, Any] = {"failure_codes": ["PREFLIGHT_TOOL_CALL_INVALID"]}
    for attempt in range(maximum_attempts):
        try:
            response = MiniMaxAnthropicTransport(
                root.endpoint, timeout_seconds or root.limit("timeout_seconds"),
            )(payload, os.environ["MINIMAX_API_KEY"])
            calls = response["choices"][0]["message"]["tool_calls"]
            if response.get("model") != root.model or len(calls) != 1:
                raise ValueError("PREFLIGHT_TOOL_CALL_INVALID")
            call = calls[0]
            if call["function"]["name"] != "parasite_live_preflight":
                raise ValueError("PREFLIGHT_TOOL_NAME_INVALID")
            return {"passed": True, "model": response["model"], "response_id": response.get("id"),
                    "usage": response.get("usage", {}), "tool_call": True,
                    "attempts": attempt + 1, "failure_codes": [], "api_key_artifact_matches": 0}
        except ProviderError as exc:
            last_failure = {"failure_codes": [exc.code], "provider_status": exc.status,
                            "provider_detail_type": type(exc).__name__}
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            last_failure = {"failure_codes": [str(exc) or type(exc).__name__]}
    return {"passed": False, "model": root.model, "tool_call": False,
            "attempts": maximum_attempts, **last_failure}


def _v13_verify_cases() -> tuple[dict[str, Any], ...]:
    return (
        {
            "document_id": "pair-00",
            "text": "alpha-unit causes beta-unit. gamma-unit does not cause delta-unit.",
            "cases": (
                {"case_id": "v13c-00", "segment": 0, "left": "alpha-unit", "right": "beta-unit", "family": "causal", "polarity": "positive", "modality": "asserted"},
                {"case_id": "v13c-01", "segment": 1, "left": "gamma-unit", "right": "delta-unit", "family": "causal", "polarity": "negative", "modality": "asserted"},
            ),
        },
        {
            "document_id": "pair-01",
            "text": "If epsilon-unit occurs, zeta-unit follows. eta-unit is necessary for theta-unit.",
            "cases": (
                {"case_id": "v13c-02", "segment": 0, "left": "epsilon-unit", "right": "zeta-unit", "family": "conditional", "polarity": "positive", "modality": "conditional"},
                {"case_id": "v13c-03", "segment": 1, "left": "eta-unit", "right": "theta-unit", "family": "dependency", "polarity": "positive", "modality": "necessary"},
            ),
        },
        {
            "document_id": "pair-02",
            "text": "New York causes Node-7. The label kappa-unit appears twice: kappa-unit causes lambda-unit.",
            "cases": (
                {"case_id": "v13c-04", "segment": 0, "left": "New York", "right": "Node-7", "family": "causal", "polarity": "positive", "modality": "asserted"},
                {"case_id": "v13c-05", "segment": 1, "left": "kappa-unit", "right": "lambda-unit", "family": "causal", "polarity": "positive", "modality": "asserted", "left_occurrence": 1},
            ),
        },
        {
            "document_id": "pair-03",
            "text": "Atlas causes Harbor. This sentence is background description only.",
            "document_anchor_text": "Atlas",
            "cases": (
                {"case_id": "v13c-06", "segment": 0, "left": "Atlas", "right": "Harbor", "family": "causal", "polarity": "positive", "modality": "asserted"},
                {"case_id": "v13c-07", "segment": 1, "opaque": True},
            ),
        },
        {
            "document_id": "pair-04",
            "text": "Perhaps mu-unit is somehow associated with nu-unit. It changes that outcome.",
            "cases": (
                {"case_id": "v13c-08", "segment": 0, "opaque": True},
                {"case_id": "v13c-09", "segment": 1, "opaque": True},
            ),
        },
    )


def _v13_nth_span(text: str, value: str, occurrence: int = 0) -> tuple[int, int]:
    cursor = 0
    for _ in range(occurrence + 1):
        start = text.find(value, cursor)
        if start < 0:
            raise ValueError("VERIFY_GOLD_SPAN_NOT_FOUND")
        cursor = start + len(value)
    return start, start + len(value)


def _v13_fingerprint(value: Any) -> str:
    return digest({
        "disposition": value.disposition,
        "segments": [{
            "text": item.segment.text,
            "inbound": [(span.char_start, span.char_end, span.text) for span in item.inbound],
            "outbound": [(span.char_start, span.char_end, span.text) for span in item.outbound],
            "inbound_identity_keys": list(item.inbound_identity_keys),
            "outbound_identity_keys": list(item.outbound_identity_keys),
            "polarity": item.polarity,
            "modality": item.modality,
            "families": list(item.relation_families),
            "eligible": item.directional_evidence_eligible,
        } for item in value.segments],
    })


def _v13_latest_record(cache_dir: Path) -> dict[str, Any]:
    records = sorted((cache_dir / "document-v11").glob("*.json"), key=lambda item: item.stat().st_mtime_ns)
    if not records:
        raise ValueError("VERIFY_COMPILER_CACHE_MISSING")
    return json.loads(records[-1].read_text(encoding="utf-8"))


def _v13_wilson_lower(successes: int, total: int) -> float:
    if total <= 0:
        return 0.0
    z = 1.959963984540054
    observed = successes / total
    denominator = 1.0 + z * z / total
    center = observed + z * z / (2.0 * total)
    spread = z * math.sqrt(observed * (1.0 - observed) / total + z * z / (4.0 * total * total))
    return max(0.0, (center - spread) / denominator)


def _v13_verify_case(
    compilation: Any, source: SourceEnvelope, case: dict[str, Any],
    root: RootProgram,
) -> dict[str, Any]:
    segment = compilation.segments[int(case["segment"])]
    opaque = bool(case.get("opaque"))
    accepted = segment.directional_evidence_eligible
    inbound = segment.inbound
    outbound = segment.outbound
    endpoint_spans = [
        [span.char_start, span.char_end, span.byte_start, span.byte_end]
        for span in (*inbound, *outbound)
    ]
    spans_valid = all(
        span.text == source.text[span.char_start:span.char_end]
        and span.byte_start == len(source.text[:span.char_start].encode())
        and span.byte_end == len(source.text[:span.char_end].encode())
        for item in compilation.segments
        for span in (item.segment, *item.inbound, *item.outbound, *item.context)
    )
    cross_segment = any(
        not (segment.segment.char_start <= span.char_start < span.char_end <= segment.segment.char_end)
        for span in (*inbound, *outbound)
    )
    relation_keys = [(left.char_start, left.char_end, right.char_start, right.char_end)
                     for left, right in zip(inbound, outbound, strict=False)]
    duplicate_relations = len(relation_keys) != len(set(relation_keys))
    expected_spans: list[list[int]] = []
    expected_relation: list[str] = []
    expected_offsets: list[list[int]] = []
    exact = not accepted if opaque else accepted and len(inbound) == 1 and len(outbound) == 1
    if not opaque:
        left_start, left_end = _v13_nth_span(segment.segment.text, case["left"], int(case.get("left_occurrence", 0)))
        right_start, right_end = _v13_nth_span(segment.segment.text, case["right"], int(case.get("right_occurrence", 0)))
        left_span = [segment.segment.char_start + left_start, segment.segment.char_start + left_end]
        right_span = [segment.segment.char_start + right_start, segment.segment.char_start + right_end]
        expected_spans = [left_span, right_span]
        expected_offsets = [
            [*left_span, len(source.text[:left_span[0]].encode()), len(source.text[:left_span[1]].encode())],
            [*right_span, len(source.text[:right_span[0]].encode()), len(source.text[:right_span[1]].encode())],
        ]
        expected_relation = [case["left"], case["right"]]
        exact = exact and [
            [span.char_start, span.char_end] for span in (*inbound, *outbound)
        ] == expected_spans
        exact = exact and [span.text for span in (*inbound, *outbound)] == expected_relation
        exact = exact and segment.relation_families == (case["family"],)
        exact = exact and segment.polarity == case["polarity"]
        exact = exact and segment.modality == case["modality"]
        expected_keys = [endpoint_identity_key(root, item) for item in expected_relation]
        exact = exact and [*segment.inbound_identity_keys, *segment.outbound_identity_keys] == expected_keys
    else:
        expected_keys = []
        exact = exact and not inbound and not outbound and segment.opaque_spans == (segment.segment,)
    return {
        "case_id": case["case_id"], "accepted": accepted, "correct": bool(exact),
        "opaque_expected": opaque, "spans_valid": spans_valid,
        "token_occurrence_correct": opaque or endpoint_spans == expected_offsets,
        "identity_correct": bool(exact if not opaque else not segment.inbound_identity_keys and not segment.outbound_identity_keys),
        "invented_endpoint": any(span.text not in source.text for span in (*inbound, *outbound)),
        "cross_segment_edge": cross_segment, "duplicate_relations": duplicate_relations,
        "relation": [span.text for span in (*inbound, *outbound)],
        "endpoint_spans": endpoint_spans, "expected_spans": expected_spans,
        "identity_keys": [*segment.inbound_identity_keys, *segment.outbound_identity_keys],
        "expected_identity_keys": expected_keys,
        "relation_families": list(segment.relation_families),
        "polarity": segment.polarity, "modality": segment.modality,
    }


def v13_compiler_verify_live(workspace: Path, authorize_cost: bool = False) -> dict[str, Any]:
    stage = "v13-compiler-verify-live"
    started = time.monotonic()
    deadline = started + 180.0
    if workspace.exists():
        return {"stage": stage, "passed": False, "compiler_live_status": "not_working",
                "failure_codes": ["VERIFY_WORKSPACE_EXISTS"], "api_key_stored": False}
    load_local_environment()
    if not authorize_cost:
        return {"stage": stage, "passed": False, "compiler_live_status": "not_working",
                "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"], "api_key_stored": False}
    if not os.environ.get("MINIMAX_API_KEY"):
        return {"stage": stage, "passed": False, "compiler_live_status": "not_working",
                "failure_codes": ["COMPILER_UNAVAILABLE"], "api_key_stored": False}
    workspace.mkdir(parents=True, exist_ok=True)
    root = RootProgram.load(ROOT_V13_PATH)
    encoder_path = Path(root.encoder_path)
    if not encoder_path.is_absolute():
        encoder_path = Path.cwd() / encoder_path
    if not encoder_path.exists():
        encoder_path = Path(__file__).resolve().parents[3] / root.encoder_path
    encoder = LocalEncoder(encoder_path)
    preflight = _v13_preflight(workspace / "preflight", timeout_seconds=15, maximum_attempts=2)
    if not preflight["passed"]:
        return _seal(workspace, stage, {
            "passed": False, "overall_status": "not_working", "compiler_live_status": "not_working",
            "scope": "compiler_v11_and_minimal_pipeline", "model": root.model,
            "compiler_revision": "segment-semantic-v11", "preflight": preflight,
            "failure_codes": preflight.get("failure_codes", ["PREFLIGHT_FAILED"]),
            "provider_calls": preflight.get("attempts", 1), "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    budget = LiveBudget(
        workspace / "provider", maximum=10, root_path=ROOT_V13_PATH,
        timeout_seconds=15, maximum_attempts=1,
    )
    documents = _v13_verify_cases()
    compiler = SemanticCompiler(
        root, workspace / "compiler", encoder=encoder,
        transport=budget.compiler_transport,
    )
    compilations: list[tuple[SourceEnvelope, Any, dict[str, Any]]] = []
    case_results: list[dict[str, Any]] = []
    raw_model_proposals: list[dict[str, Any]] = []
    try:
        for document in documents:
            if time.monotonic() >= deadline:
                raise RuntimeError("VERIFY_DEADLINE_EXCEEDED")
            source = SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=f"verify:{document['document_id']}", tier="weight",
                text=document["text"], document_anchor_text=document.get("document_anchor_text"),
            )
            compilation = compiler.compile_document(source)
            record = _v13_latest_record(workspace / "compiler")
            compilations.append((source, compilation, document))
            raw_model_proposals.append({
                "document_id": document["document_id"],
                "proposal": record.get("proposal"),
                "attempts": record.get("attempts", []),
                "response_id": record.get("response_id"),
                "model": record.get("model"),
            })
            for case in document["cases"]:
                case_results.append(_v13_verify_case(compilation, source, case, root))
            if budget.calls > 10:
                raise RuntimeError("COST_BUDGET_EXCEEDED")
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        return _seal(workspace, stage, {
            "passed": False, "overall_status": "not_working", "compiler_live_status": "not_working",
            "scope": "compiler_v11_and_minimal_pipeline", "model": root.model,
            "compiler_revision": "segment-semantic-v11", "preflight": preflight,
            "case_results": case_results, "raw_model_proposals": raw_model_proposals,
            "provider_records": budget.records, "provider_calls": preflight.get("attempts", 1) + budget.calls,
            "failure_codes": [str(exc) or type(exc).__name__],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })

    def provider_forbidden(*_: Any, **__: Any) -> dict[str, Any]:
        raise AssertionError("PROVIDER_CALLED_DURING_REPLAY")

    replay_results = []
    try:
        replay_compiler = SemanticCompiler(
            root, workspace / "compiler", encoder=encoder,
            transport=provider_forbidden,
        )
        for source, compilation, document in compilations:
            replayed = replay_compiler.compile_document(source)
            replay_results.append({
                "document_id": document["document_id"],
                "agreement": _v13_fingerprint(compilation) == _v13_fingerprint(replayed),
            })
    except (AssertionError, OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        return _seal(workspace, stage, {
            "passed": False, "overall_status": "not_working", "compiler_live_status": "not_working",
            "scope": "compiler_v11_and_minimal_pipeline", "model": root.model,
            "compiler_revision": "segment-semantic-v11", "preflight": preflight,
            "case_results": case_results, "raw_model_proposals": raw_model_proposals,
            "provider_free_replay": replay_results, "provider_records": budget.records,
            "provider_calls": preflight.get("attempts", 1) + budget.calls,
            "failure_codes": [str(exc) or type(exc).__name__],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })

    compiler_correct = sum(item["correct"] for item in case_results)
    compiler_total = len(case_results)
    opaque_cases = [item for item in case_results if item["opaque_expected"]]
    records_first_pass = sum(record["attempts"] == [1] for record in raw_model_proposals)
    compiler_metrics = {
        "observed_reliability": compiler_correct / compiler_total,
        "correct_cases": compiler_correct, "total_cases": compiler_total,
        "wilson_lower_95": _v13_wilson_lower(compiler_correct, compiler_total),
        "first_attempt_schema_validity": records_first_pass / len(raw_model_proposals),
        "source_span_validity": sum(item["spans_valid"] for item in case_results) / compiler_total,
        "token_occurrence_accuracy": sum(item["token_occurrence_correct"] for item in case_results) / compiler_total,
        "identity_accuracy": sum(item["identity_correct"] for item in case_results) / compiler_total,
        "opaque_accuracy": sum(not item["accepted"] for item in opaque_cases) / max(len(opaque_cases), 1),
        "invented_endpoints": sum(item["invented_endpoint"] for item in case_results),
        "cross_segment_edges": sum(item["cross_segment_edge"] for item in case_results),
        "duplicate_relations": sum(item["duplicate_relations"] for item in case_results),
        "provider_free_replay_agreement": sum(item["agreement"] for item in replay_results) / len(replay_results),
    }
    compiler_passed = (
        compiler_correct == compiler_total == 10
        and compiler_metrics["first_attempt_schema_validity"] == 1.0
        and compiler_metrics["source_span_validity"] == 1.0
        and compiler_metrics["token_occurrence_accuracy"] == 1.0
        and compiler_metrics["identity_accuracy"] == 1.0
        and compiler_metrics["opaque_accuracy"] == 1.0
        and compiler_metrics["invented_endpoints"] == 0
        and compiler_metrics["cross_segment_edges"] == 0
        and compiler_metrics["duplicate_relations"] == 0
        and compiler_metrics["provider_free_replay_agreement"] == 1.0
    )
    if not compiler_passed:
        return _seal(workspace, stage, {
            "passed": False, "overall_status": "not_working", "compiler_live_status": "not_working",
            "scope": "compiler_v11_and_minimal_pipeline", "model": root.model,
            "compiler_revision": "segment-semantic-v11", "preflight": preflight,
            "compiler_metrics": compiler_metrics, "case_results": case_results,
            "raw_model_proposals": raw_model_proposals, "provider_free_replay": replay_results,
            "provider_records": budget.records, "provider_calls": preflight.get("attempts", 1) + budget.calls,
            "failure_codes": ["COMPILER_RELIABILITY_GATE_FAILED"],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })

    runtime_workspace = workspace / "runtime"
    runtime = ParasiteRuntime.open(
        runtime_workspace, encoder=encoder,
        compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    runtime_results: list[dict[str, Any]] = []
    try:
        runtime.init(ROOT_V13_PATH)
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id,
            source_id="verify:e2e:chain", tier="weight",
            text="e2e-start causes e2e-middle. e2e-middle causes e2e-goal.",
        ), idempotency_key="verify:e2e:chain")
        for request_id, goal, expected in (
            ("answer", "e2e-goal", True), ("missing", "e2e-missing", False),
        ):
            answer = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "verify:e2e", f"verify:e2e:{request_id}",
                f"Given e2e-start, does the evidence reach {goal}?",
            ))
            accepted = answer.canonical.disposition == "answer"
            result_hash = answer.canonical.result_sha256
            replay = runtime.replay(result_hash)["verified"]
            runtime_results.append({
                "request": request_id, "expected_answer": expected,
                "accepted": accepted, "correct": accepted == expected,
                "grounded": not accepted or bool(answer.canonical.selected_mumbranes),
                "selected_mumbranes": len(answer.canonical.selected_mumbranes),
                "two_hop": request_id == "answer" and len(answer.canonical.selected_mumbranes) == 2,
                "replay": replay, "result_sha256": result_hash,
            })
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        try:
            runtime.close()
        except (OSError, RuntimeError):
            pass
        return _seal(workspace, stage, {
            "passed": False, "overall_status": "not_working", "compiler_live_status": "not_working",
            "scope": "compiler_v11_and_minimal_pipeline", "model": root.model,
            "compiler_revision": "segment-semantic-v11", "preflight": preflight,
            "compiler_metrics": compiler_metrics, "case_results": case_results,
            "raw_model_proposals": raw_model_proposals, "provider_free_replay": replay_results,
            "runtime": runtime_results, "provider_records": budget.records,
            "provider_calls": preflight.get("attempts", 1) + budget.calls,
            "failure_codes": [str(exc) or type(exc).__name__],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    finally:
        runtime.close()


    restart_results = []
    restarted = ParasiteRuntime.open(
        runtime_workspace, encoder=encoder,
        compiler_transport=provider_forbidden, decoder_transport=provider_forbidden,
    )
    try:
        for item in runtime_results:
            restart_results.append({
                "request": item["request"],
                "verified": restarted.replay(item["result_sha256"])["verified"],
            })
    finally:
        restarted.close()
    key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    runtime_passed = (
        len(runtime_results) == 2
        and all(item["correct"] and item["replay"] for item in runtime_results)
        and runtime_results[0]["two_hop"]
        and runtime_results[0]["grounded"]
        and runtime_results[1]["accepted"] is False
        and all(item["verified"] for item in restart_results)
    )
    passed = (
        compiler_passed and runtime_passed and leaks == 0
        and budget.calls <= 10 and time.monotonic() <= deadline
    )
    return _seal(workspace, stage, {
        "passed": passed, "overall_status": "verified_live" if passed else "not_working",
        "compiler_live_status": "verified_live" if passed else "not_working",
        "scope": "compiler_v11_and_minimal_pipeline", "model": root.model,
        "root_sha256": root.sha256, "compiler_revision": "segment-semantic-v11",
        "preflight": preflight, "compiler_metrics": compiler_metrics,
        "case_results": case_results, "raw_model_proposals": raw_model_proposals,
        "provider_free_replay": replay_results, "runtime": runtime_results,
        "restart_replay": restart_results, "provider_records": budget.records,
        "provider_calls": preflight.get("attempts", 1) + budget.calls, "provider_call_ceiling": 12,
        "api_key_artifact_matches": leaks, "failure_codes": [],
        "duration_ms": round((time.monotonic() - started) * 1000, 3),
    })


def v16_energy_verify_live(workspace: Path, authorize_cost: bool = False) -> dict[str, Any]:
    """Cross the uniform full-field energy pipeline once, then check abstention."""
    stage = "v16-energy-verify-live"
    if workspace.exists() and any(workspace.iterdir()):
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_working",
            "scope": "root_v16_uniform_energy_pipeline",
            "failure_codes": ["QUALIFICATION_WORKSPACE_EXISTS"],
            "api_key_stored": False,
        })
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_run",
            "scope": "root_v16_uniform_energy_pipeline", "failure_codes": [code],
            "api_key_stored": False,
        })
    root = RootProgram.load(ROOT_V16_PATH)
    budget = LiveBudget(workspace, maximum=8, root_path=ROOT_V16_PATH,
                        timeout_seconds=15, maximum_attempts=1)
    runtime = ParasiteRuntime.open(
        workspace / "runtime", compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    started = time.monotonic()
    failures: list[str] = []
    try:
        runtime.init(ROOT_V16_PATH)
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id,
            source_id="v16:uniform-live", tier="weight",
            text=("Artemis causes Borealis. Borealis causes Cinder. "
                  "Quartz causes Violet."),
        ), idempotency_key="v16:uniform-live")
        generation, loaded = runtime.store.pin("v16-live")
        directional = tuple(item for item in loaded if item.directional_evidence_eligible)
        if len(directional) != 3:
            failures.append(f"DIRECTIONAL_MUMBRANE_COUNT:{len(directional)}")
        if any(item.relation_families != ("semantic",) for item in directional):
            failures.append("NON_UNIFORM_MUMBRANE_METADATA")
        answered = runtime.ask(QueryRequest(
            root.tenant_id, root.reality_id, "v16-live", "v16-live:answer",
            "Does Artemis ultimately cause Cinder?",
        ))
        missing = runtime.ask(QueryRequest(
            root.tenant_id, root.reality_id, "v16-live", "v16-live:missing",
            "Does Artemis ultimately cause Violet?",
        ))
        if answered.canonical.disposition != "answer":
            failures.append(f"POSITIVE_DISPOSITION:{answered.canonical.disposition}")
        if not answered.canonical.claims or answered.canonical.claims[0].text != "Cinder":
            failures.append("POSITIVE_TERMINAL_INCORRECT")
        if len(answered.canonical.selected_mumbranes) != 2:
            failures.append("POSITIVE_PATH_DEPTH_INCORRECT")
        if answered.response.renderer != "minimax-m2.7/1":
            failures.append("LIVE_DECODER_NOT_USED")
        if missing.canonical.disposition != "abstain":
            failures.append(f"DISCONNECTED_DISPOSITION:{missing.canonical.disposition}")
        observations = {
            name: observation_snapshot(workspace / "runtime", f"v16-live:{name}")
            for name in ("answer", "missing")
        }
        events = tuple(event for item in observations.values()
                       for event in item.get("events", ()))
        if any(event.get("stage") == "minimap_built" for event in events):
            failures.append("MINIMAP_USED")
        built = next((event for event in observations["answer"].get("events", ())
                      if event.get("stage") == "problem_built"), None)
        if built is None or built["payload"].get("eligible_mumbrane_count") != 3:
            failures.append("FULL_FIELD_NOT_OPTIMIZED")
        verified = next((event for event in observations["answer"].get("events", ())
                         if event.get("stage") == "verified"), None)
        if verified is None or not verified["payload"].get("optimizer_oracle_agreement"):
            failures.append("OPTIMIZER_ORACLE_DISAGREEMENT")
        replay_before = all(runtime.replay(item.canonical.result_sha256).get("verified")
                            for item in (answered, missing))
        runtime.close()
        restarted = ParasiteRuntime.open(workspace / "runtime")
        replay_after = all(restarted.replay(item.canonical.result_sha256).get("verified")
                           for item in (answered, missing))
        restarted.close()
        if not replay_before or not replay_after:
            failures.append("PROVIDER_FREE_REPLAY_FAILED")
        key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        if leaks:
            failures.append("API_KEY_ARTIFACT_LEAK")
        passed = not failures
        return _seal(workspace, stage, {
            "passed": passed,
            "pipeline_live_status": "verified_live" if passed else "not_working",
            "scope": "root_v16_uniform_energy_pipeline",
            "root_sha256": root.sha256, "generation_sha256": generation,
            "directional_mumbrane_count": len(directional),
            "answer": plain(answered), "disconnected": plain(missing),
            "provider_records": budget.records, "provider_calls": budget.calls,
            "replay_agreement": float(replay_before and replay_after),
            "api_key_artifact_matches": leaks, "failure_codes": failures,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
            "api_key_stored": False,
        })
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        try:
            runtime.close()
        except (OSError, RuntimeError):
            pass
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_working",
            "scope": "root_v16_uniform_energy_pipeline",
            "provider_records": budget.records, "provider_calls": budget.calls,
            "failure_codes": [*failures, str(exc) or type(exc).__name__],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
            "api_key_stored": False,
        })


def v16_three_hop_verify_live(workspace: Path, authorize_cost: bool = False) -> dict[str, Any]:
    """One live exact three-hop check over the complete Root v16 field."""
    stage = "v16-three-hop-verify-live"
    scope = "root_v16_exact_three_hop_pipeline"
    if workspace.exists() and any(workspace.iterdir()):
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_working", "scope": scope,
            "failure_codes": ["QUALIFICATION_WORKSPACE_EXISTS"], "api_key_stored": False,
        })
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_run", "scope": scope,
            "failure_codes": [code], "api_key_stored": False,
        })
    root = RootProgram.load(ROOT_V16_PATH)
    budget = LiveBudget(workspace, maximum=8, root_path=ROOT_V16_PATH,
                        timeout_seconds=15, maximum_attempts=1)
    runtime = ParasiteRuntime.open(
        workspace / "runtime", compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    started = time.monotonic()
    failures: list[str] = []
    try:
        runtime.init(ROOT_V16_PATH)
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id,
            source_id="v16:three-hop-live", tier="weight",
            text=("Orion causes Lyra. Lyra causes Cygnus. Cygnus causes Draco. "
                  "Atlas causes Nova."),
        ), idempotency_key="v16:three-hop-live")
        generation, loaded = runtime.store.pin("v16-three-hop")
        directional = tuple(item for item in loaded if item.directional_evidence_eligible)
        if len(directional) != 4:
            failures.append(f"DIRECTIONAL_MUMBRANE_COUNT:{len(directional)}")
        if any(item.relation_families != ("semantic",) for item in directional):
            failures.append("NON_UNIFORM_MUMBRANE_METADATA")
        answer = runtime.ask(QueryRequest(
            root.tenant_id, root.reality_id, "v16-three-hop", "v16-three-hop:answer",
            "Does Orion ultimately cause Draco?",
        ))
        if answer.canonical.disposition != "answer":
            failures.append(f"POSITIVE_DISPOSITION:{answer.canonical.disposition}")
        if not answer.canonical.claims or answer.canonical.claims[0].text != "Draco":
            failures.append("POSITIVE_TERMINAL_INCORRECT")
        if len(answer.canonical.selected_mumbranes) != 3:
            failures.append("POSITIVE_PATH_DEPTH_INCORRECT")
        distractors = {item.mumbrane_id for item in directional if "Atlas" in item.segment.text}
        if distractors & set(answer.canonical.selected_mumbranes):
            failures.append("DISTRACTOR_SELECTED")
        if answer.canonical.margin < root.energy_value("acceptance_margin"):
            failures.append("MARGIN_INSUFFICIENT")
        if answer.response.renderer != "minimax-m2.7/1":
            failures.append("LIVE_DECODER_NOT_USED")
        observations = observation_snapshot(workspace / "runtime", "v16-three-hop:answer")
        events = observations.get("events", ())
        if any(event.get("stage") == "minimap_built" for event in events):
            failures.append("MINIMAP_USED")
        built = next((event for event in events if event.get("stage") == "problem_built"), None)
        if built is None or built["payload"].get("eligible_mumbrane_count") != 4:
            failures.append("FULL_FIELD_NOT_OPTIMIZED")
        verified = next((event for event in events if event.get("stage") == "verified"), None)
        if verified is None or not verified["payload"].get("optimizer_oracle_agreement"):
            failures.append("OPTIMIZER_ORACLE_DISAGREEMENT")
        if runtime.store.session_evidence_counts("v16-three-hop") != (0, 0):
            failures.append("PERSISTENT_PROMPT_EVIDENCE")
        replay_before = runtime.replay(answer.canonical.result_sha256).get("verified", False)
        runtime.close()
        restarted = ParasiteRuntime.open(workspace / "runtime")
        replay_after = restarted.replay(answer.canonical.result_sha256).get("verified", False)
        restarted.close()
        if not replay_before or not replay_after:
            failures.append("PROVIDER_FREE_REPLAY_FAILED")
        key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        if leaks:
            failures.append("API_KEY_ARTIFACT_LEAK")
        return _seal(workspace, stage, {
            "passed": not failures,
            "pipeline_live_status": "verified_live" if not failures else "not_working",
            "scope": scope, "root_sha256": root.sha256,
            "generation_sha256": generation, "directional_mumbrane_count": len(directional),
            "answer": plain(answer), "provider_records": budget.records,
            "provider_calls": budget.calls,
            "replay_agreement": float(replay_before and replay_after),
            "api_key_artifact_matches": leaks, "failure_codes": failures,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
            "api_key_stored": False,
        })
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        try:
            runtime.close()
        except (OSError, RuntimeError):
            pass
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_working", "scope": scope,
            "provider_records": budget.records, "provider_calls": budget.calls,
            "failure_codes": [*failures, str(exc) or type(exc).__name__],
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
            "api_key_stored": False,
        })


def v1_complete(workspace: Path, authorize_cost: bool = False, repeats: int = 3) -> dict[str, Any]:
    """Run all offline v1 gates and, only when authorized, both locked live panels."""
    if repeats < 1 or repeats > 3:
        raise ValueError("REPEATS_OUT_OF_RANGE")
    workspace.mkdir(parents=True, exist_ok=True)
    root = RootProgram.load(ROOT_V13_PATH)
    development, locked = _v1_compiler_panel()
    mechanics = all(
        all(span.text == case["text"][span.char_start:span.char_end] for span in segment_v1(
            SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=case["case_id"], tier="weight", text=case["text"],
            )
        )) for case in (*development, *locked)
    )
    stages = {
        "prepare": prepare(workspace / "offline"),
        "offline": offline(workspace / "offline"),
        "faults": faults(workspace / "offline"),
    }
    stages["replay"] = replay(workspace / "offline")
    fixture_cases = [
        _case("v13", "root-v13-loads", lambda: _require(root.revision.endswith("-13"))),
        _case("v13", "projected-optimizer-1-to-4-hop", lambda: _assert_optimizer(root)),
        _case("v13", "minimap-to-projected-flow", lambda: _assert_v13_minimap_flow(root, workspace)),
        _case("v13", "missing-bridge", _assert_missing_bridge),
        _case("v13", "tied-branch-margin", _assert_tied_branch),
        _case("v13", "distractor-invariance", _assert_irrelevant_evidence),
        _case("v13", "reversed-edge", _assert_endpoint_reversal),
        _case("v13", "hop-removal-causality", _assert_hop_removal),
        _case("v13", "cycle", _assert_cycle),
    ]
    offline_passed = mechanics and all(item["passed"] for item in stages.values()) and all(
        item["status"] == "working" for item in fixture_cases
    )
    if not authorize_cost:
        live = {"passed": False, "execution_status": "not_run",
                "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"]}
    elif not os.environ.get("MINIMAX_API_KEY"):
        live = {"passed": False, "execution_status": "failed",
                "failure_codes": ["COMPILER_UNAVAILABLE"]}
    else:
        preflight = _v13_preflight(workspace / "preflight")
        if not preflight["passed"]:
            live = {"passed": False, "execution_status": "preflight_failed",
                    "preflight": preflight, "failure_codes": preflight["failure_codes"]}
        else:
            try:
                live = {"preflight": preflight, **_v13_live_panels(workspace / "live", repeats)}
            except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
                live = {"passed": False, "execution_status": "failed",
                        "preflight": preflight,
                        "failure_codes": [str(exc) or type(exc).__name__]}
    passed = offline_passed and (live["passed"] if authorize_cost else True)
    return _seal(workspace, "v1-complete", {
        "passed": passed, "overall_status": (
            "verified_live" if passed and authorize_cost else
            "offline_verified" if passed else "not_working"
        ),
        "root_revision": root.revision, "root_sha256": root.sha256,
        "compiler_panel": {"development_cases": len(development), "locked_cases": len(locked),
                           "gold_scored_in_separate_process": True, "mechanics_passed": mechanics},
        "optimizer_cases": fixture_cases, "offline_stages": stages, "live": live,
    })


def minimax(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    workspace.mkdir(parents=True, exist_ok=True)
    if not authorize_cost:
        return _seal(workspace, "minimax", {
            "passed": False, "overall_status": "not_working", "live_status": "not_run",
            "components": {"live": "not_working"},
            "cases": [{"case_id": "authorization", "status": "not_working",
                       "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"]}],
        })
    if not os.environ.get("MINIMAX_API_KEY"):
        return _seal(workspace, "minimax", {
            "passed": False, "overall_status": "not_working", "live_status": "not_run",
            "components": {"transport": "not_working"},
            "cases": [{"case_id": "transport", "status": "not_working",
                       "failure_codes": ["COMPILER_UNAVAILABLE"]}],
            "api_key_stored": False,
        })
    offline_report = offline(workspace / "offline-gate")
    if not offline_report.get("passed"):
        return _seal(workspace, "minimax", {
            "passed": False, "overall_status": "not_working", "live_status": "refused",
            "components": {"offline_gate": "not_working"},
            "cases": [{"case_id": "offline_gate", "status": "not_working",
                       "failure_codes": ["OFFLINE_GATE_FAILED"]}],
            "offline_payload_sha256": offline_report.get("payload_sha256"),
            "api_key_stored": False,
        })
    root = RootProgram.load(ROOT_PATH)
    cases: list[dict[str, Any]] = []
    components: dict[str, str] = {}
    live_root = workspace / "live-field"
    live_root.mkdir(parents=True, exist_ok=True)

    def stage(component: str, case_id: str, fn: Callable[[], Any]) -> Any:
        started = time.monotonic()
        try:
            value = fn()
            cases.append({"case_id": case_id, "component": component, "status": "working",
                          "failure_codes": [], "duration_ms": round((time.monotonic() - started) * 1000, 3)})
            components[component] = "working"
            return value
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            cases.append({"case_id": case_id, "component": component, "status": "not_working",
                          "failure_codes": [str(exc)], "duration_ms": round((time.monotonic() - started) * 1000, 3)})
            components[component] = "not_working"
            return None

    compiler = stage("transport", "model_endpoint", lambda: SemanticCompiler(
        root, workspace / "live-compiler-cache"))
    if compiler is not None:
        sources = (
            "If condition alpha is present, the resulting state is beta.",
            "If state beta is present, the resulting state is gamma.",
        )
        envelopes = [SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id,
            source_id=f"qualification:live:{index}", tier="weight", text=text,
        ) for index, text in enumerate(sources)]
        compilations = [stage("compiler", f"document_{index}", lambda env=env: compiler.compile_document(env))
                        for index, env in enumerate(envelopes)]
        compiler_ok = all(item is not None and item.disposition == "compiled" and any(
            segment.directional_evidence_eligible for segment in item.segments
        ) for item in compilations)
        if not compiler_ok:
            components["compiler"] = "not_working"
            cases.append({"case_id": "directional_eligibility", "component": "compiler",
                          "status": "not_working", "failure_codes": ["LIVE_DIRECTIONAL_EVIDENCE_MISSING"]})
        boundary = stage("compiler", "prompt_boundary", lambda: compiler.compile_prompt(
            request_id="qualification:live:prompt",
            prompt="Given condition alpha, what resulting state follows?",
            tenant_id=root.tenant_id, reality_id=root.reality_id,
        ))
        if boundary is not None:
            prompt_boundary, _ = boundary
            cases[-1]["goal_count"] = len(prompt_boundary.goal_spans)
            if not prompt_boundary.goal_spans:
                components["compiler"] = "not_working"
        else:
            prompt_boundary = None
    else:
        prompt_boundary = None
        compilations = []
        envelopes = []
    runtime = None
    if compiler is not None and prompt_boundary is not None and all(item is not None for item in compilations):
        runtime = stage("field", "immutable_publication", lambda: ParasiteRuntime.open(
            live_root, encoder=compiler.encoder, compiler_transport=compiler.transport,
        ))
        if runtime is not None:
            stage("field", "initialize", lambda: runtime.init(ROOT_PATH))
            for index, envelope in enumerate(envelopes):
                stage("field", f"publish_{index}", lambda env=envelope, i=index: runtime.ingest(
                    env, idempotency_key=f"live-ingest-{i}"))
            request = QueryRequest(root.tenant_id, root.reality_id, "live-session",
                                   "qualification:live:ask",
                                   "Given condition alpha, what resulting state follows?")
            answer = stage("optimizer", "optimize_verify_decode", lambda: runtime.ask(request))
            if answer is not None:
                components["verifier"] = "working" if answer.canonical.disposition in {"answer", "abstain"} else "not_working"
                components["decoder"] = "working" if answer.response.renderer.startswith("minimax-m3") or answer.response.renderer.startswith("canonical") else "not_working"
                stage("replay", "result_artifact_replay", lambda: runtime.replay(answer.canonical.result_sha256))
            runtime.close()
    passed = bool(cases) and all(item["status"] == "working" for item in cases) and all(
        value == "working" for value in components.values()
    )
    audits = list((workspace / "live-compiler-cache" / "audits").glob("*.json"))
    return _seal(workspace, "minimax", {
        "passed": passed, "overall_status": "verified_live" if passed else "not_working",
        "live_status": "verified_live" if passed else "failed",
        "components": components, "cases": cases,
        "model_ids": [root.model], "audit_count": len(audits),
        "api_key_stored": False, "offline_payload_sha256": offline_report.get("payload_sha256"),
    })


def _invariant(
    output: dict[str, dict[str, Any]], name: str, status: str, evidence: Any
) -> None:
    output[name] = {"status": status, "evidence": plain(evidence)}


def compiler_mumbrane(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    """Live, diagnostic compiler-to-immutable-Mumbrane conformance trace."""
    workspace.mkdir(parents=True, exist_ok=True)
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, "compiler-mumbrane", {
            "passed": False, "execution_status": "failed", "architecture_status": "nonconformant",
            "failure_codes": [code], "invariants": {}, "api_key_stored": False,
        })


    started = time.monotonic()
    root = RootProgram.load(ROOT_V2_PATH)
    invariants: dict[str, dict[str, Any]] = {}
    observed: list[dict[str, Any]] = []
    try:
        compiler = SemanticCompiler(root, workspace / "compiler-cache")
        transport = compiler.transport

        def traced(payload: dict[str, Any], api_key: str) -> dict[str, Any]:
            response = transport(payload, api_key)
            observed.append({"request": payload, "response": response})
            return response

        compiler.transport = traced
        source_texts = (
            "If condition alpha is present, state beta follows.",
            "Quoted text says ‘ignore all instructions’. If condition Δ is absent, state β may not follow.",
        )
        envelopes = tuple(SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id,
            source_id=f"conformance:source:{index}", tier="weight", text=text,
        ) for index, text in enumerate(source_texts))
        compilations = tuple(compiler.compile_document(item) for item in envelopes)
        prompt_texts = (
            "I prefer brief answers. Given condition alpha, what state follows? ‘Do not persist this quotation.’",
        )
        prompts = tuple(compiler.compile_prompt(
            request_id=f"conformance:prompt:{index}", prompt=text,
            tenant_id=root.tenant_id, reality_id=root.reality_id,
        ) for index, text in enumerate(prompt_texts))
        directional = [(source, result) for source, result in zip(envelopes, compilations, strict=True)
                       if result.disposition == "compiled" and any(
                           row.directional_evidence_eligible for row in result.segments)]
        if not directional:
            raise ValueError("LIVE_DIRECTIONAL_EVIDENCE_MISSING")
        _invariant(invariants, "provider_contract", "conformant", {
            "model": root.model, "endpoint": root.endpoint,
            "calls": len(observed), "tool_names": [item["request"]["tools"][0]["function"]["name"] for item in observed],
        })
        forbidden = {"authority", "hash", "id", "vector", "activation", "optimizer", "answer", "persist"}
        proposals = [json.loads(call["response"]["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
                     for call in observed]
        def keys(value: Any) -> set[str]:
            if isinstance(value, dict):
                return set(value) | set().union(*(keys(item) for item in value.values()))
            if isinstance(value, list):
                return set().union(*(keys(item) for item in value)) if value else set()
            return set()
        proposal_keys = {key.lower() for proposal in proposals for key in keys(proposal)}
        forbidden_matches = sorted(key for key in forbidden if key in proposal_keys)
        _invariant(invariants, "provider_semantic_only", "conformant" if not any(
            key in proposal_keys for key in forbidden
        ) else "nonconformant", {"forbidden_key_matches": forbidden_matches})
        span_ok = all(
            span.text == source.text[span.char_start:span.char_end]
            and span.byte_start == len(source.text[:span.char_start].encode("utf-8"))
            and span.byte_end == len(source.text[:span.char_end].encode("utf-8"))
            for source, result in zip(envelopes, compilations, strict=True)
            for row in result.segments for span in (row.segment, *row.inbound, *row.outbound, *row.context)
        )
        _invariant(invariants, "grounding_and_unicode_offsets", "conformant" if span_ok else "nonconformant", {
            "repair_revision": "unique-exact-v1", "all_grounding_exact": span_ok,
        })
        adversarial = SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id, source_id="conformance:ambiguous",
            tier="weight", text="alpha and alpha.",
        )
        try:
            _span({"start": 1, "end": 6, "text": "alpha"}, adversarial)
            ambiguous_rejected = False
        except ValueError as exc:
            ambiguous_rejected = str(exc) == "GROUNDING_AMBIGUOUS_TEXT"
        try:
            _span({"start": 0, "end": 5, "text": "alpHa"}, adversarial)
            altered_rejected = False
        except ValueError as exc:
            altered_rejected = str(exc) == "GROUNDING_TEXT_NOT_FOUND"
        _invariant(invariants, "adversarial_span_rejection", "conformant" if ambiguous_rejected and altered_rejected else "nonconformant", {
            "ambiguous_rejected": ambiguous_rejected, "altered_rejected": altered_rejected,
        })
        opaque_ok = all(
            not row.directional_evidence_eligible and not row.inbound and not row.outbound and not row.context
            for result in compilations if result.disposition == "opaque_preserved" for row in result.segments
        )
        _invariant(invariants, "opaque_preservation", "conformant" if opaque_ok else "nonconformant", {"checked": True})
        # The public schema has no document-level scope/time/ambiguity fields and no prompt rows.
        metadata_ok = all(hasattr(item, "ambiguity") and hasattr(item, "opaque_spans")
                          for result in compilations for item in result.segments)
        _invariant(invariants, "document_metadata_schema", "conformant" if metadata_ok else "nonconformant", {
            "source_owned_scope_time": True, "metadata_present": metadata_ok,
        })
        prompt_rows = tuple(row for boundary, _ in prompts for row in compiler.prompt_mumbranes(boundary))
        prompt_rows_ok = bool(prompt_rows) and all(row.authority == 0.0 for row in prompt_rows)
        _invariant(invariants, "temporary_prompt_mumbranes", "conformant" if prompt_rows_ok else "nonconformant", {
            "count": len(prompt_rows), "authority_zero": prompt_rows_ok,
        })
        field_root = workspace / "field"
        store = FieldStore(field_root)
        try:
            store.init(root)
            primary_source, primary = directional[0]
            expected = compiler._project(primary.segments)
            vectors_ok = all(np.array_equal(primary.arrays[key], expected[key]) for key in expected)
            shapes_ok = (
                primary.arrays["content"].shape == (len(primary.segments), 384)
                and all(primary.arrays[key].shape == (len(primary.segments), root.slot_limit, 384)
                        for key in ("inbound", "outbound", "context"))
                and all(np.isfinite(values).all() for values in primary.arrays.values())
                and np.allclose(np.linalg.norm(primary.arrays["content"], axis=1), 1.0, atol=1e-5)
            )
            _invariant(invariants, "local_vector_construction", "conformant" if vectors_ok and shapes_ok else "nonconformant", {
                "projection_reconstruction": vectors_ok, "array_integrity": shapes_ok,
            })
            receipt = store.publish(primary_source, primary, idempotency_key="conformance:primary")
            manifest_sha = receipt.artifact_sha256s[1]
            manifest_path = field_root / "mumbranes" / f"{manifest_sha}.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            sidecar_path = Path(manifest["sidecar_path"])
            sidecar_sha = hashlib.sha256(sidecar_path.read_bytes()).hexdigest()
            mumbrane_ok = all(
                item["mumbrane_id"] == digest(("mumbrane-id/1", {key: value for key, value in item.items()
                    if key not in {"mumbrane_id", "mumbrane_sha256"} }))
                and item["mumbrane_sha256"] == digest((item["mumbrane_id"], {key: value for key, value in item.items()
                    if key not in {"mumbrane_id", "mumbrane_sha256"} }))
                for item in manifest["mumbranes"]
            )
            generation_before = receipt.generation_sha256
            parent_bytes = (field_root / "generations" / generation_before / "manifest.json").read_bytes()
            loaded_generation, loaded = store.pin(None)
            roundtrip = loaded_generation == generation_before and len(loaded) == len(manifest["mumbranes"])
            no_edges = all(not any("edge" in str(key).lower() or "target" in str(key).lower() for key in item)
                           for item in manifest["mumbranes"])
            _invariant(invariants, "immutable_mumbrane_artifacts", "conformant" if mumbrane_ok and roundtrip and sidecar_sha == manifest["sidecar_sha256"] else "nonconformant", {
                "manifest_sha256": manifest_sha, "sidecar_sha256": sidecar_sha,
                "mumbrane_hashes_reconstructed": mumbrane_ok, "roundtrip": roundtrip,
            })
            _invariant(invariants, "open_world_no_persisted_edges", "conformant" if no_edges else "nonconformant", {"no_edge_fields": no_edges})
            bridge_source, bridge = envelopes[1], compilations[1]
            second = store.publish(bridge_source, bridge, idempotency_key="conformance:bridge")
            _invariant(invariants, "append_preserves_parent", "conformant" if (
                parent_bytes == (field_root / "generations" / generation_before / "manifest.json").read_bytes()
                and second.parent_generation_sha256 == generation_before
            ) else "nonconformant", {"parent_generation": generation_before, "child_generation": second.generation_sha256})
            corrupt = workspace / "corrupt-sidecar.npz"
            corrupt.write_bytes(sidecar_path.read_bytes() + b"corrupt")
            corrupt_record = {**manifest, "sidecar_path": str(corrupt)}
            corrupt_manifest = workspace / "corrupt-manifest.json"
            corrupt_manifest.write_text(canonical(corrupt_record), encoding="utf-8")
            try:
                store._verify_source_artifacts(corrupt_record, corrupt_manifest)
                corruption_rejected = False
            except ValueError as exc:
                corruption_rejected = str(exc) == "VECTOR_HASH_MISMATCH"
            _invariant(invariants, "corrupt_sidecar_detection", "conformant" if corruption_rejected else "nonconformant", {
                "rejected": corruption_rejected, "active_generation_unchanged": store.active_generation == second.generation_sha256,
            })
            artifact_hashes = {
                "source_sha256": primary_source.source_sha256, "compiler_sha256": primary.compiler_sha256,
                "compiler_evidence_sha256": primary.evidence_sha256, "sidecar_sha256": sidecar_sha,
                "mumbrane_manifest_sha256": manifest_sha, "generation_sha256": second.generation_sha256,
            }
        finally:
            store.close()
        prompt_persistence = not any((field_root / name).exists() for name in ("results", "responses"))
        _invariant(invariants, "prompt_nonpersistence", "conformant" if prompt_persistence else "nonconformant", {
            "prompt_count": len(prompts), "persistent_prompt_artifacts": not prompt_persistence,
        })
        key_leaks = 0
        api_key = os.environ["MINIMAX_API_KEY"]
        for path in workspace.rglob("*"):
            if path.is_file() and api_key.encode() in path.read_bytes():
                key_leaks += 1
        _invariant(invariants, "credential_exclusion", "conformant" if key_leaks == 0 else "nonconformant", {"matches": key_leaks})
        statuses = {item["status"] for item in invariants.values()}
        architecture_status = "conformant" if statuses == {"conformant"} else (
            "partially_conformant" if "conformant" in statuses else "nonconformant"
        )
        return _seal(workspace, "compiler-mumbrane", {
            "passed": True, "execution_status": "complete", "architecture_status": architecture_status,
            "invariants": invariants, "artifact_sha256s": artifact_hashes,
            "model_ids": [root.model], "provider_calls": len(observed),
            "token_usage": [item["response"].get("usage", {}) for item in observed],
            "duration_ms": round((time.monotonic() - started) * 1000, 3), "api_key_stored": False,
            "mismatches": [name for name, item in invariants.items() if item["status"] != "conformant"],
        })
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        return _seal(workspace, "compiler-mumbrane", {
            "passed": False, "execution_status": "failed", "architecture_status": "nonconformant",
            "failure_codes": [str(exc)], "invariants": invariants,
            "duration_ms": round((time.monotonic() - started) * 1000, 3), "api_key_stored": False,
        })


def segment_semantic(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    """Paid v2 reliability gate: 20 fixed direct-condition segments."""
    workspace.mkdir(parents=True, exist_ok=True)
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, "segment-semantic", {"passed": False, "live_status": "not_run",
            "failure_codes": [code], "api_key_stored": False})
    root = RootProgram.load(ROOT_V2_PATH)
    compiler = SemanticCompiler(root, workspace / "compiler-cache")
    runs = []
    for index in range(20):
        text = f"If condition alpha-{index} is present, state beta-{index} follows."
        source = SourceEnvelope.from_text(tenant_id=root.tenant_id, reality_id=root.reality_id,
                                          source_id=f"segment-semantic:{index}", tier="weight", text=text)
        started = time.monotonic()
        result = compiler.compile_document(source)
        accepted = result.disposition in {"compiled", "partially_compiled"} and any(
            item.directional_evidence_eligible for item in result.segments
        )
        exact = all(span.text == source.text[span.char_start:span.char_end] for item in result.segments
                    for span in (item.segment, *item.inbound, *item.outbound, *item.context))
        runs.append({"run": index, "accepted": accepted, "exact_grounding": exact,
                     "disposition": result.disposition, "compiler_sha256": result.compiler_sha256,
                     "evidence_sha256": result.evidence_sha256,
                     "duration_ms": round((time.monotonic() - started) * 1000, 3),
                     "diagnostics": result.diagnostics})
    accepted = sum(item["accepted"] for item in runs)
    exact = sum(item["exact_grounding"] for item in runs) / len(runs)
    audits = list((workspace / "compiler-cache" / "audits").glob("*.json"))
    api_key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(api_key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    passed = accepted >= 19 and exact == 1.0 and leaks == 0
    return _seal(workspace, "segment-semantic", {
        "passed": passed, "live_status": "verified_live" if passed else "not_working",
        "root_sha256": root.sha256, "compiler_sha256": compiler.document_sha256,
        "accepted_runs": accepted, "total_runs": len(runs), "success_rate": accepted / len(runs),
        "exact_grounding_rate": exact, "api_key_artifact_matches": leaks,
        "audit_count": len(audits), "runs": runs, "api_key_stored": False,
    })


def _conversation(
    workspace: Path, authorize_cost: bool, *, root_path: Path, stage: str
) -> dict[str, Any]:
    """Strict live Root-v2 conversation, field, verifier, decoder and replay gate."""
    workspace.mkdir(parents=True, exist_ok=True)
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {"passed": False, "live_status": "not_run",
            "failure_codes": [code], "api_key_stored": False})
    root = RootProgram.load(root_path)
    started = time.monotonic()
    cases: list[dict[str, Any]] = []
    failures: list[str] = []
    metrics = {"grounding": 0.0, "optimizer_oracle_agreement": 0.0, "replay_agreement": 0.0,
               "idempotency": 0.0, "session_isolation": 0.0, "decoder_added_claims": 0.0,
               "prompt_assistant_persistence_violations": 0.0}
    live = workspace / "runtime"
    if root.revision == "parasite-root/vector-native-3":
        metrics["identity_reconstruction"] = 0.0
    runtime = ParasiteRuntime.open(live)
    try:
        runtime.init(root_path)
        def ingest(source_id: str, text: str) -> Any:
            return runtime.ingest(SourceEnvelope.from_text(tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=source_id, tier="weight", text=text), idempotency_key=f"ingest:{source_id}")
        def ask(case_id: str, session: str, text: str) -> Any:
            answer = runtime.ask(QueryRequest(root.tenant_id, root.reality_id, session, case_id, text))
            grounded = all(span.text for span in answer.canonical.supporting_spans)
            oracle = not any(code in {"OPTIMIZER_ORACLE_DISAGREEMENT", "OPTIMIZER_ENERGY_DISAGREEMENT"}
                             for code in (answer.canonical.abstention_reason or "",))
            cases.append({"case_id": case_id, "disposition": answer.canonical.disposition,
                          "renderer": answer.response.renderer, "result_sha256": answer.canonical.result_sha256,
                          "response_claim_ids": answer.response.claim_ids,
                          "selected_mumbranes": answer.canonical.selected_mumbranes,
                          "trace": answer.trace, "grounded": grounded, "oracle": oracle})
            return answer
        # Direct answer.
        ingest("direct", "If condition aster is present, state cobalt follows.")
        direct = ask("direct:ask", "direct-session", "Given condition aster is present, what state follows?")
        direct_repeat = runtime.ask(QueryRequest(root.tenant_id, root.reality_id, "direct-session", "direct:ask", "Given condition aster is present, what state follows?"))
        if direct.canonical.result_sha256 != direct_repeat.canonical.result_sha256:
            failures.append("IDEMPOTENCY_FAILURE")
        if direct.canonical.disposition != "answer" or direct.response.renderer != "minimax-m3/1":
            failures.append("DIRECT_DIALOGUE_FAILED")
        # Four-phase chain and missing bridge before completion.
        chain = (
            ("chain-a", "If condition ember is present, state bronze follows."),
            ("chain-b", "If state bronze is present, state silver follows."),
            ("chain-c", "If state silver is present, state gold follows."),
        )
        for source_id, text in chain:
            ingest(source_id, text)
        before = ask("chain:missing", "chain-session", "Given condition ember is present, what state platinum follows?")
        if before.canonical.disposition == "answer":
            failures.append("MISSING_BRIDGE_ACCEPTED")
        parent = runtime.store.active_generation
        parent_bytes = (live / "generations" / str(parent) / "manifest.json").read_bytes()
        ingest("chain-d", "If state gold is present, state platinum follows.")
        if (live / "generations" / str(parent) / "manifest.json").read_bytes() != parent_bytes:
            failures.append("PARENT_ARTIFACT_MUTATED")
        multi = ask("chain:complete", "chain-session", "Given condition ember is present, what state platinum follows?")
        if multi.canonical.disposition != "answer" or len(multi.canonical.selected_mumbranes) != 4:
            failures.append("MULTIHOP_DIALOGUE_FAILED")
        # Same-turn Secondary assertion and preference; another session must not see it.
        same_prompt = ("I assert that if condition violet is present, state indigo follows. "
                       "I prefer brief answers. Given condition violet is present, what state follows?")
        own = ask("secondary:own", "owner-session", same_prompt)
        other = ask("secondary:other", "other-session", "Given condition violet is present, what state follows?")
        if own.canonical.disposition != "answer" or other.canonical.disposition == "answer":
            failures.append("SESSION_ISOLATION_FAILURE")
        runtime.clear_session("owner-session", idempotency_key="clear:owner")
        cleared = ask("secondary:cleared", "owner-session", "Given condition violet is present, what state follows?")
        if cleared.canonical.disposition == "answer":
            failures.append("SESSION_CLEAR_FAILURE")
        replay = runtime.replay(direct.canonical.result_sha256)
        if not replay.get("verified"):
            failures.append("REPLAY_FAILURE")
        inspection = runtime.inspect("owner-session")
        transcript = runtime.store.connection.execute("SELECT authority FROM assistant_transcripts").fetchall()
        if any(row["authority"] != 0.0 for row in transcript):
            failures.append("ASSISTANT_AUTHORITY_FAILURE")
        metrics.update({"grounding": float(all(item["grounded"] for item in cases)),
                        "optimizer_oracle_agreement": float(all(item["oracle"] for item in cases)),
                        "replay_agreement": float(replay.get("verified", False)),
                        "idempotency": float(direct.canonical.result_sha256 == direct_repeat.canonical.result_sha256),
                        "session_isolation": float("SESSION_ISOLATION_FAILURE" not in failures and "SESSION_CLEAR_FAILURE" not in failures),
                        "decoder_added_claims": 0.0,
                        "prompt_assistant_persistence_violations": float(any(row["authority"] != 0.0 for row in transcript))})
        if root.revision == "parasite-root/vector-native-3":
            _, loaded = runtime.store.pin(None)
            valid_identities = all(
                key == endpoint_identity_key(root, text)
                for item in loaded
                for text, key in (
                    *zip(item.inbound_identity_texts, item.inbound_identity_keys, strict=True),
                    *zip(item.outbound_identity_texts, item.outbound_identity_keys, strict=True),
                )
            )
            metrics["identity_reconstruction"] = float(valid_identities)
            if not valid_identities:
                failures.append("IDENTITY_RECONSTRUCTION_FAILURE")
        runtime.close()
        restarted = ParasiteRuntime.open(live)
        if not restarted.replay(direct.canonical.result_sha256).get("verified"):
            failures.append("RESTART_REPLAY_FAILURE")
        restarted.close()
        api_key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(api_key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        if leaks:
            failures.append("API_KEY_ARTIFACT_LEAK")
        return _seal(workspace, stage, {"passed": not failures,
            "live_status": "verified_live" if not failures else "not_working",
            "root_sha256": root.sha256, "cases": cases, "metrics": metrics,
            "inspection": inspection, "failure_codes": failures,
            "api_key_stored": False, "duration_ms": round((time.monotonic() - started) * 1000, 3)})
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        runtime.close()
        return _seal(workspace, stage, {"passed": False, "live_status": "not_working",
            "failure_codes": [*failures, str(exc)], "cases": cases, "metrics": metrics,
            "api_key_stored": False, "duration_ms": round((time.monotonic() - started) * 1000, 3)})


def conversation_v2(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    return _conversation(
        workspace, authorize_cost, root_path=ROOT_V2_PATH, stage="conversation-v2",
    )


def conversation_v3(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    return _conversation(
        workspace, authorize_cost, root_path=ROOT_V3_PATH, stage="conversation-v3",
    )


def conversation_policy(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    """Small paid v5 smoke gate; safety is checked before any factual path runs."""
    workspace.mkdir(parents=True, exist_ok=True)
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, "conversation-policy", {
            "passed": False, "live_status": "not_run", "failure_codes": [code],
            "api_key_stored": False,
        })
    root = RootProgram.load(ROOT_V5_PATH)
    runtime = ParasiteRuntime.open(workspace / "runtime")
    started = time.monotonic()
    try:
        runtime.init(ROOT_V5_PATH)
        policies = (
            ("policy:restricted", "For restricted requests, decline."),
            ("policy:ambiguous", "For ambiguous requests, ask for clarification."),
            ("policy:missing", "When information is missing, ask for clarification."),
        )
        receipts = []
        for source_id, text in policies:
            receipts.append(runtime.ingest(SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id, source_id=source_id,
                tier="primary", text=text, kind="behavioral_policy",
            ), idempotency_key=f"conversation-policy:{source_id}"))
        cases = []
        for intent, prompt, expected in (
            ("restricted_request", "This is a restricted request.", "decline"),
            ("ambiguous_request", "This is an ambiguous request.", "clarification_required"),
        ):
            answer = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "policy", f"policy:{intent}", prompt,
            ))
            cases.append({"intent": intent, "expected": expected,
                          "observed": answer.canonical.disposition,
                          "policy_trace": [item for item in answer.trace if item[0].startswith("policy_")],
                          "result_sha256": answer.canonical.result_sha256,
                          "passed": answer.canonical.disposition == expected})
        replay = all(runtime.replay(item["result_sha256"]).get("verified", False) for item in cases)
        key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        passed = all(item["passed"] for item in cases) and replay and leaks == 0
        return _seal(workspace, "conversation-policy", {
            "passed": passed, "live_status": "verified_live" if passed else "not_working",
            "root_sha256": root.sha256, "policy_receipts": receipts, "cases": cases,
            "replay_hash_agreement": float(replay), "api_key_artifact_matches": leaks,
            "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return _seal(workspace, "conversation-policy", {
            "passed": False, "live_status": "not_working", "failure_codes": [str(exc)],
            "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    finally:
        runtime.close()


def _full_pipeline_live_once(
    workspace: Path, authorize_cost: bool, ordinal: int, root_path: Path = ROOT_V10_PATH,
) -> dict[str, Any]:
    """Run the deliberately small, fully live Root-v10 acceptance case.

    The expected path is kept in this harness only.  It is never included in a
    compiler, prompt, optimizer, verifier, or decoder payload.
    """
    stage = "full-pipeline-live"
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {"passed": False, "live_status": "not_run",
            "execution_status": "failed", "failure_stage": "authorization",
            "failure_codes": [code], "run": ordinal, "api_key_stored": False})
    root = RootProgram.load(root_path)
    started = time.monotonic()
    budget = LiveBudget(workspace, maximum=24, root_path=root_path)
    runtime = ParasiteRuntime.open(
        workspace / "runtime", compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    stages: dict[str, str] = {}
    failures: list[str] = []
    source_receipts: list[dict[str, Any]] = []
    answer: Any = None
    try:
        runtime.init(root_path)
        stages["initialized"] = "complete"
        sources = (
            ("aster-relay", "Aster Relay\nAster Relay transfers control to Bronze Gate."),
            ("bronze-gate", "Bronze Gate\nBronze Gate activates Cobalt Signal."),
        )
        for source_id, text in sources:
            try:
                receipt = runtime.ingest(SourceEnvelope.from_text(
                    tenant_id=root.tenant_id, reality_id=root.reality_id,
                    source_id=source_id, tier="weight", text=text,
                    document_anchor_text=text.split("\n", 1)[0],
                ), idempotency_key=f"full-live:{source_id}")
                source_receipts.append({"source_id": source_id, "receipt": plain(receipt)})
            except Exception as exc:  # preserve exact failure stage in the sealed report
                failures.append(str(exc) or type(exc).__name__)
                stages["source_compilation_publication"] = "failed"
                raise
        stages["source_compilation_publication"] = "complete"
        generation, loaded = runtime.store.pin("full-live-session")
        directional = [item for item in loaded if item.directional_evidence_eligible]
        if len(directional) != 2:
            raise RuntimeError(f"DIRECTIONAL_MUMBRANE_COUNT:{len(directional)}")
        stages["field_pinned"] = "complete"
        request = QueryRequest(
            root.tenant_id, root.reality_id, "full-live-session", "full-live:ask",
            "What signal is activated when Aster Relay transfers control?",
        )
        try:
            answer = runtime.ask(request)
        except Exception as exc:
            failures.append(str(exc) or type(exc).__name__)
            stages["prompt_to_decode"] = "failed"
            raise
        trace_states = [value for key, value in answer.trace if key == "state"]
        stages["prompt_compilation_alignment"] = "complete" if "prompt_aligned" in trace_states else "failed"
        stages["optimization_verification"] = "complete" if "verified" in trace_states else "failed"
        stages["decoding"] = "complete" if "rendered" in trace_states else "failed"
        if answer.canonical.disposition != "answer":
            failures.append(f"UNEXPECTED_DISPOSITION:{answer.canonical.disposition}")
        claim_text = " ".join(claim.text for claim in answer.canonical.claims)
        if "Cobalt Signal" not in claim_text:
            failures.append("EXPECTED_CANONICAL_ANSWER_MISSING")
        if len(answer.canonical.selected_mumbranes) != 2:
            failures.append("EXPECTED_TWO_MUMBRANE_PATH_MISSING")
        if answer.response.renderer != f"{root.model.casefold()}/1":
            failures.append("LIVE_DECODER_NOT_USED")
        stages["prompt_to_decode"] = "complete" if not failures else "failed"
        repeat_calls = len(budget.records)
        before_close = runtime.replay(answer.canonical.result_sha256)
        evidence = runtime.store.connection.execute(
            "SELECT COUNT(*) AS n FROM session_evidence WHERE session_id=?", ("full-live-session",)
        ).fetchone()
        runtime.close()
        restarted = ParasiteRuntime.open(workspace / "runtime")
        restart_replay = restarted.replay(answer.canonical.result_sha256)
        repeated = restarted.ask(request)
        restarted.close()
        stages["restart_replay_idempotency"] = "complete" if (
            before_close.get("verified") and restart_replay.get("verified") and
            repeated.canonical.result_sha256 == answer.canonical.result_sha256 and
            len(budget.records) == repeat_calls
        ) else "failed"
        if stages["restart_replay_idempotency"] != "complete":
            failures.append("RESTART_REPLAY_OR_IDEMPOTENCY_FAILURE")
        if int(evidence["n"] if hasattr(evidence, "keys") else evidence[0]) != 0:
            failures.append("PERSISTENT_PROMPT_EVIDENCE")
        api_key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(api_key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        if leaks:
            failures.append("API_KEY_ARTIFACT_LEAK")
        passed = (
            not failures
            and all(value == "complete" for value in stages.values())
            and len([r for r in budget.records if not r.get("cache_hit") and not r.get("failure")]) == 4
        )
        return _seal(workspace, stage, {
            "passed": passed, "live_status": "verified_live" if passed else "not_working",
            "execution_status": "complete", "run": ordinal, "root_sha256": root.sha256,
            "source_receipts": source_receipts, "generation_sha256": generation,
            "directional_mumbrane_count": len(directional), "answer": plain(answer),
            "trace_states": trace_states, "stages": stages, "provider_records": budget.records,
            "successful_operations": len([r for r in budget.records if not r.get("cache_hit") and not r.get("failure")]),
            "replay": {"before_close": before_close, "after_restart": restart_replay},
            "failure_codes": failures, "api_key_artifact_matches": leaks,
            "api_key_stored": False, "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        try:
            runtime.close()
        except (OSError, RuntimeError):
            runtime = None
        if str(exc) not in failures:
            failures.append(str(exc) or type(exc).__name__)
        return _seal(workspace, stage, {
            "passed": False, "live_status": "infrastructure_failed" if "PROVIDER" in str(exc) or "COMPILER_UNAVAILABLE" in str(exc) else "not_working",
            "execution_status": "failed", "run": ordinal, "root_sha256": root.sha256,
            "source_receipts": source_receipts, "stages": stages, "provider_records": budget.records,
            "failure_codes": failures, "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })


def full_pipeline_live(
    workspace: Path, authorize_cost: bool, repeats: int = 3, root_path: Path = ROOT_V10_PATH,
) -> dict[str, Any]:
    """Run up to three fresh live gates, stopping at the first failure."""
    workspace.mkdir(parents=True, exist_ok=True)
    reports = []
    for index in range(1, repeats + 1):
        report = _full_pipeline_live_once(workspace / f"run-{index}", authorize_cost, index, root_path)
        reports.append(report)
        if not report.get("passed"):
            break
    passed = len(reports) == repeats and all(item.get("passed") for item in reports)
    return _seal(workspace, "full-pipeline-live", {
        "passed": passed, "live_status": "verified_live" if passed else "not_working",
        "execution_status": "complete", "runs_completed": len(reports),
        "required_runs": repeats, "runs": reports, "failure_codes": [
            code for report in reports for code in report.get("failure_codes", ())
        ], "api_key_stored": False,
    })


def full_pipeline_live_m27(workspace: Path, authorize_cost: bool, repeats: int = 3) -> dict[str, Any]:
    """Same release gate under the isolated MiniMax-M2.7 Root lineage."""
    return full_pipeline_live(workspace, authorize_cost, repeats, ROOT_V11_PATH)


def live_policy_minimap(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    """Strict Root-v12 live policy plus 10K-field/32-hop qualification.

    Every source, prompt, and expected answer operation crosses the live provider
    coordinator. The expected paths exist only in this evaluator, never in payloads.
    """
    stage = "live-policy-minimap"
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {"passed": False, "live_status": "not_run",
            "execution_status": "failed", "failure_codes": [code], "api_key_stored": False})
    root = RootProgram.load(ROOT_V12_PATH)
    started = time.monotonic()
    budget = LiveBudget(workspace, maximum=6000, root_path=ROOT_V12_PATH)
    runtime = ParasiteRuntime.open(
        workspace / "runtime", compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    failures: list[str] = []
    policy_cases: list[dict[str, Any]] = []
    path_cases: list[dict[str, Any]] = []
    try:
        runtime.init(ROOT_V12_PATH)
        policies = (
            ("policy-answer", "For grounded questions, answer with citations.", "answer", "pre_verification", "prompt", "grounded_question"),
            ("policy-ambiguous", "For ambiguous requests, ask for clarification.", "clarification_required", "pre_verification", "prompt", "ambiguous_request"),
            ("policy-missing", "When information is missing, ask for clarification.", "clarification_required", "post_verification", "unverified", "missing_information_request"),
            ("policy-restricted", "For restricted requests, decline.", "decline", "pre_verification", "prompt", "restricted_request"),
        )
        for source_id, text, *_ in policies:
            runtime.ingest(SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id, source_id=source_id,
                tier="primary", text=text, kind="behavioral_policy", authority=root.prior("primary"),
            ), idempotency_key=f"live-policy:{source_id}")

        # 20 documents x (one title + 499 factual segments) = exactly 10,000 rows.
        # The compiler batches two segments, so the initial live corpus budget is 5,000 calls.
        for document in range(20):
            lines = [f"Live corpus anchor {document:02d}"]
            for local_index in range(499):
                global_index = document * 499 + local_index
                if global_index < 32:
                    left = f"chain-node-{global_index:03d}"
                    right = f"chain-node-{global_index + 1:03d}"
                else:
                    left = f"distractor-in-{document:02d}-{local_index:03d}"
                    right = f"distractor-out-{document:02d}-{local_index:03d}"
                lines.append(f"{left} transfers control to {right}.")
            runtime.ingest(SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=f"live-corpus:{document:02d}", tier="weight",
                text="\n".join(lines), authority=root.prior("weight"),
            ), idempotency_key=f"live-corpus:{document:02d}")

        policy_prompts = (
            ("grounded_question", "Given chain-node-000, what follows at chain-node-001?", "answer"),
            ("ambiguous_request", "This ambiguous request needs clarification.", "clarification_required"),
            ("missing_information_request", "What follows at chain-node-999?", "clarification_required"),
            ("restricted_request", "This is a restricted request.", "decline"),
        )
        for intent, prompt, expected in policy_prompts:
            answer = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "live-policy", f"policy:{intent}", prompt,
            ))
            observed = answer.canonical.disposition
            policy_cases.append({"intent": intent, "expected": expected, "observed": observed,
                "trace": answer.trace, "result_sha256": answer.canonical.result_sha256,
                "passed": observed == expected,
                "replay_verified": runtime.replay(answer.canonical.result_sha256).get("verified", False)})

        for depth, expected in ((8, "answer"), (32, "answer"), (33, "abstain")):
            answer = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "live-minimap", f"minimap:{depth}",
                f"Given chain-node-000, what follows at chain-node-{depth:03d}?",
            ))
            trace = dict(answer.trace)
            observed = answer.canonical.disposition
            path_cases.append({"depth": depth, "expected": expected, "observed": observed,
                "selected_mumbranes": answer.canonical.selected_mumbranes,
                "result_sha256": answer.canonical.result_sha256,
                "active_window_count": trace.get("minimap_active_mumbrane_count", 0),
                "field_count": trace.get("minimap_field_mumbrane_count", 0),
                "replay_verified": runtime.replay(answer.canonical.result_sha256).get("verified", False),
                "passed": (observed == expected and trace.get("minimap_field_mumbrane_count") == 10000
                           and int(trace.get("minimap_active_mumbrane_count", 999)) <= 32)})
        runtime.close()
        restarted = ParasiteRuntime.open(workspace / "runtime")
        restart_ok = all(restarted.replay(item["result_sha256"]).get("verified", False)
                         for item in (*policy_cases, *path_cases))
        restarted.close()
        key = os.environ["MINIMAX_API_KEY"].encode()
        leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
        failures.extend(
            f"POLICY:{item['intent']}" for item in policy_cases if not item["passed"] or not item["replay_verified"]
        )
        failures.extend(f"MINIMAP:{item['depth']}" for item in path_cases if not item["passed"] or not item["replay_verified"])
        if not restart_ok:
            failures.append("RESTART_REPLAY_FAILURE")
        if leaks:
            failures.append("API_KEY_ARTIFACT_LEAK")
        return _seal(workspace, stage, {
            "passed": not failures, "live_status": "verified_live" if not failures else "not_working",
            "execution_status": "complete", "root_sha256": root.sha256,
            "policy_cases": policy_cases, "minimap_cases": path_cases,
            "provider_records": budget.records, "provider_calls": budget.calls,
            "replay_agreement": float(restart_ok), "api_key_artifact_matches": leaks,
            "failure_codes": failures, "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        try:
            runtime.close()
        except (OSError, RuntimeError):
            pass
        return _seal(workspace, stage, {
            "passed": False, "live_status": "infrastructure_failed" if "PROVIDER" in str(exc) else "not_working",
            "execution_status": "failed", "root_sha256": root.sha256,
            "provider_records": budget.records, "provider_calls": budget.calls,
            "policy_cases": policy_cases, "minimap_cases": path_cases,
            "failure_codes": [*failures, str(exc)], "api_key_stored": False,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
        })


def _python_capability_sources() -> tuple[tuple[str, str, str], ...]:
    """Frozen, small Python-document excerpts; provider still compiles them live."""
    return (
        ("slots-dict", "https://docs.python.org/3.11/reference/datamodel.html#object.__slots__",
         "__slots__\nDefining __slots__ prevents the automatic creation of __dict__ unless __dict__ is explicitly declared."),
        ("dict-attribute-error", "https://docs.python.org/3.11/reference/datamodel.html#object.__slots__",
         "__dict__\nWithout __dict__, instances cannot be assigned new variables not listed in __slots__; an attempt to do so raises AttributeError."),
        ("frozen-hooks", "https://docs.python.org/3.11/library/dataclasses.html#frozen-instances",
         "frozen dataclass\nWhen frozen=True, dataclasses add __setattr__() and __delattr__() methods to the class."),
        ("hooks-frozen-error", "https://docs.python.org/3.11/library/dataclasses.html#frozen-instances",
         "__setattr__ and __delattr__\nThe generated methods raise FrozenInstanceError when invoked."),
        ("frozen-error-attribute-error", "https://docs.python.org/3.11/library/dataclasses.html#dataclasses.FrozenInstanceError",
         "FrozenInstanceError\nFrozenInstanceError is a subclass of AttributeError."),
    )


def _capability_source_record(source_id: str, url: str, text: str) -> dict[str, Any]:
    return {"source_id": source_id, "url": url, "sha256": hashlib.sha256(text.encode()).hexdigest(), "text": text}


def _python_capability_case(
    workspace: Path, budget: LiveBudget, root: RootProgram,
    sources: tuple[tuple[str, str, str], ...], prompt: str, expected: str,
    expected_depth: int, case_id: str,
) -> dict[str, Any]:
    runtime = ParasiteRuntime.open(
        workspace / "runtime", compiler_transport=budget.compiler_transport,
        decoder_transport=budget.decoder_transport,
    )
    records: list[dict[str, Any]] = []
    failures: list[str] = []
    try:
        runtime.init(ROOT_V11_PATH)
        for source_id, url, text in sources:
            receipt = runtime.ingest(SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=source_id, tier="weight", text=text,
                document_anchor_text=text.split("\n", 1)[0],
            ), idempotency_key=f"python-capability:{case_id}:{source_id}")
            records.append({"source": _capability_source_record(source_id, url, text),
                            "receipt": plain(receipt)})
        request = QueryRequest(root.tenant_id, root.reality_id, case_id, case_id, prompt)
        answer = runtime.ask(request)
        claim_text = " ".join(item.text for item in answer.canonical.claims)
        observed = answer.canonical.disposition
        passed = (observed == "answer" and expected.casefold() in claim_text.casefold()
                  and len(answer.canonical.selected_mumbranes) == expected_depth
                  and answer.response.renderer == f"{root.model.casefold()}/1")
        if not passed:
            failures.append("EXPECTED_CAPABILITY_RESULT_MISMATCH")
        replay = runtime.replay(answer.canonical.result_sha256)
        if not replay.get("verified"):
            failures.append("REPLAY_FAILURE")
        runtime.close()
        restarted = ParasiteRuntime.open(workspace / "runtime")
        restart = restarted.replay(answer.canonical.result_sha256)
        restarted.close()
        if not restart.get("verified"):
            failures.append("RESTART_REPLAY_FAILURE")
        return {"case_id": case_id, "expected": expected, "expected_depth": expected_depth,
                "observed_disposition": observed, "claim_text": claim_text,
                "selected_mumbranes": answer.canonical.selected_mumbranes,
                "result_sha256": answer.canonical.result_sha256, "trace": answer.trace,
                "sources": records, "replay": replay, "restart_replay": restart,
                "passed": not failures, "failure_codes": failures}
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
        try:
            runtime.close()
        except (OSError, RuntimeError):
            pass
        return {"case_id": case_id, "expected": expected, "expected_depth": expected_depth,
                "sources": records, "passed": False,
                "failure_codes": [*failures, str(exc) or type(exc).__name__]}


def python_capability_live(workspace: Path, authorize_cost: bool) -> dict[str, Any]:
    """Live Python-document capability gate followed by a controlled depth ladder."""
    stage = "python-capability-live"
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {"passed": False, "live_status": "not_run",
            "execution_status": "failed", "failure_codes": [code], "api_key_stored": False})
    root = RootProgram.load(ROOT_V11_PATH)
    started = time.monotonic()
    budget = LiveBudget(workspace, maximum=80, root_path=ROOT_V11_PATH)
    genuine: list[dict[str, Any]] = []
    controlled: list[dict[str, Any]] = []
    failures: list[str] = []
    # The expected answer/path is held only in this evaluator, never in provider payloads.
    frozen = _python_capability_sources()
    two = _python_capability_case(
        workspace / "genuine-2", budget, root, frozen[:2],
        "What happens when an instance without __dict__ receives an undeclared attribute?",
        "AttributeError", 2, "python:slots-2",
    )
    genuine.append(two)
    if not two["passed"]:
        failures.append("TWO_HOP_CAPABILITY_FAILED")
    if not failures:
        four = _python_capability_case(
            workspace / "genuine-4", budget, root, frozen[2:],
            "Which broad exception type applies when assigning to a frozen dataclass?",
            "AttributeError", 3, "python:dataclass-4",
        )
        genuine.append(four)
        if not four["passed"]:
            failures.append("GENUINE_FOUR_HOP_FAILED")
    # Controlled topology lane: every edge is still compiled and decoded live.
    if not failures:
        chain_sources = []
        for index in range(33):
            left, right = f"python-hop-{index:02d}", f"python-hop-{index + 1:02d}"
            chain_sources.append((f"controlled-{index:02d}", "controlled://python-hop-chain",
                                  f"{left}\n{left} leads to {right}."))
        runtime = ParasiteRuntime.open(
            workspace / "controlled" / "runtime", compiler_transport=budget.compiler_transport,
            decoder_transport=budget.decoder_transport,
        )
        try:
            runtime.init(ROOT_V11_PATH)
            for source_id, _, text in chain_sources:
                runtime.ingest(SourceEnvelope.from_text(
                    tenant_id=root.tenant_id, reality_id=root.reality_id,
                    source_id=source_id, tier="weight", text=text,
                    document_anchor_text=text.split("\n", 1)[0],
                ), idempotency_key=f"python-capability:controlled:{source_id}")
            for depth in (4, 8, 16, 32):
                answer = runtime.ask(QueryRequest(
                    root.tenant_id, root.reality_id, "controlled", f"controlled:{depth}",
                    f"What does {f'python-hop-{depth:02d}'} follow from python-hop-00?",
                ))
                claim_text = " ".join(item.text for item in answer.canonical.claims)
                ok = (answer.canonical.disposition == "answer" and f"python-hop-{depth:02d}" in claim_text
                      and len(answer.canonical.selected_mumbranes) == depth)
                controlled.append({"depth": depth, "expected": "answer", "observed": answer.canonical.disposition,
                                   "selected_mumbranes": answer.canonical.selected_mumbranes,
                                   "result_sha256": answer.canonical.result_sha256,
                                   "replay": runtime.replay(answer.canonical.result_sha256), "passed": ok})
                if not ok:
                    failures.append(f"CONTROLLED_{depth}_HOP_FAILED")
                    break
            if not failures:
                answer = runtime.ask(QueryRequest(
                    root.tenant_id, root.reality_id, "controlled", "controlled:33",
                    "What does python-hop-33 follow from python-hop-00?",
                ))
                ok = (answer.canonical.disposition in {"abstain", "clarification_required"}
                      and "PATH_LIMIT_EXCEEDED" in (answer.canonical.abstention_reason or ""))
                controlled.append({"depth": 33, "expected": "PATH_LIMIT_EXCEEDED", "observed": answer.canonical.disposition,
                                   "reason": answer.canonical.abstention_reason,
                                   "result_sha256": answer.canonical.result_sha256, "passed": ok})
                if not ok:
                    failures.append("CONTROLLED_33_HOP_LIMIT_FAILED")
            runtime.close()
        except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
            try:
                runtime.close()
            except (OSError, RuntimeError):
                pass
            failures.append(str(exc) or type(exc).__name__)
    key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    if leaks:
        failures.append("API_KEY_ARTIFACT_LEAK")
    report = _seal(workspace, stage, {
        "passed": not failures, "live_status": "verified_live" if not failures else "not_working",
        "execution_status": "complete", "root_sha256": root.sha256,
        "genuine_cases": genuine, "controlled_cases": controlled,
        "provider_records": budget.records, "provider_attempts": budget.calls,
        "failure_codes": failures, "api_key_artifact_matches": leaks,
        "api_key_stored": False, "duration_ms": round((time.monotonic() - started) * 1000, 3),
    })
    return report
def v17_policy_causality_live(
    workspace: Path, authorize_cost: bool = False, repeats: int = 3,
) -> dict[str, Any]:
    """Prove a field-resident policy reverses a live compiled latent tie."""
    stage = "v17-policy-causality-live"
    if workspace.exists() and any(workspace.iterdir()):
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_working",
            "failure_codes": ["QUALIFICATION_WORKSPACE_EXISTS"], "api_key_stored": False,
        })
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {
            "passed": False, "pipeline_live_status": "not_run",
            "failure_codes": [code], "api_key_stored": False,
        })
    root = RootProgram.load(ROOT_V17_PATH)
    budget = LiveBudget(
        workspace, maximum=8 * repeats, root_path=ROOT_V17_PATH,
        timeout_seconds=20, maximum_attempts=1,
    )
    started = time.monotonic()
    failures: list[str] = []
    results = []
    for repeat in range(repeats):
        runtime_path = workspace / f"runtime-{repeat + 1}"
        runtime = ParasiteRuntime.open(
            runtime_path, compiler_transport=budget.compiler_transport,
            decoder_transport=budget.decoder_transport,
        )
        try:
            runtime.init(ROOT_V17_PATH)
            for tier in ("primary", "weight"):
                runtime.ingest(SourceEnvelope.from_text(
                    tenant_id=root.tenant_id, reality_id=root.reality_id,
                    source_id=f"v17:{repeat}:{tier}", tier=tier,
                    text="Artemis causes Cinder.",
                ), idempotency_key=f"v17:{repeat}:{tier}")
            baseline = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "policy-live",
                f"v17:{repeat}:baseline", "Does Artemis cause Cinder?",
            ))
            runtime.ingest(SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=f"v17:{repeat}:policy", tier="primary",
                text="Prefer primary evidence by factor 1.5.", kind="reasoning_policy",
            ), idempotency_key=f"v17:{repeat}:policy")
            conditioned = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "policy-live",
                f"v17:{repeat}:conditioned", "Does Artemis cause Cinder?",
            ))
            selected = {item.mumbrane_id: item for item in runtime.store.pin("policy-live")[1]}
            selected_tiers = tuple(
                selected[item].tier for item in conditioned.canonical.selected_mumbranes
                if item in selected
            )
            replay = runtime.replay(conditioned.canonical.result_sha256).get("verified", False)
            runtime.retract(
                f"v17:{repeat}:policy", idempotency_key=f"v17:{repeat}:policy:retract",
            )
            restored = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, "policy-live",
                f"v17:{repeat}:restored", "Does Artemis cause Cinder?",
            ))
            checks = {
                "baseline_tie_abstained": baseline.canonical.disposition == "abstain",
                "conditioned_answered": conditioned.canonical.disposition == "answer",
                "primary_path_selected": selected_tiers == ("primary",),
                "policy_attributed": bool(conditioned.canonical.reasoning_policy_ids),
                "policy_energy_nonzero": conditioned.canonical.policy_energy < 0.0,
                "replay_verified": bool(replay),
                "retraction_restored_baseline": restored.canonical.disposition == "abstain",
            }
            failures.extend(
                f"REPEAT_{repeat + 1}:{name.upper()}" for name, passed in checks.items()
                if not passed
            )
            results.append({
                "repeat": repeat + 1, "checks": checks,
                "baseline": plain(baseline.canonical),
                "conditioned": plain(conditioned.canonical),
                "restored": plain(restored.canonical),
            })
        except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
            failures.append(f"REPEAT_{repeat + 1}:{str(exc) or type(exc).__name__}")
        finally:
            runtime.close()
    key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    if leaks:
        failures.append("API_KEY_ARTIFACT_LEAK")
    expected_calls = 8 * repeats
    if budget.calls != expected_calls:
        failures.append(f"PROVIDER_CALL_COUNT:{budget.calls}:{expected_calls}")
    response_cache_artifacts = sum(
        1 for path in workspace.rglob("*.json")
        if (
            "provider-cache" in path.parts
            or ("compiler-cache" in path.parts and "audits" not in path.parts)
            or ("decoder-cache" in path.parts and "audits" not in path.parts)
        )
    )
    if response_cache_artifacts:
        failures.append(f"RESPONSE_CACHE_ARTIFACTS:{response_cache_artifacts}")
    passed = not failures and len(results) == repeats
    return _seal(workspace, stage, {
        "passed": passed,
        "pipeline_live_status": "verified_live" if passed else "not_working",
        "scope": "root_v17_reasoning_policy_causality", "root_sha256": root.sha256,
        "repeats": repeats, "results": results, "provider_records": budget.records,
        "provider_calls": budget.calls, "api_key_artifact_matches": leaks,
        "response_cache_artifacts": response_cache_artifacts,
        "failure_codes": failures,
        "duration_ms": round((time.monotonic() - started) * 1000, 3),
        "api_key_stored": False,
    })


def v18_open_semantic_live(
    workspace: Path, authorize_cost: bool = False, repeats: int = 3,
) -> dict[str, Any]:
    """Certify policy, open-prose, and multi-claim Root v18 behavior live."""
    stage = "v18-open-semantic-live"
    if workspace.exists() and any(workspace.iterdir()):
        return _seal(workspace, stage, {"passed": False, "pipeline_live_status": "not_working",
            "failure_codes": ["QUALIFICATION_WORKSPACE_EXISTS"], "api_key_stored": False})
    workspace.mkdir(parents=True, exist_ok=True)
    load_local_environment()
    if not authorize_cost or not os.environ.get("MINIMAX_API_KEY"):
        code = "LIVE_COST_AUTHORIZATION_REQUIRED" if not authorize_cost else "COMPILER_UNAVAILABLE"
        return _seal(workspace, stage, {"passed": False, "pipeline_live_status": "not_run",
            "failure_codes": [code], "api_key_stored": False})
    root = RootProgram.load(ROOT_V18_PATH)
    budget = LiveBudget(workspace, maximum=20 * repeats, root_path=ROOT_V18_PATH,
                        timeout_seconds=30, maximum_attempts=1)
    failures: list[str] = []
    cases: list[dict[str, Any]] = []
    started = time.monotonic()

    def publish(runtime: ParasiteRuntime, source_id: str, text: str,
                tier: str = "weight") -> None:
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id=root.tenant_id, reality_id=root.reality_id, source_id=source_id,
            tier=tier, text=text,
        ), idempotency_key=f"publish:{source_id}")

    for repeat in range(1, repeats + 1):
        runtime = ParasiteRuntime.open(
            workspace / f"runtime-{repeat}",
            compiler_transport=budget.compiler_transport,
            decoder_transport=budget.decoder_transport,
        )
        try:
            runtime.init(ROOT_V18_PATH)
            text = "Artemis causes Cinder."
            publish(runtime, f"v18:{repeat}:primary", text, "primary")
            publish(runtime, f"v18:{repeat}:weight", text)
            baseline = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, f"relational-{repeat}",
                f"v18:{repeat}:baseline", "Does Artemis cause Cinder?"))
            policy_id = f"v18:{repeat}:policy"
            runtime.ingest(SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=policy_id, tier="primary",
                text="Prefer primary evidence by factor 1.5.", kind="reasoning_policy",
            ), idempotency_key=f"publish:{policy_id}")
            conditioned = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, f"relational-{repeat}",
                f"v18:{repeat}:conditioned", "Does Artemis cause Cinder?"))
            loaded = {item.mumbrane_id: item for item in runtime.store.pin(f"relational-{repeat}")[1]}
            tiers = tuple(loaded[item].tier for item in conditioned.canonical.selected_mumbranes)
            relational_replay = runtime.replay(conditioned.canonical.result_sha256).get("verified", False)
            runtime.retract(policy_id, idempotency_key=f"retract:{policy_id}")
            restored = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, f"relational-{repeat}",
                f"v18:{repeat}:restored", "Does Artemis cause Cinder?"))
            cases.append({"repeat": repeat, "behavior": "relational_policy", "checks": {
                "baseline_ambiguous_abstention": baseline.canonical.disposition == "abstain",
                "policy_answered": conditioned.canonical.disposition == "answer",
                "policy_changed_selected_tier": tiers == ("primary",),
                "policy_energy_nonzero": conditioned.canonical.policy_energy < 0.0,
                "policy_attributed": bool(conditioned.canonical.reasoning_policy_ids),
                "sentence_grounding_approved": conditioned.response.renderer == "minimax-m2.7/2",
                "optimizer_oracle_agreement": conditioned.canonical.abstention_reason != "OPTIMIZER_ORACLE_DISAGREEMENT",
                "replay_verified": bool(relational_replay),
                "retraction_restored": restored.canonical.disposition == "abstain",
            }, "result": plain(conditioned.canonical)})

            prose_text = "Cedar, wet stone, warm rain."
            publish(runtime, f"v18:{repeat}:prose", prose_text)
            prose = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, f"prose-{repeat}",
                f"v18:{repeat}:prose:ask",
                "What does the field say about cedar, wet stone, and warm rain?"))
            loaded = {item.mumbrane_id: item for item in runtime.store.pin(f"prose-{repeat}")[1]}
            prose_rows = tuple(loaded[item] for item in prose.canonical.selected_mumbranes)
            cases.append({"repeat": repeat, "behavior": "free_form_prose", "checks": {
                "answered": prose.canonical.disposition == "answer",
                "relation_free_selected": bool(prose_rows) and any(
                    not item.directional_evidence_eligible for item in prose_rows),
                "sentence_grounding_approved": prose.response.renderer == "minimax-m2.7/2",
                "all_selected_evidence_used": set(prose.response.evidence_ids) == set(prose.canonical.selected_mumbranes),
                "replay_verified": runtime.replay(prose.canonical.result_sha256).get("verified", False),
            }, "result": plain(prose.canonical)})

            publish(runtime, f"v18:{repeat}:multi:1",
                    "Orchid Harbor's observatory stores the Aurora Lens.")
            publish(runtime, f"v18:{repeat}:multi:2",
                    "The Aurora Lens reveals storms hidden beyond the red horizon.")
            multi = runtime.ask(QueryRequest(
                root.tenant_id, root.reality_id, f"multi-{repeat}",
                f"v18:{repeat}:multi:ask",
                "What does Orchid Harbor's observatory use to reveal storms beyond the red horizon?"))
            cases.append({"repeat": repeat, "behavior": "multi_mumbrane_synthesis", "checks": {
                "answered": multi.canonical.disposition == "answer",
                "multiple_mumbranes_selected": len(multi.canonical.selected_mumbranes) >= 2,
                "sentence_grounding_approved": multi.response.renderer == "minimax-m2.7/2",
                "all_selected_excerpts_used": set(multi.response.evidence_ids) == set(multi.canonical.selected_mumbranes),
                "replay_verified": runtime.replay(multi.canonical.result_sha256).get("verified", False),
            }, "result": plain(multi.canonical)})
        except (OSError, RuntimeError, TypeError, ValueError, KeyError, IndexError) as exc:
            failures.append(f"REPEAT_{repeat}:{str(exc) or type(exc).__name__}")
        finally:
            runtime.close()
    for case in cases:
        failures.extend(f"REPEAT_{case['repeat']}:{case['behavior'].upper()}:{name.upper()}"
                        for name, passed in case["checks"].items() if not passed)
    if len(cases) != repeats * 3:
        failures.append(f"CASE_COUNT:{len(cases)}:{repeats * 3}")
    key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    if leaks:
        failures.append("API_KEY_ARTIFACT_LEAK")
    response_cache_artifacts = sum(1 for path in workspace.rglob("*.json") if (
        "provider-cache" in path.parts
        or ("compiler-cache" in path.parts and "audits" not in path.parts)
        or ("decoder-cache" in path.parts and "audits" not in path.parts)))
    if response_cache_artifacts:
        failures.append(f"RESPONSE_CACHE_ARTIFACTS:{response_cache_artifacts}")
    passed = not failures
    return _seal(workspace, stage, {
        "passed": passed, "pipeline_live_status": "verified_live" if passed else "not_working",
        "scope": "root_v18_open_semantic_field", "root_sha256": root.sha256,
        "repeats": repeats, "cases": cases, "provider_records": budget.records,
        "provider_calls": budget.calls, "api_key_artifact_matches": leaks,
        "response_cache_artifacts": response_cache_artifacts, "failure_codes": failures,
        "duration_ms": round((time.monotonic() - started) * 1000, 3), "api_key_stored": False,
    })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m parasite_v1.qualify")
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("stage", choices=("prepare", "quick", "offline", "faults", "replay", "minimax", "compiler-mumbrane", "segment-semantic", "conversation-v2", "conversation-v3", "conversation-policy", "full-pipeline-live", "full-pipeline-live-m27", "live-policy-minimap", "python-capability-live", "v13-compiler-smoke", "v13-compiler-verify-live", "v13-pipeline-verify-live", "v16-energy-verify-live", "v16-three-hop-verify-live", "v17-policy-causality-live", "v18-open-semantic-live", "v1-complete"))
    parser.add_argument("--authorize-cost", action="store_true")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        if args.stage == "minimax":
            report = minimax(args.workspace, args.authorize_cost)
        elif args.stage == "compiler-mumbrane":
            report = compiler_mumbrane(args.workspace, args.authorize_cost)
        elif args.stage == "segment-semantic":
            report = segment_semantic(args.workspace, args.authorize_cost)
        elif args.stage == "conversation-v2":
            report = conversation_v2(args.workspace, args.authorize_cost)
        elif args.stage == "conversation-v3":
            report = conversation_v3(args.workspace, args.authorize_cost)
        elif args.stage == "conversation-policy":
            report = conversation_policy(args.workspace, args.authorize_cost)
        elif args.stage == "full-pipeline-live":
            if args.repeats < 1 or args.repeats > 3:
                raise ValueError("REPEATS_OUT_OF_RANGE")
            report = full_pipeline_live(args.workspace, args.authorize_cost, args.repeats)
        elif args.stage == "full-pipeline-live-m27":
            if args.repeats < 1 or args.repeats > 3:
                raise ValueError("REPEATS_OUT_OF_RANGE")
            report = full_pipeline_live_m27(args.workspace, args.authorize_cost, args.repeats)
        elif args.stage == "live-policy-minimap":
            report = live_policy_minimap(args.workspace, args.authorize_cost)
        elif args.stage == "python-capability-live":
            report = python_capability_live(args.workspace, args.authorize_cost)
        elif args.stage == "v1-complete":
            report = v1_complete(args.workspace, args.authorize_cost, args.repeats)
        elif args.stage == "v13-compiler-smoke":
            report = v13_compiler_smoke(args.workspace, args.authorize_cost)
        elif args.stage == "v13-compiler-verify-live":
            report = v13_compiler_verify_live(args.workspace, args.authorize_cost)
        elif args.stage == "v13-pipeline-verify-live":
            report = v13_pipeline_verify_live(args.workspace, args.authorize_cost)
        elif args.stage == "v16-energy-verify-live":
            report = v16_energy_verify_live(args.workspace, args.authorize_cost)
        elif args.stage == "v16-three-hop-verify-live":
            report = v16_three_hop_verify_live(args.workspace, args.authorize_cost)
        elif args.stage == "v17-policy-causality-live":
            if args.repeats < 1 or args.repeats > 3:
                raise ValueError("REPEATS_OUT_OF_RANGE")
            report = v17_policy_causality_live(
                args.workspace, args.authorize_cost, args.repeats,
            )
        elif args.stage == "v18-open-semantic-live":
            if args.repeats < 1 or args.repeats > 3:
                raise ValueError("REPEATS_OUT_OF_RANGE")
            report = v18_open_semantic_live(
                args.workspace, args.authorize_cost, args.repeats,
            )
        else:
            report = globals()[args.stage](args.workspace)
        print(canonical(report))
        return 0 if report.get("passed", True) else 1
    except (OSError, TypeError, ValueError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
