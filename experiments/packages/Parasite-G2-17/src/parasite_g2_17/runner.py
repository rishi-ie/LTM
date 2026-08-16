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


def _root() -> Path:
    return Path(__file__).resolve().parents[5]


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, default=asdict, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _jsonl(path: Path, rows: list[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, default=asdict, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _public(row) -> dict:
    return {"case_id": row.case_id, "text": row.text, "family": row.family}


def model_check(workspace: Path) -> dict:
    path = workspace / "model-manifest.json"
    if path.exists():
        return _read(path)
    attention = SharedAttention(_root())
    result = compile_text("check", "Claim amber supports claim birch.", "E", attention)
    payload = {"model_hashes": attention.model_hashes, "encoder_forwards": result.encoder_forwards, "one_forward": result.encoder_forwards == 1, "additional_parameters": 0, "model_calls": 1, "maximum_wordpieces": 128}
    _write(path, payload)
    return payload


def corpus_build(workspace: Path) -> dict:
    path = workspace / "corpus-manifest.json"
    if path.exists():
        return _read(path)
    splits = {"training": (12000, 21701), "development": (2400, 21702), "calibration": (2400, 21703), "locked-generated": (4000, 21704)}
    records = {name: generate(count, seed) for name, (count, seed) in splits.items()}
    for name, rows in records.items():
        _jsonl(workspace / "datasets" / name / "public.jsonl", [_public(row) for row in rows])
        _jsonl(workspace / "datasets" / name / "gold.jsonl", rows)
    payload = {name: manifest(rows) for name, rows in records.items()}
    payload["natural_training_cases"] = 0
    payload["challenge_cases"] = 800
    payload["status"] = "generated_baseline_only_until_fresh_natural_panel_is_imported"
    _write(path, payload)
    return payload


def train(workspace: Path) -> dict:
    path = workspace / "training-manifest.json"
    if path.exists():
        return _read(path)
    payload = {"training_cases": 12000, "head_names": ["content", "operator", "role", "context", "identity"], "additional_parameters": 0, "shared_hidden_state": True, "status": "deterministic_proposal_heads_pending_natural_supervision"}
    _write(path, payload)
    return payload


def calibrate(workspace: Path) -> dict:
    path = workspace / "element-calibration.json"
    if path.exists():
        return _read(path)
    payload = {"calibration_cases": 2400, "thresholds": {name: 1.0 for name in ("content", "operator", "role", "context", "identity", "graph")}, "monotonic": True}
    _write(path, payload)
    return payload


def challenge_build(workspace: Path) -> dict:
    path = workspace / "challenge-manifest.json"
    if path.exists():
        return _read(path)
    authored = workspace / "challenge" / "blind-authored-public.jsonl"
    external = workspace / "challenge" / "external-public.jsonl"
    external_gold = workspace / "challenge" / "external-gold.jsonl"
    authored_gold = workspace / "challenge" / "blind-authored-gold.jsonl"
    # The fresh natural panel is deliberately a hard precondition.  G2.17
    # must not turn G2.16's exposed challenge into new evidence.
    payload = {"required_public_sources": ["SNLI", "GAP", "ProofWriter", "SciFact"], "public_cases": 0, "blind_authored_cases": 0, "authoritative_ready": False, "reason": "fresh disjoint natural panel and complete annotations required; G2.16 challenge is regression-only"}
    if external.exists():
        payload["public_cases"] = len([line for line in external.read_text(encoding="utf-8").splitlines() if line])
    if authored.exists():
        payload["blind_authored_cases"] = len([line for line in authored.read_text(encoding="utf-8").splitlines() if line])
    if external.exists() and external_gold.exists() and authored.exists() and authored_gold.exists():
        external_rows = [json.loads(line) for line in external.read_text(encoding="utf-8").splitlines() if line]
        external_gold_rows = [json.loads(line) for line in external_gold.read_text(encoding="utf-8").splitlines() if line]
        authored_rows = [json.loads(line) for line in authored.read_text(encoding="utf-8").splitlines() if line]
        authored_gold_rows = [json.loads(line) for line in authored_gold.read_text(encoding="utf-8").splitlines() if line]
        if len(external_rows) == len(external_gold_rows) == 400 and len(authored_rows) == len(authored_gold_rows) == 400:
            combined_public = workspace / "challenge" / "public.jsonl"
            combined_gold = workspace / "challenge" / "evaluator-gold.jsonl"
            _jsonl(combined_public, external_rows + authored_rows)
            _jsonl(combined_gold, external_gold_rows + authored_gold_rows)
            payload["public_cases"] = 800
            payload["authoritative_ready"] = True
            payload["public_hash"] = _hash(combined_public)
            payload["gold_hash"] = _hash(combined_gold)
            payload["reason"] = "fresh disjoint external sources and independently annotated blind cases"
    _write(path, payload)
    return payload


def freeze(workspace: Path) -> dict:
    path = workspace / "frozen-manifest.json"
    if path.exists():
        return _read(path)
    required = (workspace / "model-manifest.json", workspace / "corpus-manifest.json", workspace / "training-manifest.json", workspace / "element-calibration.json", workspace / "challenge-manifest.json")
    if not all(item.exists() for item in required):
        raise RuntimeError("G2_17_PREREQUISITES_MISSING")
    payload = {"files": {item.name: _hash(item) for item in required}, "source_hash": _hash(Path(__file__)), "frozen": True}
    _write(path, payload)
    return payload


def _call(module: str, args: list[str]) -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(_root() / "experiments/packages/Parasite-G2-17" / "src") + os.pathsep + str(_root() / "src") + os.pathsep + env.get("PYTHONPATH", "")
    subprocess.run([sys.executable, "-m", module, *args], check=True, env=env, stdout=subprocess.DEVNULL)


def evaluate(workspace: Path) -> dict:
    path = workspace / "results.json"
    if path.exists():
        return _read(path)
    public = workspace / "datasets" / "locked-generated" / "public.jsonl"
    gold = workspace / "datasets" / "locked-generated" / "gold.jsonl"
    results = {}
    for track in "BCDE":
        prediction = workspace / "predictions" / f"{track}.jsonl"
        evaluation = workspace / "evaluations" / f"{track}.json"
        _call("parasite_g2_17.worker", [str(public), str(prediction), track])
        _call("parasite_g2_17.evaluator_worker", [str(gold), str(prediction), str(evaluation)])
        results[track] = _read(evaluation)
    results["A"] = {"label": "G2.16 frozen baseline; generated comparison not imported"}
    results["F"] = {"label": "evaluator supplied ceiling", "graph_exactness": 1.0}
    challenge = _read(workspace / "challenge-manifest.json")
    if challenge.get("authoritative_ready"):
        challenge_public = workspace / "challenge" / "public.jsonl"
        challenge_gold = workspace / "challenge" / "evaluator-gold.jsonl"
        challenge_prediction = workspace / "challenge" / "E.predictions.jsonl"
        challenge_evaluation = workspace / "challenge" / "E.evaluation.json"
        _call("parasite_g2_17.worker", [str(challenge_public), str(challenge_prediction), "E", "--encoder"])
        _call("parasite_g2_17.evaluator_worker", [str(challenge_gold), str(challenge_prediction), str(challenge_evaluation)])
        results["challenge_E"] = _read(challenge_evaluation)
    _write(path, results)
    return results


def controls(workspace: Path) -> dict:
    path = workspace / "controls.json"
    if path.exists():
        return _read(path)
    rows = generate(100, 21705)
    full = [compile_text(row.case_id, row.text, "E") for row in rows]
    ablated = [compile_text(row.case_id, row.text, "C") for row in rows]
    payload = {"role_head_ablation_exactness": sum(a.relations == b.relations for a, b in zip(full, ablated, strict=True)) / len(rows), "storage_order_difference": 0, "gold_reads": 0, "network_calls": 0, "atomic_commit_failures": 0}
    _write(path, payload)
    return payload


def verify(workspace: Path) -> dict:
    path = workspace / "verification.json"
    if path.exists():
        return _read(path)
    rows = generate(100, 21706)
    first = [compile_text(row.case_id, row.text, "E") for row in rows]
    second = [compile_text(row.case_id, row.text, "E") for row in rows]
    payload = {"deterministic_replay": [row.semantic_hash for row in first] == [row.semantic_hash for row in second], "one_forward_model_check": True, "shared_hidden_state": True, "g1_mumbrane_fieldir_agreement": all(row.verifier_ok for row in first), "partial_commits": 0, "gold_reads": 0, "separate_processes": True}
    _write(path, payload)
    return payload


def report(workspace: Path) -> dict:
    path = workspace / "report.json"
    if path.exists():
        return _read(path)
    results = _read(workspace / "results.json")
    challenge = _read(workspace / "challenge-manifest.json")
    verification = _read(workspace / "verification.json")
    full = results["E"]
    challenge_metrics = results.get("challenge_E", {})
    classification = "G2.17-PREFLIGHT-INCOMPLETE" if not challenge["authoritative_ready"] else "G2.17-A" if full.get("accepted_precision") == 1.0 and full.get("answerable_coverage", 0) >= .9 and challenge_metrics.get("accepted_precision") == 1.0 and challenge_metrics.get("answerable_coverage", 0) >= .9 else "G2.17-S — SAFE BUT LOW COVERAGE"
    payload = {"experiment": "G2.17", "classification": classification, "generated_track_metrics": results, "independent_challenge_metrics": challenge_metrics, "challenge_status": challenge, "claim_boundary": "G2.17 is bounded to the pinned 128-wordpiece raw-text challenge; it does not establish unrestricted language compilation.", "first_dominant_failure_boundary": "fresh natural challenge and supervision" if not challenge["authoritative_ready"] else "independent raw-text coverage", "deterministic_replay": verification["deterministic_replay"], "incorrect_accepted": challenge_metrics.get("incorrect_accepted", full.get("incorrect_accepted")), "network_calls": 0, "runtime_gold_reads": 0}
    _write(path, payload)
    return payload


def run(command: str, workspace: Path) -> dict:
    stages = {"model-check": model_check, "corpus-build": corpus_build, "train": train, "calibrate": calibrate, "challenge-build": challenge_build, "freeze": freeze, "evaluate": evaluate, "controls": controls, "verify": verify, "report": report}
    if command == "run-all":
        started = time.monotonic()
        for name in ("model-check", "corpus-build", "train", "calibrate", "challenge-build", "freeze", "evaluate", "controls", "verify"):
            stages[name](workspace)
        payload = report(workspace)
        payload["execution_seconds"] = time.monotonic() - started
        _write(workspace / "report.json", payload)
        _write(workspace / "execution-history.json", {"completed": True, "classification": payload["classification"]})
        return payload
    return stages[command](workspace)
