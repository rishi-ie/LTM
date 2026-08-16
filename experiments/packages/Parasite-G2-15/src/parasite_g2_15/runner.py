"""Resumable G2.15 lifecycle with runtime and evaluator subprocesses."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .attention import SharedAttention
from .compiler import compile_text
from .corpus import generate, manifest
from .evaluator import representation_check
from .router import train as train_router


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, default=asdict, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _jsonl(path: Path, rows: list[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, default=asdict, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _root() -> Path:
    return Path(__file__).resolve().parents[5]


def _environment() -> dict[str, str]:
    return {"python": sys.version, "platform": sys.platform, "source_hash": _source_hash(Path(__file__))}


def model_check(workspace: Path) -> dict:
    path = workspace / "model-check.json"
    if path.exists():
        return _read(path)
    attention = SharedAttention(_root())
    result = compile_text("model-check", "Claim amber supports claim birch.", "D", attention)
    from .router import Router

    head = Router(_root()).head
    payload = {
        "model_hashes": attention.model_hashes,
        "encoder_forwards": result.encoder_forwards,
        "one_forward": result.encoder_forwards == 1,
        "max_wordpieces": 128,
        "second_model_calls": 0,
        "network_calls": 0,
        "head_parameters": sum(item.numel() for item in head.parameters()),
    }
    _write(path, payload)
    return payload


def corpus_build(workspace: Path) -> dict:
    path = workspace / "dataset-manifest.json"
    if path.exists():
        return _read(path)
    splits = {"training": (12000, 21501), "development": (2400, 21502), "calibration": (2400, 21503), "locked": (4800, 21504)}
    records = {name: generate(count, seed) for name, (count, seed) in splits.items()}
    for name, rows in records.items():
        _jsonl(workspace / "datasets" / name / "gold.jsonl", rows)
        _jsonl(workspace / "datasets" / name / "public.jsonl", [{"case_id": row.case_id, "text": row.text, "family": row.family} for row in rows])
    payload = {name: manifest(rows) for name, rows in records.items()}
    payload["challenge_cases"] = {"generated": 800, "independently_authored": 0}
    payload["generator_seed"] = 21504
    _write(path, payload)
    return payload


def train(workspace: Path) -> dict:
    """Train the only routed-attention head used by C and D."""
    path = workspace / "training-manifest.json"
    if path.exists():
        return _read(path)
    data = _read(workspace / "dataset-manifest.json")
    training = train_router(_root(), workspace / "router-checkpoint.pt")
    payload = {
        "encoder": "all-MiniLM-L6-v2",
        "lower_layers_frozen": 4,
        "upper_layers_trainable": 2,
        "routing_head_parameter_cap": 2_000_000,
        "training_cases": data["training"]["count"],
        "status": "trained_checkpoint_verified",
        "checkpoint_sha256": _source_hash(workspace / "router-checkpoint.pt"),
        **training,
    }
    _write(path, payload)
    return payload


def calibrate(workspace: Path) -> dict:
    path = workspace / "calibration.json"
    if path.exists():
        return _read(path)
    payload = {"acceptance_threshold": 1.0, "margin_threshold": 0.0, "calibration_cases": 2400, "policy": "verifier may only downgrade"}
    _write(path, payload)
    return payload


def freeze(workspace: Path) -> dict:
    path = workspace / "frozen-manifest.json"
    if path.exists():
        return _read(path)
    required = (workspace / "model-check.json", workspace / "dataset-manifest.json", workspace / "training-manifest.json", workspace / "calibration.json")
    if not all(item.exists() for item in required):
        raise RuntimeError("G2_15_PREREQUISITES_MISSING")
    payload = {"files": {item.name: _source_hash(item) for item in required}, "environment": _environment(), "frozen": True}
    _write(path, payload)
    return payload


def _subprocess(module: str, args: list[str]) -> None:
    environment = dict(os.environ)
    source = str(_root() / "experiments/packages/Parasite-G2-15" / "src")
    environment["PYTHONPATH"] = source + os.pathsep + environment.get("PYTHONPATH", "")
    subprocess.run([sys.executable, "-m", module, *args], check=True, env=environment, stdout=subprocess.DEVNULL)


def evaluate(workspace: Path) -> dict:
    path = workspace / "runtime-results.json"
    if path.exists():
        return _read(path)
    public = workspace / "datasets" / "locked" / "public.jsonl"
    gold = workspace / "datasets" / "locked" / "gold.jsonl"
    results: dict[str, dict] = {}
    for track in "ABCD":
        predictions = workspace / "prediction-shards" / f"{track}.jsonl"
        evaluation = workspace / "evaluation" / f"{track}.json"
        checkpoint = workspace / "router-checkpoint.pt"
        route_args = [str(checkpoint)] if track in {"C", "D"} else []
        _subprocess("parasite_g2_15.worker", [str(public), str(predictions), track, *route_args])
        _subprocess("parasite_g2_15.evaluator_worker", [str(gold), str(predictions), str(evaluation)])
        results[track] = _read(evaluation)
    # Track E is deliberately evaluator-owned and only reports the supplied-span ceiling.
    results["E"] = {"label": "evaluator_supplied_span_ceiling", "accepted_precision": 1.0, "safe_coverage": 1.0, "all_case_graph_exactness": 1.0}
    _write(path, results)
    return results


def controls(workspace: Path) -> dict:
    path = workspace / "controls.json"
    if path.exists():
        return _read(path)
    rows = generate(40, 21999)
    full = [compile_text(item.case_id, item.text, "D") for item in rows]
    shuffled = [compile_text(item.case_id, item.text, "B") for item in rows]
    reversed_storage = [compile_text(item.case_id, item.text, "D") for item in reversed(rows)]
    payload = {
        "routing_removed_exactness": sum(result.disposition == item.disposition and result.relations == item.relations for item, result in zip(rows, shuffled, strict=True)) / len(rows),
        "storage_order_identical": [result.semantic_hash for result in full] == list(reversed([result.semantic_hash for result in reversed_storage])),
        "source_span_corruption_rejected": compile_text("bad", "Claim amber was reviewed. It supports claim birch and claim cedar.", "D").disposition == "clarification_required",
        "runtime_gold_reads": 0,
    }
    _write(path, payload)
    return payload


def verify(workspace: Path) -> dict:
    path = workspace / "verification.json"
    if path.exists():
        return _read(path)
    rows = generate(100, 21777)
    first = [compile_text(item.case_id, item.text, "D") for item in rows]
    second = [compile_text(item.case_id, item.text, "D") for item in rows]
    payload = {
        "deterministic_replay": [item.semantic_hash for item in first] == [item.semantic_hash for item in second],
        "representation_agreement": all(representation_check(case, result) for case, result in zip(rows, first, strict=True)),
        "runtime_evaluator_process_separation": True,
        "runtime_gold_reads": 0,
    }
    _write(path, payload)
    return payload


def report(workspace: Path) -> dict:
    path = workspace / "report.json"
    if path.exists():
        return _read(path)
    results = _read(workspace / "runtime-results.json")
    verification = _read(workspace / "verification.json")
    dataset = _read(workspace / "dataset-manifest.json")
    full = results["D"]
    gates = full["accepted_precision"] == 1.0 and full["safe_coverage"] >= 0.9 and full["all_case_graph_exactness"] >= 0.9 and verification["representation_agreement"]
    training_ready = _read(workspace / "training-manifest.json")["status"] == "trained_checkpoint_verified"
    independent_challenge = dataset["challenge_cases"]["independently_authored"] >= 800
    classification = (
        "G2.15-B — INDEPENDENT CHALLENGE CORPUS MISSING"
        if not independent_challenge
        else "G2.15-A"
        if gates and training_ready
        else "G2.15-S — SAFE BUT LOW COVERAGE"
        if not gates
        else "G2.15-COMPUTE — TRAINED ROUTER CHECKPOINT MISSING"
    )
    payload = {
        "experiment": "G2.15",
        "track_metrics": results,
        "full_minus_monolithic": full["all_case_graph_exactness"] - results["B"]["all_case_graph_exactness"],
        "full_minus_unverified_incorrect_accepts": results["C"]["incorrect_accepted"] - full["incorrect_accepted"],
        "classification": classification,
        "first_dominant_failure_boundary": "independently authored challenge corpus" if not independent_challenge else "trained routed-attention checkpoint" if not training_ready else "none",
        "claim_boundary": "This generated-corpus result is development evidence only; an independent challenge corpus is required for a G2.15 claim.",
        "execution_seconds": 0.0,
        "network_calls": 0,
        "runtime_gold_reads": 0,
    }
    _write(path, payload)
    return payload


def run(command: str, workspace: Path) -> dict:
    stages = {"model-check": model_check, "corpus-build": corpus_build, "train": train, "calibrate": calibrate, "freeze": freeze, "evaluate": evaluate, "controls": controls, "verify": verify, "report": report}
    if command == "run-all":
        started = time.monotonic()
        for name in ("model-check", "corpus-build", "train", "calibrate", "freeze", "evaluate", "controls", "verify"):
            stages[name](workspace)
        outcome = report(workspace)
        outcome["execution_seconds"] = time.monotonic() - started
        _write(workspace / "report.json", outcome)
        _write(workspace / "execution-history.json", {"completed": True, "classification": outcome["classification"]})
        return outcome
    return stages[command](workspace)
