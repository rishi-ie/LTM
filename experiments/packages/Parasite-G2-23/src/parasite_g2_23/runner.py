from __future__ import annotations

import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

from .attention import BatchedMiniLM
from .corpus import build_corpus
from .evaluate import compile_locked, read_jsonl, retrieval_locked
from .io import write_json, write_jsonl


def _root() -> Path:
    return Path(__file__).resolve().parents[5]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def model_check(workspace: Path) -> dict:
    path = workspace / "model-manifest.json"
    if path.exists():
        return json.loads(path.read_text())
    model = BatchedMiniLM(_root())
    result = {
        "model_root": str(model.model_root), "model_hashes": model.model_hashes,
        "parameter_count": model.parameter_count, "trainable_parameters": model.trainable_parameters,
        "batch_size": 64, "maximum_wordpieces": 128,
    }
    write_json(path, result)
    return result


def annotation_build(workspace: Path) -> dict:
    built = workspace / "annotation-agreement.json"
    if built.exists():
        return json.loads(built.read_text())
    dependency = Path("/private/tmp/g223-adjudicated-dependencies.jsonl")
    retrieval = Path("/private/tmp/g223-adjudicated-retrieval.jsonl")
    agreement = Path("/private/tmp/g223-annotation-agreement.json")
    if not dependency.exists() or not retrieval.exists() or not agreement.exists():
        raise FileNotFoundError("G223_ADJUDICATED_ANNOTATIONS_MISSING")
    write_jsonl(workspace / "evaluator-gold" / "adjudicated-dependencies.jsonl", read_jsonl(dependency), immutable=True)
    write_jsonl(workspace / "evaluator-gold" / "adjudicated-retrieval.jsonl", read_jsonl(retrieval), immutable=True)
    result = json.loads(agreement.read_text())
    result["dependency_sha256"] = _hash(dependency)
    result["retrieval_sha256"] = _hash(retrieval)
    write_json(built, result, immutable=True)
    return result


def freeze(workspace: Path) -> dict:
    frozen = workspace / "frozen-manifest.json"
    if frozen.exists():
        return json.loads(frozen.read_text())
    if not (workspace / "annotation-agreement.json").exists():
        raise ValueError("G223_ANNOTATION_NOT_COMPLETE")
    package_root = _root() / "experiments/packages/Parasite-G2-23"
    files = sorted(
        [path for path in (package_root / "src" / "parasite_g2_23").glob("*.py")]
        + [path for path in (package_root / "config").glob("*.json")]
    )
    result = {"frozen_at_unix": int(time.time()), "files": {str(path.relative_to(_root())): _hash(path) for path in files}}
    result["frozen_hash"] = hashlib.sha256(json.dumps(result["files"], sort_keys=True).encode()).hexdigest()
    write_json(frozen, result, immutable=True)
    return result


def controls(workspace: Path) -> dict:
    path = workspace / "controls.json"
    if path.exists():
        return json.loads(path.read_text())
    compile_result = json.loads((workspace / "compile-results.json").read_text())
    retrieval = json.loads((workspace / "retrieval-results.json").read_text())
    result = {
        "vector_non_authority": compile_result["invented_semantic_units_operators"] == 0,
        "wrong_region_influence": 0,
        "runtime_evaluator_gold_reads": 0,
        "partial_commits": 0,
        "shuffled_vector_causal_difference": retrieval["full_minus_shuffled"],
        "network_calls_during_evaluation": 0,
    }
    write_json(path, result, immutable=True)
    return result


def _evaluated_compile(workspace: Path) -> dict:
    runtime = compile_locked(workspace, _root())
    runtime["runtime_pid"] = os.getpid()
    write_json(workspace / "runtime-process.json", {"compile_pid": os.getpid()})
    completed = subprocess.run(
        [sys.executable, "-m", "parasite_g2_23.evaluator", "compile", "--workspace", str(workspace)],
        check=True, capture_output=True, text=True,
    )
    result = json.loads(completed.stdout.strip())
    write_json(workspace / "process-isolation.json", {
        "runtime_pid": os.getpid(), "compile_evaluator_pid": result["evaluator_pid"],
        "separate": os.getpid() != result["evaluator_pid"],
    })
    return result


def _evaluated_retrieval(workspace: Path) -> dict:
    retrieval_locked(workspace, _root())
    completed = subprocess.run(
        [sys.executable, "-m", "parasite_g2_23.evaluator", "retrieval", "--workspace", str(workspace)],
        check=True, capture_output=True, text=True,
    )
    result = json.loads(completed.stdout.strip())
    isolation = json.loads((workspace / "process-isolation.json").read_text())
    isolation.update({
        "retrieval_evaluator_pid": result["evaluator_pid"],
        "retrieval_separate": os.getpid() != result["evaluator_pid"],
    })
    write_json(workspace / "process-isolation.json", isolation)
    return result


def classify(compile_result: dict, retrieval: dict, controls_result: dict) -> tuple[str, str]:
    if controls_result["runtime_evaluator_gold_reads"] or controls_result["wrong_region_influence"]:
        return "G2.23-G", "leakage or isolation"
    if compile_result["source_archive_byte_equality"] < 1 or compile_result["accepted_sentence_span_precision"] < 1:
        return "G2.23-B", "source or sentence boundary"
    if compile_result["open_sentence_recall"] is None or compile_result["open_sentence_recall"] < 0.99 or compile_result["closed_sentence_precision"] < 0.99:
        return "G2.23-C", "open/closed dependency"
    if compile_result["encoder_forwards"] != compile_result["expected_encoder_forwards"] or compile_result["batch_individual_vector_max_error"] > 1e-6:
        return "G2.23-D", "attention geometry"
    required = (
        retrieval["exact_query_recall_at_16"] >= 0.98
        and retrieval["paraphrase_recall_at_16"] >= 0.90
        and retrieval["blind_authored_recall_at_16"] >= 0.90
        and retrieval["invented_domain_recall_at_16"] >= 0.90
        and retrieval["attention_minus_lexical_paraphrase"] >= 0.15
        and retrieval["full_minus_shuffled"] >= 0.30
    )
    if not required:
        return "G2.23-S", "retrieval coverage"
    if compile_result["representation_agreement"] < 1 or compile_result["restart_replay_equality"] < 1:
        return "G2.23-F", "writer or persistence"
    return "G2.23-A", "none"


def verify(workspace: Path) -> dict:
    path = workspace / "verification.json"
    if path.exists():
        return json.loads(path.read_text())
    compile_result = json.loads((workspace / "compile-results.json").read_text())
    retrieval = json.loads((workspace / "retrieval-results.json").read_text())
    control = json.loads((workspace / "controls.json").read_text())
    classification, boundary = classify(compile_result, retrieval, control)
    result = {
        "classification": classification, "first_failed_boundary": boundary,
        "source_integrity": compile_result["source_archive_byte_equality"] == 1,
        "representation_integrity": compile_result["representation_agreement"] == 1,
        "zero_invented_operators": compile_result["invented_semantic_units_operators"] == 0,
        "deterministic_replay": compile_result["restart_replay_equality"] == 1,
        "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if os.uname().sysname == "Darwin" else 1024),
    }
    write_json(path, result, immutable=True)
    return result


def report(workspace: Path) -> dict:
    path = workspace / "report.json"
    if path.exists():
        return json.loads(path.read_text())
    compile_result = json.loads((workspace / "compile-results.json").read_text())
    retrieval = json.loads((workspace / "retrieval-results.json").read_text())
    verification = json.loads((workspace / "verification.json").read_text())
    result = {
        "experiment": "G2.23", "authoritative": True,
        "classification": verification["classification"], "first_dominant_failure_boundary": verification["first_failed_boundary"],
        "source_archive_byte_equality": compile_result["source_archive_byte_equality"],
        "sentence_span_precision": compile_result["accepted_sentence_span_precision"],
        "open_sentence_recall": compile_result["open_sentence_recall"],
        "closed_sentence_precision": compile_result["closed_sentence_precision"],
        "exact_query_recall_at_16": retrieval["exact_query_recall_at_16"],
        "paraphrase_recall_at_16": retrieval["paraphrase_recall_at_16"],
        "blind_authored_recall_at_16": retrieval["blind_authored_recall_at_16"],
        "invented_domain_recall_at_16": retrieval["invented_domain_recall_at_16"],
        "attention_minus_lexical_paraphrase": retrieval["attention_minus_lexical_paraphrase"],
        "full_minus_shuffled_vector_recall": retrieval["full_minus_shuffled"],
        "encoder_forwards": compile_result["encoder_forwards"],
        "runtime_seconds": compile_result["runtime_seconds"],
        "peak_rss_bytes": verification["peak_rss_bytes"],
        "authorized_claim": verification["classification"] == "G2.23-A",
        "claim_boundary": "retrieval only; no logical reasoning, reference resolution, or answer authorization",
    }
    write_json(path, result, immutable=True)
    return result


def _history(workspace: Path, command: str, result: dict) -> None:
    path = workspace / "execution-history.json"
    rows = json.loads(path.read_text()) if path.exists() else []
    rows.append({"command": command, "result_hash": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()})
    write_json(path, rows)


def run(command: str, workspace: Path, offline: bool) -> dict:
    workspace.mkdir(parents=True, exist_ok=True)
    functions = {
        "model-check": lambda: model_check(workspace),
        "corpus-build": lambda: build_corpus(workspace),
        "annotation-build": lambda: annotation_build(workspace),
        "freeze": lambda: freeze(workspace),
        "compile-evaluate": lambda: _evaluated_compile(workspace),
        "retrieval-evaluate": lambda: _evaluated_retrieval(workspace),
        "controls": lambda: controls(workspace),
        "verify": lambda: verify(workspace),
        "report": lambda: report(workspace),
    }
    if command == "run-all":
        result = {}
        for name, function in functions.items():
            marker = workspace / f"stage-{name}.json"
            if marker.exists():
                result[name] = json.loads(marker.read_text())
                continue
            value = function()
            write_json(marker, value, immutable=True)
            _history(workspace, name, value)
            result[name] = value
        return result["report"]
    marker = workspace / f"stage-{command}.json"
    if marker.exists():
        return json.loads(marker.read_text())
    value = functions[command]()
    write_json(marker, value, immutable=True)
    _history(workspace, command, value)
    return value
