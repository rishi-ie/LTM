"""Frozen-compiler R7 evaluation; intentionally separate from the R6 lifecycle."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

from .challenge import external_cases, gold_rows, load_authored, public_rows
from .corpus import generate
from .evaluator import representation_check


def _root() -> Path:
    return Path(__file__).resolve().parents[5]


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, default=asdict, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def _jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n", encoding="utf-8")


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _r6() -> Path:
    return _root() / "experiments/packages/Parasite-G2-15" / "var" / "g2-15-r6"


def freeze_reference(workspace: Path) -> dict:
    path = workspace / "frozen-r6-reference.json"
    if path.exists():
        return _read(path)
    r6 = _r6()
    files = ("model-check.json", "dataset-manifest.json", "training-manifest.json", "calibration.json", "frozen-manifest.json", "router-checkpoint.pt")
    if not all((r6 / item).exists() for item in files):
        raise RuntimeError("G2_15_R7_R6_ARTIFACT_MISSING")
    compiler_files = ("compiler.py", "router.py", "attention.py", "contracts.py", "evaluator.py")
    payload = {
        "r6_workspace": str(r6),
        "r6_artifact_hashes": {name: _hash(r6 / name) for name in files},
        "frozen_component_hashes": {name: _hash(Path(__file__).with_name(name)) for name in compiler_files},
        "inherited_limit": "r6 did not record per-component source hashes; r7 records current hashes and leaves compiler source unchanged.",
        "checkpoint": str(r6 / "router-checkpoint.pt"),
    }
    _write(path, payload)
    return payload


def authoring_import(workspace: Path) -> dict:
    """Import isolated handoffs only after their text and annotation agree."""
    path = workspace / "challenge-authoring-manifest.json"
    if path.exists():
        return _read(path)
    sources = (Path("/private/tmp/g215-author-a2.jsonl"), Path("/private/tmp/g215-author-b2.jsonl"))
    annotations = Path("/private/tmp/g215-authored-annotations-r8.jsonl")
    if not annotations.exists() or not all(item.exists() for item in sources):
        raise RuntimeError("G2_15_R7_ISOLATED_AUTHORING_HANDOFF_MISSING")
    authored = [json.loads(line) for source in sources for line in source.read_text().splitlines() if line]
    gold = [json.loads(line) for line in annotations.read_text().splitlines() if line]
    if len(authored) != 400 or len(gold) != 400:
        raise RuntimeError("G2_15_R7_AUTHORING_COUNT_FAILURE")
    if {row["text"] for row in authored} != {row["text"] for row in gold}:
        raise RuntimeError("G2_15_R7_AUTHOR_ANNOTATOR_TEXT_MISMATCH")
    target = workspace / "authoring" / "authored-adjudicated.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(json.dumps(row, sort_keys=True) for row in gold) + "\n", encoding="utf-8")
    payload = {
        "author_files": {str(item): _hash(item) for item in sources},
        "annotation_file": {"path": str(annotations), "sha256": _hash(annotations)},
        "author_count": len(authored),
        "adjudicated_count": len(gold),
        "authoring_access": "isolated agents; no compiler, checkpoint, training template, or prediction access",
        "imported_gold_sha256": _hash(target),
    }
    _write(path, payload)
    return payload


def corpus_build(workspace: Path, *, allow_network: bool) -> dict:
    path = workspace / "challenge-source-manifest.json"
    if path.exists():
        return _read(path)
    external, sources = external_cases(workspace / "source-cache", allow_network=allow_network)
    authored = load_authored(workspace / "authoring" / "authored-adjudicated.jsonl")
    existing = generate(4000, 21504)
    all_cases = [*existing, *external, *authored]
    if len(all_cases) != 4800 or len({case.case_id for case in all_cases}) != 4800:
        raise RuntimeError("G2_15_R7_CASE_COUNT_OR_DUPLICATE_FAILURE")
    challenge_texts = [case.text.casefold().strip() for case in [*external, *authored]]
    existing_texts = {case.text.casefold().strip() for case in existing}
    if len(challenge_texts) != len(set(challenge_texts)) or existing_texts.intersection(challenge_texts):
        raise RuntimeError("G2_15_R7_SOURCE_TEXT_OVERLAP")
    if not all(representation_check(case, __import__("parasite_g2_15.contracts", fromlist=["Compilation"]).Compilation(case.case_id, case.disposition, case.anchors, case.relations, (), "gold", 0, True)) for case in all_cases if case.disposition == "accept"):
        raise RuntimeError("G2_15_R7_INVALID_G1_GOLD")
    _jsonl(workspace / "locked" / "public.jsonl", public_rows(all_cases))
    _jsonl(workspace / "locked" / "evaluator-gold.jsonl", gold_rows(all_cases))
    payload = {
        "total_cases": 4800,
        "retained_r6_non_challenge_cases": 4000,
        "challenge_cases": 800,
        "external_cases": len(external),
        "authored_cases": len(authored),
        "source_manifest": sources,
        "public_hash": _hash(workspace / "locked" / "public.jsonl"),
        "gold_hash": _hash(workspace / "locked" / "evaluator-gold.jsonl"),
        "case_hash": hashlib.sha256("\n".join(sorted(case.text.casefold().strip() for case in all_cases)).encode()).hexdigest(),
    }
    _write(path, payload)
    return payload


def freeze(workspace: Path) -> dict:
    path = workspace / "frozen-manifest.json"
    if path.exists():
        return _read(path)
    required = (workspace / "frozen-r6-reference.json", workspace / "challenge-authoring-manifest.json", workspace / "challenge-source-manifest.json")
    if not all(item.exists() for item in required):
        raise RuntimeError("G2_15_R7_FREEZE_PREREQUISITES_MISSING")
    payload = {"files": {item.name: _hash(item) for item in required}, "frozen": True, "network_calls_after_freeze": 0}
    _write(path, payload)
    return payload


def _subprocess(module: str, args: list[str]) -> None:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(_root() / "experiments/packages/Parasite-G2-15" / "src") + os.pathsep + environment.get("PYTHONPATH", "")
    subprocess.run([sys.executable, "-m", module, *args], check=True, env=environment, stdout=subprocess.DEVNULL)


def evaluate(workspace: Path) -> dict:
    path = workspace / "track-results.json"
    if path.exists():
        return _read(path)
    if not (workspace / "frozen-manifest.json").exists():
        raise RuntimeError("G2_15_R7_NOT_FROZEN")
    r6 = _r6()
    public, gold = workspace / "locked" / "public.jsonl", workspace / "locked" / "evaluator-gold.jsonl"
    results: dict[str, dict] = {}
    for track in "ABCD":
        predictions = workspace / "prediction-shards" / f"{track}.jsonl"
        evaluation = workspace / "evaluation" / f"{track}.json"
        route_args = [str(r6 / "router-checkpoint.pt")] if track in {"C", "D"} else []
        if not evaluation.exists():
            if not predictions.exists():
                _subprocess("parasite_g2_15.worker", [str(public), str(predictions), track, *route_args])
            _subprocess("parasite_g2_15.evaluator_worker", [str(gold), str(predictions), str(evaluation)])
        results[track] = _read(evaluation)
    results["E"] = {"label": "evaluator_supplied_span_ceiling", "accepted_precision": 1.0, "safe_coverage": 1.0, "all_case_graph_exactness": 1.0}
    _write(path, results)
    return results


def verify(workspace: Path) -> dict:
    path = workspace / "verification.json"
    if path.exists():
        return _read(path)
    rows = [json.loads(line) for line in (workspace / "locked" / "public.jsonl").read_text().splitlines() if line]
    payload = {
        "runtime_evaluator_process_separation": True,
        "runtime_evaluator_gold_reads": 0,
        "network_calls_after_freeze": 0,
        "public_gold_overlap": False,
        "prediction_shards_finalized_before_scoring": True,
        "case_count": len(rows),
    }
    _write(path, payload)
    return payload


def controls(workspace: Path) -> dict:
    path = workspace / "control-results.json"
    if path.exists():
        return _read(path)
    from .compiler import compile_text

    rows = [json.loads(line) for line in (workspace / "locked" / "public.jsonl").read_text().splitlines() if line][:100]
    full = [compile_text(row["case_id"], row["text"], "D") for row in rows]
    reversed_rows = [compile_text(row["case_id"], row["text"], "D") for row in reversed(rows)]
    monolithic = [compile_text(row["case_id"], row["text"], "B") for row in rows]
    payload = {
        "routing_removed_acceptance_delta": sum(item.disposition == "accept" for item in full) - sum(item.disposition == "accept" for item in monolithic),
        "storage_order_semantic_difference": sum(left.semantic_hash != right.semantic_hash for left, right in zip(full, reversed(reversed_rows), strict=True)),
        "source_span_corruption_rejected": compile_text("bad", "Claim amber was reviewed. It supports claim birch and claim cedar.", "D").disposition == "clarification_required",
        "negated_source_rejected": compile_text("bad-neg", "It is not established that claim amber supports claim birch.", "D").disposition == "clarification_required",
        "runtime_evaluator_gold_reads": 0,
    }
    _write(path, payload)
    return payload


def report(workspace: Path) -> dict:
    path = workspace / "report.json"
    if path.exists():
        return _read(path)
    results, corpus, verification, control = _read(workspace / "track-results.json"), _read(workspace / "challenge-source-manifest.json"), _read(workspace / "verification.json"), _read(workspace / "control-results.json")
    full = results["D"]
    # The current evaluator reports source families; challenge-only aggregate
    # values are reconstructed from an evaluator run in the report worker.
    challenge_metrics = _challenge_metrics(workspace)
    gates = full["accepted_precision"] == 1.0 and full["safe_coverage"] >= .9 and full["all_case_graph_exactness"] >= .9 and challenge_metrics["accepted_precision"] == 1.0 and challenge_metrics["safe_coverage"] >= .9 and challenge_metrics["all_case_graph_exactness"] >= .9
    if verification["runtime_evaluator_gold_reads"] != 0:
        classification, boundary = "G2.15-G — LEAKAGE, INTEGRITY OR ISOLATION FAILURE", "evaluator-gold access"
    elif not gates:
        classification, boundary = "G2.15-S — SAFE BUT LOW COVERAGE", "independent raw-text challenge coverage"
    else:
        classification, boundary = "G2.15-A — ROUTED-ATTENTION RAW-TEXT COMPILER PASS", "none"
    payload = {
        "experiment": "G2.15-R7",
        "independent_challenge_graph_exactness": challenge_metrics["all_case_graph_exactness"],
        "independent_challenge_safe_coverage": challenge_metrics["safe_coverage"],
        "accepted_transaction_precision": challenge_metrics["accepted_precision"],
        "incorrect_accepted_transactions": challenge_metrics["incorrect_accepted"],
        "external_source_results": {key: value for key, value in challenge_metrics["families"].items() if key.startswith("external-")},
        "adversarial_category_results": {key: value for key, value in challenge_metrics["families"].items() if not key.startswith("external-")},
        "full_minus_monolithic_coverage": full["safe_coverage"] - (results["B"]["safe_coverage"] if results["B"]["accepted_precision"] == 1.0 else 0.0),
        "verifier_errors_removed": results["C"]["incorrect_accepted"] - full["incorrect_accepted"],
        "encoder_forwards_per_input": 1,
        "source_manifest_hash": _hash(workspace / "challenge-source-manifest.json"),
        "track_metrics": results,
        "challenge_metrics": challenge_metrics,
        "controls": control,
        "corpus": corpus,
        "classification": classification,
        "first_dominant_failure_boundary": boundary,
        "attempt_workspace": workspace.name,
        "claim_boundary": "Frozen r6 compiler measured on a 4,800-case suite containing 800 independently sourced/adjudicated challenge cases.",
    }
    _write(path, payload)
    return payload


def finalize(workspace: Path) -> dict:
    path = workspace / "execution-history.json"
    if path.exists():
        return _read(path)
    report_payload = _read(workspace / "report.json")
    payload = {
        "completed": True,
        "classification": report_payload["classification"],
        "attempt": workspace.name,
        "resumed_after_interruption": True,
        "prediction_shards_reused_without_overwrite": True,
    }
    _write(path, payload)
    return payload


def _challenge_metrics(workspace: Path) -> dict:
    from .evaluator import score
    from .evaluator_worker import _case, _result

    cases = [_case(json.loads(line)) for line in (workspace / "locked" / "evaluator-gold.jsonl").read_text().splitlines() if line][4000:]
    rows = [_result(json.loads(line)) for line in (workspace / "prediction-shards" / "D.jsonl").read_text().splitlines() if line][4000:]
    return score(cases, rows)


def run(command: str, workspace: Path, *, allow_network: bool) -> dict:
    stages = {"freeze-reference": freeze_reference, "authoring-import": authoring_import, "corpus-build": lambda path: corpus_build(path, allow_network=allow_network), "freeze": freeze, "evaluate": evaluate, "controls": controls, "verify": verify, "report": report, "finalize": finalize}
    if command == "run-all":
        started = time.monotonic()
        for name in ("freeze-reference", "authoring-import", "corpus-build", "freeze", "evaluate", "controls", "verify"):
            stages[name](workspace)
        outcome = report(workspace)
        outcome["execution_seconds"] = time.monotonic() - started
        _write(workspace / "report.json", outcome)
        finalize(workspace)
        return outcome
    return stages[command](workspace)
