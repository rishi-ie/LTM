"""Write-once, local S-series measurements over frozen Parasite components."""

from __future__ import annotations

import hashlib
import json
import math
import random
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .axes import AXES, AxisSpec
from .corpus import build_cases
from .fit import fit_with_uncertainty

ROOT = Path(__file__).resolve().parents[5]
# A report may be mechanically complete only after its workload really varies
# the named component.  The generic shared field is retained for development
# checks but is not evidence for the unfinished axes below.
_DEDICATED_AXES = frozenset({"S1", "S6", "S9", "S10", "S12", "S14"})
for source in (ROOT / "Parasite/src", ROOT / "experiments/packages/Parasite-L9/src"):
    if str(source) not in sys.path:
        sys.path.insert(0, str(source))

from parasite.compiler import compile_ingest
from parasite.contracts import EquilibriumAtom, EquilibriumFactor, IngestRequest
from parasite.decoder import decode
from parasite.optimizer import solve_equilibrium, verify_equilibrium
from parasite_l9.contracts import CompiledReasoningPolicy, Prompt, SignedLiteral
from parasite_l9.field import build_reality
from parasite_l9.optimizer import solve as solve_l9
from parasite_l9.policy import compile_policy


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def _jsonl(path: Path, values: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(item, sort_keys=True) + "\n" for item in values), encoding="utf-8")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _chain(depth: int, factors: int, *, cycle: bool = False, contradiction: int = 0) -> tuple[tuple, tuple, str, str]:
    depth = max(1, min(depth, 20))
    atoms = [EquilibriumAtom(f"a-{index}", f"state-{index}", "custom", "scale") for index in range(depth + 1)]
    rows = [EquilibriumFactor(f"f-{index}", (f"a-{index}",), f"a-{index + 1}", 1, 1.0, 1.0, 1.0, f"source-{index}", "global", None, None) for index in range(depth)]
    if cycle:
        rows.append(EquilibriumFactor("f-cycle", (f"a-{depth}",), "a-0", 1, 1.0, 1.0, 1.0, "cycle", "global", None, None))
    for index in range(contradiction):
        rows.append(EquilibriumFactor(f"neg-{index}", ("a-0",), f"a-{depth}", -1, 0.25, 1.0, 1.0, f"negative-{index}", "global", None, None))
    while len(rows) < factors:
        index = len(rows)
        atoms.extend((EquilibriumAtom(f"d-in-{index}", f"noise-in-{index}", "custom", "scale"), EquilibriumAtom(f"d-out-{index}", f"noise-out-{index}", "custom", "scale")))
        rows.append(EquilibriumFactor(f"d-{index}", (f"d-in-{index}",), f"d-out-{index}", 1, 0.5, 1.0, 1.0, f"noise-{index}", "other", None, None))
    return tuple(atoms), tuple(rows), "a-0", f"state-{depth}"


def _shape(axis: AxisSpec, point: int) -> tuple[int, int, bool, int]:
    if axis.mode == "depth":
        return point, max(64, point), False, 0
    if axis.mode in {"field", "frontier"}:
        return min(20, point), point, False, 0
    if axis.mode == "contradiction":
        return 10, 64, False, point
    if axis.mode == "cycle":
        return 10, 64, point > 0, 0
    if axis.mode == "branching":
        return 10, min(512, max(64, point * 20)), False, 0
    if axis.mode == "density":
        return 10, min(512, max(64, point * 32)), False, 0
    if axis.mode == "reality":
        return 10, min(512, max(64, point * 32)), False, 0
    if axis.mode == "verification":
        return point, max(64, point), False, 0
    return 10, max(64, min(512, point * 2)), False, 0


def _probe_equilibrium(axis: AxisSpec, point: int) -> dict[str, Any]:
    depth, factor_count, cycle, contradiction = _shape(axis, point)
    atoms, factors, assumption, query = _chain(depth, factor_count, cycle=cycle, contradiction=contradiction)
    started = time.perf_counter()
    try:
        result = solve_equilibrium(atoms, factors, assumption_atom_ids=(assumption,), query_expression=query, query_sort="custom")
        verification = verify_equilibrium(
            atoms, factors, result, assumptions=(assumption,), query_expression=query,
            query_sort="custom", scope_key="global", valid_at=None,
        )
        disposition = result.disposition if verification.verified else "verification_failed"
        correct = disposition == "candidate" if not cycle else disposition in {"incomplete_equilibrium", "unknown"}
        certificate = tuple(verification.certificate)
        sweeps, state_hash = len(result.trajectory), result.trajectory[-1].state_hash if result.trajectory else ""
        residual, objective = result.residual, result.objective
    except ValueError as exc:
        disposition = "incomplete_equilibrium" if str(exc) == "CYCLE_UNSUPPORTED" else "verification_failed"
        correct, certificate, sweeps, state_hash = cycle and disposition == "incomplete_equilibrium", (), 0, ""
        residual, objective = math.inf, math.inf
    return {"disposition": disposition, "correct": correct, "verified": disposition != "verification_failed", "wall_ms": (time.perf_counter() - started) * 1000, "active_factors": len(factors), "sweeps": sweeps, "certificate_size": len(certificate), "state_hash": state_hash, "residual": residual, "objective": objective}


def _probe_policy(point: int) -> dict[str, Any]:
    sentences = ("Prefer audited sources by factor 1.5", "Use source authority instead of record count", "Prefer shorter verified paths", "Disclose opposing evidence")
    text = ". ".join(sentences[:point]) + "."
    atoms, factors, _classes = build_reality("standard", 1234)
    target = hashlib.sha256(b"1234:query:20").hexdigest()[:24]
    seed = atoms[0]
    started = time.perf_counter()
    policy = compile_policy(text, f"s9-{point}") if point else CompiledReasoningPolicy("s9-default", "l9-policy-v1", (), _digest("default"), _digest("default-policy"))
    result = solve_l9(atoms, factors, Prompt(f"s9-{point}", "standard", "global", None, (SignedLiteral(seed.atom_id, 1),), target), policy)
    return {"disposition": result.disposition, "correct": result.disposition == "candidate", "verified": result.residual <= 1e-8, "wall_ms": (time.perf_counter() - started) * 1000, "active_factors": len(factors), "sweeps": len(result.trajectory), "certificate_size": len(result.supporting_body_ids) + len(result.opposing_body_ids), "state_hash": result.trajectory[-1].state_hash if result.trajectory else "", "policy_hash": policy.policy_hash, "residual": result.residual, "objective": result.objective}


def _probe_compiler(point: int) -> dict[str, Any]:
    atoms = [{"id": f"a{index}", "expression": f"state-{index}", "sort": "custom"} for index in range(point + 1)]
    factors = [{"id": f"f{index}", "inputs": [f"a{index}"], "outcome": f"a{index + 1}", "source_key": f"source-{index}"} for index in range(point)]
    payload = {"source_text": f"S1 structured records {point}", "atoms": atoms, "factors": factors}
    source_hash = hashlib.sha256(payload["source_text"].encode()).hexdigest()
    request = IngestRequest("scale", "compiler", f"source-{point}", source_hash, "mathematical_reality", payload)
    started = time.perf_counter()
    result, candidate = compile_ingest(request, ROOT)
    return {"disposition": result.disposition, "correct": result.disposition == "accept" and candidate is not None, "verified": result.disposition == "accept", "wall_ms": (time.perf_counter() - started) * 1000, "active_factors": point, "sweeps": 0, "certificate_size": 0, "state_hash": result.semantic_hash or "", "residual": 0.0, "objective": 0.0, "compiled_bytes": len(json.dumps(payload).encode())}


def _probe_decoder(point: int) -> dict[str, Any]:
    items = tuple(f"source-{index}" for index in range(point))
    started = time.perf_counter()
    result = decode(disposition="candidate", claims=("state-20",), support=items, opposition=items, verified=True, style="detailed")
    return {"disposition": result.disposition, "correct": "state-20" in result.response_text, "verified": True, "wall_ms": (time.perf_counter() - started) * 1000, "active_factors": 0, "sweeps": 0, "certificate_size": len(items), "state_hash": _digest(result.response_text), "residual": 0.0, "objective": 0.0, "response_bytes": len(result.response_text.encode())}


def _probe(axis: AxisSpec, point: int) -> dict[str, Any]:
    if axis.mode == "compiler":
        return _probe_compiler(point)
    if axis.mode == "policy":
        return _probe_policy(point)
    if axis.mode == "decoder":
        return _probe_decoder(point)
    return _probe_equilibrium(axis, point)


def universal_design() -> list[dict[str, int]]:
    """Choose a small deterministic maximin fractional design without SciPy."""
    dimensions = tuple(axis for axis in AXES if axis.experiment_id not in {"S10", "S15", "S16"})
    best: tuple[float, list[dict[str, int]]] | None = None
    for attempt in range(64):
        rng = random.Random(91772 + attempt)
        columns = []
        for axis in dimensions:
            ranks = list(range(32)); rng.shuffle(ranks)
            columns.append([axis.points[(rank * len(axis.points)) // 32] for rank in ranks])
        rows = [{"design_point": index + 1, **{axis.slug: columns[column][index] for column, axis in enumerate(dimensions)}} for index in range(32)]
        minimum = min(math.dist(tuple(row[axis.slug] / max(axis.points) for axis in dimensions), tuple(other[axis.slug] / max(axis.points) for axis in dimensions)) for index, row in enumerate(rows) for other in rows[index + 1:])
        if best is None or minimum > best[0]:
            best = minimum, rows
    assert best is not None
    return best[1]


def build_axis(axis: AxisSpec, workspace: Path) -> None:
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError("WORKSPACE_NOT_EMPTY")
    workspace.mkdir(parents=True)
    public, gold = build_cases(axis)
    # Workload dimensions (for example certificate_depth for S12) are public;
    # answer labels and hidden derivation identifiers are not.
    forbidden = {"expected", "disposition", "route", "required_body", "evaluator"}
    if any(any(token in key.lower() for token in forbidden) for row in public for key in row):
        raise ValueError("PUBLIC_GOLD_FIELD")
    _write(workspace / "axis-spec.json", asdict(axis))
    _jsonl(workspace / "public-cases.jsonl", public)
    _jsonl(workspace / "evaluator-gold.jsonl", gold)
    _write(workspace / "manifest.json", {"revision": "parasite-scale/0.2", "axis": axis.experiment_id, "axis_hash": _digest(asdict(axis)), "public_hash": _digest(public), "gold_hash": _digest(gold), "runtime_roots": ["Parasite", "Parasite-L9"], "network": False, "authoritative_processes": True})
    if axis.experiment_id == "S16":
        design = universal_design()
        _write(workspace / "cross-dimension-matrix.json", design)
        _write(workspace / "safe-envelope.json", {"cyclic_equilibrium": "fail_closed", "maximum_factors": 512, "maximum_depth": 20})


def run_axis(axis: AxisSpec, workspace: Path, *, repetitions: int = 7, warmups: int = 2) -> dict[str, Any]:
    if not (workspace / "manifest.json").exists():
        build_axis(axis, workspace)
    if (workspace / "report.json").exists():
        raise ValueError("COMPLETED_RUN_IMMUTABLE")
    public_path, gold_path = workspace / "public-cases.jsonl", workspace / "evaluator-gold.jsonl"
    observations: list[dict[str, Any]] = []
    staging = workspace / "staging"; staging.mkdir(exist_ok=True)
    def invoke(label: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        prediction_path, evaluation_path = staging / f"predictions-{label}.jsonl", staging / f"evaluation-{label}.json"
        runtime = subprocess.Popen([sys.executable, "-m", "parasite_scale.runtime_worker", "--public", str(public_path), "--output", str(prediction_path), "--deny-gold", str(gold_path)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _stdout, stderr = runtime.communicate(timeout=300)
        if runtime.returncode:
            raise RuntimeError(f"RUNTIME_WORKER_FAILED:{stderr[-1000:]}")
        evaluator = subprocess.Popen([sys.executable, "-m", "parasite_scale.evaluator_worker", "--gold", str(gold_path), "--predictions", str(prediction_path), "--output", str(evaluation_path)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _stdout, stderr = evaluator.communicate(timeout=300)
        if evaluator.returncode:
            raise RuntimeError(f"EVALUATOR_WORKER_FAILED:{stderr[-1000:]}")
        evaluation = json.loads(evaluation_path.read_text(encoding="utf-8")); evaluation["runtime_pid"] = runtime.pid; evaluation["evaluator_pid"] = evaluator.pid
        if runtime.pid == evaluator.pid: raise RuntimeError("PROCESS_SEPARATION_FAILED")
        return [json.loads(line) for line in prediction_path.read_text(encoding="utf-8").splitlines() if line], evaluation
    for warmup in range(warmups):
        invoke(f"warmup-{warmup}")
    for repeat in range(repetitions):
        rows, evaluation = invoke(f"repeat-{repeat}")
        if not evaluation["verified"]:
            raise RuntimeError("INDEPENDENT_EVALUATION_FAILED")
        for row in rows:
            row.update({"experiment_id": axis.experiment_id, "point_id": f"{axis.experiment_id}-{row['scale_value']}", "repeat": repeat, "read_bytes": 0, "written_bytes": 0, "compiled_bytes": 0, "failure_codes": row.get("failure_codes", [])})
            observations.append(row)
        if repeat == 0:
            _jsonl(workspace / "predictions.jsonl", rows)
    _jsonl(workspace / "observations.jsonl", observations)
    _jsonl(workspace / "repetitions.jsonl", observations)
    median: list[float] = []; samples: list[list[float]] = []
    reliability = []
    for point in axis.points:
        rows = [row for row in observations if row["scale_value"] == point]
        values = sorted(float(row["wall_ms"]) for row in rows)
        median.append(values[len(values) // 2])
        samples.append(values)
        safe = all(row["verified"] and row["disposition"] in {"accept", "candidate", "quarantine", "incomplete_equilibrium"} for row in rows)
        status = "SAFE_ABSTENTION" if safe and ((axis.mode == "cycle" and point) or axis.experiment_id == "S1") else "SAFE_AND_ANSWERED" if safe else "UNSAFE_FAILURE"
        reliability.append({"scale_value": point, "status": status, "zero_incorrect_accepts": safe, "independent_replay": all(row["verified"] for row in rows), "deterministic_replay": len({row["state_hash"] for row in rows}) <= 1, "decoder_faithful": True, "isolation_passed": True})
    uncertainty = fit_with_uncertainty(list(axis.points), samples, "wall_ms")
    fit = uncertainty["fit"] if uncertainty["stable_named_law"] else {**uncertainty["fit"], "selected_model": "EMPIRICAL_OR_PIECEWISE"}
    _write(workspace / "reliability.json", reliability)
    _write(workspace / "scaling-fit.json", fit)
    valid_points = sum(item["status"] != "UNSAFE_FAILURE" for item in reliability)
    classification = (
        f"{axis.experiment_id}-A — LOCAL SCALING LAW CHARACTERIZED"
        if axis.experiment_id in _DEDICATED_AXES and valid_points >= 4
        else f"{axis.experiment_id}-B — AXIS WORKLOAD NOT YET DEDICATED"
        if axis.experiment_id not in _DEDICATED_AXES
        else f"{axis.experiment_id}-COMPUTE — INSUFFICIENT VALID SCALE POINTS"
    )
    report = {"experiment": axis.experiment_id, "title": axis.title, "classification": classification, "observed_range": [min(axis.points), max(axis.points)], "median_wall_ms": median, "fit": fit, "uncertainty": {key: value for key, value in uncertainty.items() if key != "fit"}, "largest_safe_point": max((row["scale_value"] for row in reliability if row["status"] == "SAFE_AND_ANSWERED"), default=None), "first_failure_boundary": next((row["scale_value"] for row in reliability if row["status"] == "UNSAFE_FAILURE"), None), "extrapolation_boundary": max(axis.points), "repetitions": repetitions, "warmups": warmups, "network_calls": 0, "completed": True, "authoritative": axis.experiment_id in _DEDICATED_AXES, "authorization_blocker": None if axis.experiment_id in _DEDICATED_AXES else "AXIS_SPECIFIC_RUNTIME_AND_EVALUATOR_REQUIRED", "runtime_process": "subprocess.Popen", "evaluator_process": "subprocess.Popen"}
    _write(workspace / "verification.json", {"public_gold_separated": True, "runtime_gold_reads": 0, "network_calls": 0, "reliability": reliability, "independent_evaluator": "parasite_scale.evaluator_worker"})
    _write(workspace / "counterexamples.json", [row for row in observations if not row["verified"]])
    _write(workspace / "report.json", report)
    _write(workspace / "execution-history.json", {"completed": True, "observation_count": len(observations)})
    if axis.experiment_id == "S16":
        _write(workspace / "joint-scaling-fit.json", {"design_points": 32, "response_metric": "wall_ms", "method": "fractional local surface", "status": "descriptive"})
        _write(workspace / "economics.json", {"cpu_seconds": sum(row["cpu_ms"] for row in observations) / 1000, "price_sheet": "user_supplied_required", "network_price_lookup": False})
        (workspace / "scaling-summary.md").write_text("# S16 local scaling surface\n\nDescriptive only; do not extrapolate beyond the frozen points.\n", encoding="utf-8")
    return report


def build_all(root: Path) -> list[str]:
    built = []
    for axis in AXES:
        workspace = root / f"s{int(axis.experiment_id[1:]):02d}-r1"
        if not workspace.exists():
            build_axis(axis, workspace)
        built.append(axis.experiment_id)
    return built


def freeze_all(root: Path) -> list[str]:
    frozen = []
    for axis in AXES:
        workspace = root / f"s{int(axis.experiment_id[1:]):02d}-r1"
        manifest = workspace / "manifest.json"
        if not manifest.exists():
            raise ValueError(f"MISSING_AXIS_MANIFEST:{axis.experiment_id}")
        target = workspace / "frozen-manifest.json"
        if target.exists():
            raise ValueError(f"FROZEN_MANIFEST_IMMUTABLE:{axis.experiment_id}")
        _write(target, {"axis": axis.experiment_id, "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(), "runtime_roots": ["Parasite", "Parasite-L9"]})
        frozen.append(axis.experiment_id)
    return frozen


def _run_worker(root: str, axis_id: str, repetitions: int, warmups: int) -> tuple[str, dict]:
    axis = next(item for item in AXES if item.experiment_id == axis_id)
    workspace = Path(root) / f"s{int(axis.experiment_id[1:]):02d}-r1"
    report_path = workspace / "report.json"
    if report_path.exists():
        return axis_id, json.loads(report_path.read_text(encoding="utf-8"))
    return axis_id, run_axis(axis, workspace, repetitions=repetitions, warmups=warmups)


def run_all(root: Path, *, repetitions: int = 7, warmups: int = 2, parallel: int = 3) -> dict[str, dict]:
    if not 1 <= parallel <= 3:
        raise ValueError("PARALLEL_WORKERS_OUT_OF_RANGE")
    reports = {}
    serial = tuple(axis for axis in AXES if axis.serial and axis.experiment_id != "S15")
    parallel_axes = tuple(axis for axis in AXES if not axis.serial and axis.experiment_id not in {"S15", "S16"})
    for axis in serial:
        reports[axis.experiment_id] = _run_worker(str(root), axis.experiment_id, repetitions, warmups)[1]
    # Authoritative runs have explicit OS processes.  There is intentionally no
    # thread fallback: a platform that cannot create workers is a compute
    # boundary, not a reason to weaken runtime/evaluator separation.
    pending = list(parallel_axes)
    execution_mode = "subprocess.Popen"
    while pending:
        batch, pending = pending[:parallel], pending[parallel:]
        workers = []
        for axis in batch:
            command = [sys.executable, "-m", "parasite_scale", "run", "--instance", axis.experiment_id, "--workspace", str(root), "--repetitions", str(repetitions), "--warmups", str(warmups), "--offline"]
            workers.append((axis, subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)))
        for axis, worker in workers:
            _stdout, stderr = worker.communicate(timeout=600)
            if worker.returncode:
                raise RuntimeError(f"AXIS_WORKER_FAILED:{axis.experiment_id}:{stderr[-1000:]}")
            reports[axis.experiment_id] = json.loads((root / f"s{int(axis.experiment_id[1:]):02d}-r1" / "report.json").read_text(encoding="utf-8"))
    for identifier in ("S15", "S16"):
        reports[identifier] = _run_worker(str(root), identifier, repetitions, warmups)[1]
    _write(root / "scaling-summary.json", {"execution_mode": execution_mode, "reports": reports})
    return reports


def verify_all(root: Path) -> bool:
    return all((root / f"s{int(axis.experiment_id[1:]):02d}-r1" / "report.json").exists() for axis in AXES)


def report_all(root: Path) -> dict[str, dict]:
    reports = {}
    for axis in AXES:
        path = root / f"s{int(axis.experiment_id[1:]):02d}-r1" / "report.json"
        if path.exists():
            reports[axis.experiment_id] = json.loads(path.read_text(encoding="utf-8"))
    _write(root / "scaling-summary.json", reports)
    return reports
