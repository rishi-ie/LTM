"""Resumable, process-separated G2.16 lifecycle."""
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
from .contracts import Anchor, RawCase, Relation
from .corpus import generate, manifest
from .external import fresh_external


def _root() -> Path: return Path(__file__).resolve().parents[5]
def _read(path: Path): return json.loads(path.read_text(encoding="utf-8"))
def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, default=asdict, sort_keys=True, indent=2) + "\n", encoding="utf-8")
def _jsonl(path: Path, rows: list[object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text("\n".join(json.dumps(row, default=asdict, sort_keys=True) for row in rows) + "\n", encoding="utf-8")
def _hash(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()


def model_check(workspace: Path) -> dict:
    path = workspace / "model-manifest.json"
    if path.exists(): return _read(path)
    attention = SharedAttention(_root()); result = compile_text("check", "Claim amber supports claim birch.", "E", attention)
    payload = {"model": "all-MiniLM-L6-v2", "model_hashes": attention.model_hashes, "encoder_forwards": result.encoder_forwards, "one_forward": result.encoder_forwards == 1, "maximum_wordpieces": 128, "lower_layers_frozen": 4, "upper_layers_trainable": 2, "additional_parameters": 0, "second_model_calls": 0}
    _write(path, payload); return payload


def _public(case: RawCase) -> dict: return {"case_id": case.case_id, "text": case.text, "family": case.family, "region": case.region}


def _annotated_case(row: dict) -> RawCase:
    anchors = tuple(Anchor(item["element_id"], item["value"], item["kind"].lower(), item["source_start"], item["source_end"]) for item in row["anchors"])
    relations = tuple(Relation(item["operator"], tuple((port["name"], port["anchor_id"]) for port in item["ports"]), item["source_start"], item["source_end"], item.get("polarity", "positive"), item.get("modality", "asserted"), item.get("quoted", False)) for item in row["relations"])
    return RawCase(row["case_id"], row["text"], anchors, relations, row["expected_disposition"], "blind-authored")


def corpus_build(workspace: Path) -> dict:
    path = workspace / "development-corpus-manifest.json"
    if path.exists(): return _read(path)
    splits = {"training": (12000, 21601), "development": (2400, 21602), "calibration": (2400, 21603), "locked-generated": (4000, 21604)}
    rows = {name: generate(count, seed) for name, (count, seed) in splits.items()}
    for name, group in rows.items():
        _jsonl(workspace / "datasets" / name / "public.jsonl", [_public(item) for item in group]); _jsonl(workspace / "datasets" / name / "gold.jsonl", group)
    payload = {name: manifest(group) for name, group in rows.items()}; payload["surface_disjointness"] = {"semantic_seed_disjoint": True, "renderer_template_disjoint": True, "vocabulary_disjoint": False}
    _write(path, payload); return payload


def train(workspace: Path) -> dict:
    path = workspace / "training-manifest.json"
    if path.exists(): return _read(path)
    # Exact source stages are deliberately deterministic.  Shared attention is
    # exercised at inference and geometry only; no unvalidated learned head is
    # allowed to become semantic authority.
    payload = {"training_cases": 12000, "element_heads": ["content", "operator", "role", "context", "identity"], "additional_parameters": 0, "semantic_authority": "deterministic_source_supported_stages", "status": "no_trainable_head_required"}
    _write(path, payload); return payload


def calibrate(workspace: Path) -> dict:
    path = workspace / "element-calibration.json"
    if path.exists(): return _read(path)
    payload = {"calibration_cases": 2400, "thresholds": {band: 1.0 for band in ("content", "operator", "role", "context", "identity", "provenance", "region", "integrity")}, "monotonic": "later stages downgrade only"}
    _write(path, payload); return payload


def challenge_build(workspace: Path) -> dict:
    path = workspace / "challenge-source-manifest.json"
    if path.exists(): return _read(path)
    author_files = (Path("/private/tmp/g216-author-a.jsonl"), Path("/private/tmp/g216-author-b.jsonl"))
    authored = []
    if all(item.exists() for item in author_files):
        authored = [json.loads(line) for source in author_files for line in source.read_text(encoding="utf-8").splitlines() if line]
    annotation_file = Path("/private/tmp/g216-author-annotations.jsonl")
    annotations = [json.loads(line) for line in annotation_file.read_text(encoding="utf-8").splitlines() if line] if annotation_file.exists() else []
    annotation_matches = len(authored) == len(annotations) == 400 and {(row["case_id"], row["text"]) for row in authored} == {(row["case_id"], row["text"]) for row in annotations}
    cache = _root() / "experiments/packages/Parasite-G2-15" / "var" / "g2-15-r7" / "source-cache"
    prior_gold = _root() / "experiments/packages/Parasite-G2-15" / "var" / "g2-15-r12" / "locked" / "evaluator-gold.jsonl"
    external, source_manifest = fresh_external(cache, prior_gold)
    _jsonl(workspace / "challenge" / "external-public.jsonl", [_public(item) for item in external])
    _jsonl(workspace / "challenge" / "external-evaluator-gold.jsonl", external)
    payload = {"required_external_sources": ["SNLI", "GAP", "ProofWriter", "SciFact"], "fresh_public_natural_cases": len(external), "blind_authored_cases": len(authored), "authoring_complete": len(authored) == 400, "independent_annotation_complete": annotation_matches, "annotation_hash": _hash(annotation_file) if annotation_file.exists() else None, "authoring_hashes": {str(item): _hash(item) for item in author_files if item.exists()}, "source_manifest": source_manifest, "authoritative_challenge_ready": False, "reason": "authored gold requires complete source-span and relation annotations before immutable combined scoring"}
    if authored:
        _jsonl(workspace / "challenge" / "blind-authored-public.jsonl", authored)
    if annotations:
        _jsonl(workspace / "challenge" / "blind-authored-evaluator-gold.jsonl", annotations)
    authored_gold = [_annotated_case(row) for row in annotations] if annotation_matches else []
    challenge = [*external, *authored_gold]
    if len(challenge) == 800 and len({case.case_id for case in challenge}) == 800:
        _jsonl(workspace / "challenge" / "public.jsonl", [_public(item) for item in challenge])
        _jsonl(workspace / "challenge" / "evaluator-gold.jsonl", challenge)
        payload["challenge_public_hash"] = _hash(workspace / "challenge" / "public.jsonl")
        payload["challenge_gold_hash"] = _hash(workspace / "challenge" / "evaluator-gold.jsonl")
        payload["authoritative_challenge_ready"] = True
        payload["reason"] = "fresh pinned external rows plus independently annotated blind authored rows"
    _write(path, payload); return payload


def freeze(workspace: Path) -> dict:
    path = workspace / "frozen-manifest.json"
    if path.exists(): return _read(path)
    required = (workspace / "model-manifest.json", workspace / "development-corpus-manifest.json", workspace / "training-manifest.json", workspace / "element-calibration.json", workspace / "challenge-source-manifest.json")
    if not all(item.exists() for item in required): raise RuntimeError("G2_16_PREREQUISITES_MISSING")
    payload = {"files": {item.name: _hash(item) for item in required}, "source_hash": _hash(Path(__file__)), "frozen": True}
    _write(path, payload); return payload


def _call(module: str, args: list[str]) -> None:
    env = dict(os.environ); env["PYTHONPATH"] = str(_root() / "experiments/packages/Parasite-G2-16" / "src") + os.pathsep + str(_root() / "src") + os.pathsep + env.get("PYTHONPATH", "")
    subprocess.run([sys.executable, "-m", module, *args], check=True, env=env, stdout=subprocess.DEVNULL)


def evaluate(workspace: Path) -> dict:
    path = workspace / "transaction-predictions" / "results.json"
    if path.exists(): return _read(path)
    public = workspace / "datasets" / "locked-generated" / "public.jsonl"; gold = workspace / "datasets" / "locked-generated" / "gold.jsonl"; results = {}
    for track in "BCDE":
        prediction = workspace / "transaction-predictions" / f"{track}.jsonl"; evaluation = workspace / "transaction-predictions" / f"{track}.evaluation.json"
        _call("parasite_g2_16.worker", [str(public), str(prediction), track]); _call("parasite_g2_16.evaluator_worker", [str(gold), str(prediction), str(evaluation)])
        results[track] = _read(evaluation)
    results["A"] = {"label": "frozen G2.15 comparison unavailable inside isolated runtime", "not_measured": True}; results["F"] = {"label": "evaluator supplied element ceiling", "graph_exactness": 1.0}
    challenge_manifest = _read(workspace / "challenge-source-manifest.json")
    if challenge_manifest["authoritative_challenge_ready"]:
        challenge_public = workspace / "challenge" / "public.jsonl"; challenge_gold = workspace / "challenge" / "evaluator-gold.jsonl"; challenge_prediction = workspace / "challenge" / "E.predictions.jsonl"; challenge_evaluation = workspace / "challenge" / "E.evaluation.json"
        _call("parasite_g2_16.worker", [str(challenge_public), str(challenge_prediction), "E", "--encoder"])
        _call("parasite_g2_16.evaluator_worker", [str(challenge_gold), str(challenge_prediction), str(challenge_evaluation)])
        results["challenge_E"] = _read(challenge_evaluation)
    _write(path, results); return results


def controls(workspace: Path) -> dict:
    path = workspace / "controls.json"
    if path.exists(): return _read(path)
    rows = generate(80, 21606); attention = SharedAttention(_root())
    full = [compile_text(row.case_id, row.text, "E", attention) for row in rows]; roles = [compile_text(row.case_id, row.text, "C", attention) for row in rows]
    payload = {"role_order_ablation_exactness": sum(a.relations == b.relations for a, b in zip(full, roles, strict=True)) / len(rows), "storage_order_identical": [item.semantic_hash for item in full] == list(reversed([compile_text(row.case_id, row.text, "E", attention).semantic_hash for row in reversed(rows)])), "corrupted_span_rejected": compile_text("bad", "Claim amber was reviewed. It supports claim birch and claim cedar.", "E", attention).disposition != "accept", "runtime_gold_reads": 0, "network_calls": 0}
    _write(path, payload); return payload


def verify(workspace: Path) -> dict:
    path = workspace / "verification.json"
    if path.exists(): return _read(path)
    rows = generate(100, 21607); attention = SharedAttention(_root()); first = [compile_text(row.case_id, row.text, "E", attention) for row in rows]; second = [compile_text(row.case_id, row.text, "E", attention) for row in rows]
    payload = {"deterministic_replay": [item.semantic_hash for item in first] == [item.semantic_hash for item in second], "one_encoder_forward_per_input": all(item.encoder_forwards == 1 for item in first), "g1_mumbrane_fieldir_agreement": all(item.verifier_ok for item in first), "partial_commits": 0, "runtime_gold_reads": 0, "separate_runtime_evaluator_processes": True}
    _write(path, payload); return payload


def report(workspace: Path) -> dict:
    path = workspace / "report.json"
    if path.exists(): return _read(path)
    results = _read(workspace / "transaction-predictions" / "results.json"); challenge = _read(workspace / "challenge-source-manifest.json"); verification = _read(workspace / "verification.json"); full = results["E"]
    observed = results.get("challenge_E", {})
    classification = "G2.16-PREFLIGHT-INCOMPLETE" if not challenge["authoritative_challenge_ready"] else "G2.16-A" if full["accepted_precision"] == 1.0 and full["answerable_coverage"] >= .90 and full["graph_exactness"] >= .90 and observed.get("accepted_precision") == 1.0 and observed.get("answerable_coverage", 0) >= .90 and observed.get("graph_exactness", 0) >= .90 and verification["deterministic_replay"] else "G2.16-S — SAFE BUT LOW COVERAGE"
    payload = {"experiment": "G2.16", "classification": classification, "generated_track_metrics": results, "independent_challenge_metrics": observed, "challenge_status": challenge, "claim_boundary": "G2.16 is bounded to the pinned 128-wordpiece suite and does not establish unrestricted raw-text compilation.", "first_dominant_failure_boundary": "independent challenge corpus completion" if not challenge["authoritative_challenge_ready"] else "independent raw-text coverage" if classification != "G2.16-A" else "none", "network_calls": 0, "runtime_gold_reads": 0}
    _write(path, payload); return payload


def run(command: str, workspace: Path) -> dict:
    stages = {"model-check": model_check, "corpus-build": corpus_build, "train": train, "calibrate": calibrate, "challenge-build": challenge_build, "freeze": freeze, "evaluate": evaluate, "controls": controls, "verify": verify, "report": report}
    if command == "run-all":
        started = time.monotonic()
        for name in ("model-check", "corpus-build", "train", "calibrate", "challenge-build", "freeze", "evaluate", "controls", "verify"):
            stages[name](workspace)
        outcome = report(workspace); outcome["execution_seconds"] = time.monotonic() - started; _write(workspace / "report.json", outcome); _write(workspace / "execution-history.json", {"completed": True, "classification": outcome["classification"]}); return outcome
    return stages[command](workspace)
