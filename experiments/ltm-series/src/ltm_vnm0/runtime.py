"""Public-only VNM-0 runtime; this module has no hidden-annotation capability."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .core import optimize
from .schemas import FlowProblem, RuntimeResult


def _load_jsonl(path: Path) -> tuple[dict[str, object], ...]:
    return tuple(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _normalize(values: np.ndarray) -> np.ndarray:
    array = np.asarray(values, dtype=np.float64)
    return array / np.maximum(np.linalg.norm(array, axis=-1, keepdims=True), 1e-8)


def compatibility(outbound: np.ndarray, inbound: np.ndarray) -> np.ndarray:
    left = _normalize(outbound); right = _normalize(inbound)
    return np.einsum("isd,jtd->ijst", left, right, optimize=True).max(axis=(2, 3))


def relevance(query: np.ndarray, slots: np.ndarray) -> np.ndarray:
    return np.einsum("sd,itd->ist", _normalize(query), _normalize(slots), optimize=True).max(axis=(1, 2))


def build_problem(
    case: dict[str, object], arrays: dict[str, np.ndarray], energy: dict[str, float], *, control: str = "full",
) -> FlowProblem:
    query_index = int(case["query_index"])
    matrix = compatibility(arrays["outbound"], arrays["inbound"])
    start = relevance(arrays["query_start"][query_index], arrays["inbound"])
    goal = relevance(arrays["query_goal"][query_index], arrays["outbound"])
    compatibility_floor = float(energy.get("compatibility_floor", 0.0))
    relevance_floor = float(energy.get("relevance_floor", 0.0))
    scaled = (matrix - compatibility_floor) / max(1e-8, 1.0 - compatibility_floor)
    matrix = np.where(
        matrix >= compatibility_floor,
        np.clip(scaled, 0.0, 1.0),
        -float(energy.get("incompatibility_penalty", 4.0)),
    )
    start = np.clip((start - relevance_floor) / max(1e-8, 1.0 - relevance_floor), 0.0, 1.0)
    goal = np.clip((goal - relevance_floor) / max(1e-8, 1.0 - relevance_floor), 0.0, 1.0)
    if control == "single_vector":
        content = _normalize(arrays["content"])
        matrix = content @ content.T
        query = _normalize(arrays["query_content"][query_index])
        start = content @ query; goal = start.copy()
    elif control == "similarity":
        content = _normalize(arrays["content"])
        query = _normalize(arrays["query_content"][query_index])
        start = content @ query; goal = start.copy(); matrix = np.zeros_like(matrix)
    elif control == "phase_free":
        matrix = np.maximum(matrix, matrix.T)
    elif control == "transposed":
        matrix = matrix.T
    elif control == "shuffled":
        order = np.random.default_rng(1701).permutation(len(matrix))
        matrix = compatibility(arrays["outbound"][order], arrays["inbound"])
    elif control == "random":
        random = np.random.default_rng(1702).normal(size=matrix.shape)
        matrix = (random + random.T) / 2
    return FlowProblem(
        str(case["case_id"]), start, goal, matrix, int(case["maximum_depth"]),
        float(energy["prompt_weight"]), float(energy["compatibility_weight"]), float(energy["length_cost"]),
    )


def infer_case(
    case: dict[str, object], arrays: dict[str, np.ndarray], settings: dict[str, object],
    acceptance_margin: float, *, control: str = "full",
) -> RuntimeResult:
    problem = build_problem(case, arrays, settings["energy"], control=control)  # type: ignore[arg-type]
    if control == "no_optimizer":
        path = [int(np.argmax(problem.start_relevance))]
        for _ in range(1, problem.maximum_depth):
            path.append(int(np.argmax(problem.compatibility[path[-1]])))
        from .core import path_energy
        return RuntimeResult(problem.problem_id, "candidate", tuple(path), (), (), path_energy(problem, tuple(path)), 0.0, (), ())
    return optimize(problem, settings["optimizer"], acceptance_margin)  # type: ignore[arg-type]


def _load_arrays(split_root: Path, field: dict[str, object]) -> dict[str, np.ndarray]:
    with np.load(split_root / "public" / str(field["vector_file"]), allow_pickle=False) as payload:
        return {name: payload[name] for name in payload.files}


def run_split(
    workspace: Path, split: str, settings: dict[str, object], acceptance_margin: float,
    *, control: str = "full", appended: bool = False,
) -> dict[str, object]:
    root = workspace / "datasets" / split
    fields = {str(row["field_id"]): row for row in _load_jsonl(root / "public" / "fields.jsonl")}
    cases = _load_jsonl(root / "public" / "cases.jsonl")
    grouped: dict[str, list[dict[str, object]]] = {}
    for case in cases:
        grouped.setdefault(str(case["field_id"]), []).append(case)
    predictions: list[dict[str, object]] = []
    for field_id, rows in grouped.items():
        arrays = _load_arrays(root, fields[field_id])
        if appended and "append_content" in arrays:
            for name in ("content", "inbound", "outbound", "confidence"):
                arrays[name] = np.concatenate((arrays[name], arrays[f"append_{name}"]), axis=0)
        for case in rows:
            result = infer_case(case, arrays, settings, acceptance_margin, control=control)
            predictions.append(asdict(result))
    payload = {
        "split": split, "control": control, "appended": appended,
        "cases": len(predictions), "predictions": predictions,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["payload_sha256"] = hashlib.sha256(encoded).hexdigest()
    return payload
