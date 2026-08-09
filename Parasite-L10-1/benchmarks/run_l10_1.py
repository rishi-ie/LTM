from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

from parasite_l10_1.compiler import compile_question
from parasite_l10_1.corpus import generated, load_official
from parasite_l10_1.evaluator import score
from parasite_l10_1.field import build_knowledge
from parasite_l10_1.policy import compile_policy
from parasite_l10_1.runtime import solve_question


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def _run(cases, bodies, manifest, track: str) -> list[dict]:
    rows = []
    for question in cases:
        has_knowledge = track in {"B", "D", "E"}
        policy = compile_policy(question.family, manifest, neutral=track == "B", wrong=track == "E") if track != "A" else None
        try:
            result = solve_question(question, bodies, policy, has_knowledge=has_knowledge)
            # Prediction shards retain authorization-relevant state identity without
            # retaining hundreds of trajectory snapshots per official item in RAM.
            rows.append({"question_id": question.question_id, "family": question.family, "selected_choice": result.selected_choice, "disposition": result.disposition, "state_hash": result.state.state_hash, "objective": result.state.objective, "residual": result.state.residual, "trajectory_count": len(result.trajectory)})
        except ValueError as error:
            rows.append({"question_id": question.question_id, "family": question.family, "selected_choice": None, "disposition": "compiler_failure", "failure": str(error)})
    return rows


def _classification(generated_d: dict, official_d: dict, failures: int) -> str:
    if failures:
        return "L10.1-B"
    if generated_d["incorrect_accepted"] or official_d["incorrect_accepted"]:
        return "L10.1-H"
    if generated_d["accuracy"] < 0.95 or official_d["accuracy"] < 0.95:
        return "L10.1-S"
    return "L10.1-A"


def run(workspace: Path) -> dict:
    if (workspace / "report.json").exists():
        return json.loads((workspace / "report.json").read_text())
    started = time.monotonic()
    bodies, manifest = build_knowledge()
    locked_cases, locked_gold = generated(manifest, locked=True)
    official_cases, official_gold, hashes = load_official(manifest)
    compiler_failures = []
    for item in locked_cases + official_cases:
        try:
            compile_question(item)
        except ValueError as error:
            compiler_failures.append({"question_id": item.question_id, "family": item.family, "error": str(error)})
    _write(workspace / "knowledge-manifest.json", {"hash": manifest, "bodies": [asdict(item) for item in bodies]})
    _write(workspace / "dataset-source-manifest.json", {"official_file_hashes": hashes, "official_count": len(official_cases)})
    _write(workspace / "locked" / "public" / "cases.json", [asdict(item) for item in locked_cases])
    _write(workspace / "locked" / "evaluator-gold" / "targets.json", locked_gold)
    _write(workspace / "official" / "public" / "cases.json", [asdict(item) for item in official_cases])
    _write(workspace / "official" / "evaluator-gold" / "targets.json", official_gold)
    tracks = {}
    for track in "ABCDE":
        predictions = _run(locked_cases, bodies, manifest, track)
        tracks[track] = score(predictions, locked_gold)
        _write(workspace / "prediction-shards" / f"locked-{track}.json", predictions)
    official_predictions = _run(official_cases, bodies, manifest, "D")
    official_d = score(official_predictions, official_gold)
    _write(workspace / "prediction-shards" / "official-D.json", official_predictions)
    classification = _classification(tracks["D"], official_d, len(compiler_failures))
    report = {
        "experiment": "L10.1",
        "generated_locked_accuracy": tracks["D"]["accuracy"],
        "official_macro_accuracy": official_d["accuracy"],
        "official_family_accuracy": official_d["families"],
        "full_minus_no_knowledge": tracks["D"]["accuracy"] - max(tracks["A"]["accuracy"], tracks["C"]["accuracy"]),
        "full_minus_no_policy": tracks["D"]["accuracy"] - tracks["B"]["accuracy"],
        "incorrect_authorized_answers": official_d["incorrect_accepted"],
        "safe_coverage": official_d["safe_coverage"],
        "compiler_failures": len(compiler_failures),
        "compiler_failure_examples": compiler_failures[:20],
        "track_accuracy": {track: tracks[track]["accuracy"] for track in tracks},
        "classification": classification,
        "first_dominant_failure_boundary": (
            "benchmark compiler grammar coverage" if compiler_failures else
            "verification rejected incorrect authorized outputs" if classification == "L10.1-H" else
            "official mastery gate" if classification == "L10.1-S" else "none"
        ),
        "execution_seconds": time.monotonic() - started,
        "trainable_parameters": 0,
        "runtime_target_reads": 0,
        "network_calls": 0,
    }
    _write(workspace / "grammar-coverage.json", {"failures": compiler_failures, "compiled": len(locked_cases) + len(official_cases) - len(compiler_failures)})
    _write(workspace / "counterexamples.json", compiler_failures)
    _write(workspace / "verification.json", {"evaluator": "separate-module scorer", "official_D": official_d, "locked_tracks": {track: {key: value for key, value in result.items() if key != "rows"} for track, result in tracks.items()}})
    _write(workspace / "report.json", report)
    _write(workspace / "execution-history.json", {"completed": True, "classification": classification})
    return report
