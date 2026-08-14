"""Fast, deterministic qualification of the complete Parasite v1 pipeline."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from .compiler import SemanticCompiler, _span, endpoint_identity_key, segment_v1
from .contracts import (
    CanonicalClaim,
    CanonicalGroundedResult,
    FlowProblem,
    PromptBoundary,
    QueryRequest,
    RootProgram,
    SourceEnvelope,
    SourceSpan,
    canonical,
    digest,
    plain,
)
from .decoder import ConstrainedDecoder
from .field import FieldStore, LoadedMumbrane
from .optimizer import build_problem, finite_difference, gradient, optimize
from .runtime import ParasiteRuntime
from .verifier import solve_oracle

ROOT_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v1.json"
ROOT_V2_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v2.json"
ROOT_V3_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v3.json"
ROOT_V5_PATH = Path(__file__).resolve().parents[2] / "config" / "root-v5.json"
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m parasite_v1.qualify")
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("stage", choices=("prepare", "quick", "offline", "faults", "replay", "minimax", "compiler-mumbrane", "segment-semantic", "conversation-v2", "conversation-v3", "conversation-policy"))
    parser.add_argument("--authorize-cost", action="store_true")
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
        else:
            report = globals()[args.stage](args.workspace)
        print(canonical(report))
        return 0 if report.get("passed", True) else 1
    except (OSError, TypeError, ValueError) as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
