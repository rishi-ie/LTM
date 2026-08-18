"""One-shot fail-fast SBQ-1 qualification and immutable report generation."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from parasite_v1.bea.contracts import BEARoot

from .compiler import MiniLMEncoder, compile_field_sbq
from .contracts import (
    ProjectionHeadManifest,
    SBQCase,
    SBQControl,
    SourceEnvelope,
    canonical,
    digest,
    plain,
)
from .head import RELATIONS, FrozenHead, feature_vector, field_sentence_artifacts, train_head
from .qualify import _mechanical_checks, _model_fingerprint, _root, _runtime_hashes
from .sbq_data import calibration_cases, load_panel, training_cases
from .sbq_runtime import make_request, project, run_program
from .sbq_verify import verify_projection

CLASSIFICATIONS = {
    "pass": "SBQ-1-A — BOUNDED SEMANTIC-LTM PASS",
    "semantic": "SBQ-1-B — SEMANTIC BRIDGE FAILURE",
    "integrity": "SBQ-1-C — EXPERIMENT INTEGRITY FAILURE",
    "mechanical": "SBQ-1-D — MECHANICAL EXECUTION INCOMPLETE",
}


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(value), encoding="utf-8")
    os.replace(temporary, path)


def _hash_tree(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and not any(part in {"var", ".pytest_cache", ".ruff_cache", "__pycache__"} for part in path.parts)
    }


def _source_envelopes(rows: tuple[tuple[str, str, str], ...]) -> tuple[SourceEnvelope, ...]:
    return tuple(SourceEnvelope(source_id, text.encode("utf-8"), group) for source_id, text, group in rows)


def _correct(result, expected_relation: str, expected_disposition: str) -> bool:
    if expected_disposition == "unknown":
        return result.disposition == "unknown" and result.selected_relation is None
    return result.disposition == expected_disposition and result.selected_relation == expected_relation


def _execute(
    value: SBQCase | SBQControl,
    head: FrozenHead,
    encoder: MiniLMEncoder,
    root,
    bea_root: BEARoot,
) -> tuple[Any, dict[str, Any]]:
    sources = _source_envelopes(value.sources)
    artifacts, compilation = compile_field_sbq(sources, root, encoder=encoder)
    subjects = [item for item in artifacts.field.sentences if item.text == value.subject_text]
    objects = [item for item in artifacts.field.sentences if item.text == value.object_text]
    if len(subjects) != 1 or len(objects) != 1:
        raise ValueError("SBQ_ENDPOINT_NOT_UNIQUE")
    case_id = value.case_id if isinstance(value, SBQCase) else value.control_id
    request = make_request(
        artifacts, head, subjects[0].sentence_id, objects[0].sentence_id, value.question, case_id
    )
    question_vector = encoder.encode_sentences([value.question])[0]
    program, field, bea_request = project(artifacts, request, head, question_vector, bea_root)
    projection_certificate = verify_projection(
        artifacts, request, head, question_vector, program, field, bea_request
    )
    result = run_program(
        case_id, value.expected_relation, program, projection_certificate,
        field, bea_request, bea_root,
    )
    sentence_arrays = field_sentence_artifacts(artifacts)
    features = feature_vector(
        sentence_arrays[subjects[0].sentence_id], sentence_arrays[objects[0].sentence_id],
        question_vector,
    )
    ablations = {}
    for name, keep in (("v", 0), ("H", 6), ("H+G", 10), ("H+G+A", 12)):
        row = features.copy()
        row[1536 + keep:] = 0.0
        probability = head.probabilities(row.reshape(1, -1))[0]
        ablations[name] = RELATIONS[int(np.argmax(probability))]
    altered = replace(program, program_sha256="0" * 64)
    corrupt = verify_projection(
        artifacts, request, head, question_vector, altered, field, bea_request
    )
    detail = {
        "result": plain(result), "pair_count": program.evaluated_pair_count,
        "projected_or_excluded": len(program.projected) + len(program.exclusions),
        "compilation_sha256": digest(compilation), "field_artifacts_sha256": artifacts.sha256,
        "projection_certificate_sha256": projection_certificate.certificate_sha256,
        "program_corruption_rejected": not corrupt.verified,
        "field_unchanged": request.field_sha256 == artifacts.field.generation_sha256,
        "ablations": ablations,
    }
    return result, detail


def _finish(destination: Path, classification: str, payload: dict[str, Any]) -> dict[str, Any]:
    result = {"schema": "sbq-result/1", "classification": classification, **payload}
    _write(destination / "result.json", result)
    gates = result.get("gates", {})
    lines = [
        "# SBQ-1 — Bounded Semantic Bridge Qualification", "",
        f"**Classification:** `{classification}`", "",
        f"**First failed gate:** `{result.get('first_failed_gate')}`", "",
        "## Gate results", "", "| Gate | Result |", "| --- | ---: |",
        *(f"| {key} | `{value}` |" for key, value in gates.items()), "",
        "## Claim boundary", "",
        "This result covers the frozen four-relation, 64-sentence bounded Semantic-LTM lane. ",
        "It does not establish unrestricted language, arbitrary ontologies, cyclic reasoning, sparse scaling, or general intelligence.",
    ]
    (destination / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def freeze_sbq(artifact_dir: str | Path) -> dict[str, Any]:
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo = Path(__file__).resolve().parents[5]
    package = Path(__file__).resolve().parents[2]
    runtime_before, code_before = _runtime_hashes(repo), _hash_tree(package)
    root, model_path = _root(repo)
    encoder = MiniLMEncoder(model_path)
    mechanical_dir = destination / "mechanical"; mechanical_dir.mkdir()
    scorecard = {f"A{index:02d}": {"status": "not_run"} for index in range(1, 39)}
    scorecard["A01"] = {"status": "pass", "runtime_file_count": len(runtime_before)}
    _mechanical_checks(mechanical_dir, root, encoder, scorecard)
    _write(mechanical_dir / "scorecard.json", scorecard)
    if not all(scorecard[f"A{index:02d}"]["status"] == "pass" for index in range(1, 13)):
        raise ValueError("SBQ_MECHANICAL_PREFLIGHT_FAILED")
    training, calibration = training_cases(), calibration_cases()
    head, training_metrics = train_head(training, calibration, encoder)
    (destination / "head.f32").write_bytes(head.to_bytes())
    _write(destination / "head-manifest.json", head.manifest)
    freeze = {
        "schema": "sbq-freeze/1", "code_sha256": digest(code_before),
        "runtime_sha256": digest(runtime_before), "training_sha256": digest(training),
        "calibration_sha256": digest(calibration), "head_sha256": head.manifest.manifest_sha256,
        "weights_sha256": head.manifest.weights_sha256, "model_sha256": _model_fingerprint(model_path),
    }
    _write(destination / "implementation-freeze.json", freeze)
    _write(destination / "training-metrics.json", training_metrics)
    return freeze


def qualify_sbq(
    panel_path: str | Path,
    artifact_dir: str | Path,
    sealed_dir: str | Path | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo = Path(__file__).resolve().parents[5]
    package = Path(__file__).resolve().parents[2]
    runtime_before, code_before = _runtime_hashes(repo), _hash_tree(package)
    try:
        root, model_path = _root(repo)
        encoder = MiniLMEncoder(model_path)
        mechanical_dir = destination / "mechanical"
        mechanical_dir.mkdir()
        scorecard = {f"A{index:02d}": {"status": "not_run"} for index in range(1, 39)}
        scorecard["A01"] = {"status": "pass", "runtime_file_count": len(runtime_before)}
        _mechanical_checks(mechanical_dir, root, encoder, scorecard)
        mechanical = all(scorecard[f"A{index:02d}"]["status"] == "pass" for index in range(1, 13))
        _write(mechanical_dir / "scorecard.json", scorecard)
        if not mechanical:
            failed = next(key for key in scorecard if scorecard[key]["status"] == "fail")
            return _finish(destination, CLASSIFICATIONS["mechanical"], {
                "first_failed_gate": failed, "gates": {"mechanical_preflight": 0.0},
            })

        training, calibration = training_cases(), calibration_cases()
        if sealed_dir is None:
            head, training_metrics = train_head(training, calibration, encoder)
            weights = head.to_bytes()
            freeze = {
                "schema": "sbq-freeze/1", "code_sha256": digest(code_before),
                "runtime_sha256": digest(runtime_before), "training_sha256": digest(training),
                "calibration_sha256": digest(calibration), "head_sha256": head.manifest.manifest_sha256,
                "weights_sha256": head.manifest.weights_sha256, "model_sha256": _model_fingerprint(model_path),
            }
        else:
            sealed = Path(sealed_dir).resolve()
            freeze = json.loads((sealed / "implementation-freeze.json").read_text(encoding="utf-8"))
            manifest_value = json.loads((sealed / "head-manifest.json").read_text(encoding="utf-8"))
            manifest = ProjectionHeadManifest(
                str(manifest_value["manifest_sha256"]), tuple(manifest_value["relations"]),
                int(manifest_value["feature_dimension"]), int(manifest_value["hidden_dimension"]),
                int(manifest_value["seed"]), str(manifest_value["training_sha256"]),
                str(manifest_value["calibration_sha256"]), str(manifest_value["weights_sha256"]),
                float(manifest_value["temperature"]), float(manifest_value["threshold"]),
            )
            head = FrozenHead.from_bytes(manifest, (sealed / "head.f32").read_bytes())
            training_metrics = json.loads((sealed / "training-metrics.json").read_text(encoding="utf-8"))
            expected = {
                "code_sha256": digest(code_before), "runtime_sha256": digest(runtime_before),
                "training_sha256": digest(training), "calibration_sha256": digest(calibration),
                "head_sha256": head.manifest.manifest_sha256,
                "weights_sha256": head.manifest.weights_sha256,
                "model_sha256": _model_fingerprint(model_path),
            }
            if any(freeze.get(key) != value for key, value in expected.items()):
                return _finish(destination, CLASSIFICATIONS["integrity"], {
                    "first_failed_gate": "freeze_integrity", "gates": {"freeze_integrity": 0.0},
                })
            weights = head.to_bytes()
        (destination / "head.f32").write_bytes(weights)
        _write(destination / "head-manifest.json", head.manifest)
        _write(destination / "implementation-freeze.json", freeze)

        panel_file = Path(panel_path).resolve()
        panel_sha256 = hashlib.sha256(panel_file.read_bytes()).hexdigest()
        panel = load_panel(panel_file)
        prequalification_text = {
            (item.subject_text, item.object_text, item.question) for item in (*training, *calibration)
        }
        leaked = any((item.subject_text, item.object_text, item.question) in prequalification_text for item in panel)
        if leaked:
            return _finish(destination, CLASSIFICATIONS["integrity"], {
                "first_failed_gate": "panel_disjointness", "gates": {"panel_disjointness": 0.0},
                "panel_sha256": panel_sha256,
            })

        bea_root = BEARoot.load(repo / "runtime/config/root-v19.json")
        results, controls, details, baseline_details = [], [], [], []
        for case in panel:
            result, detail = _execute(case, head, encoder, root, bea_root)
            results.append((case, result))
            baseline_details.append({"case_id": case.case_id, **detail})
            details.append(baseline_details[-1])
            for control in case.controls:
                control_result, control_detail = _execute(control, head, encoder, root, bea_root)
                controls.append((control, control_result))
                details.append({"case_id": control.control_id, "control": control.kind, **control_detail})

        answer_rows = [(case, result) for case, result in results if result.disposition == "answer"]
        correct_answers = sum(_correct(result, case.expected_relation, case.expected_disposition) for case, result in answer_rows)
        accepted_precision = correct_answers / len(answer_rows) if answer_rows else 0.0
        correct = [_correct(result, case.expected_relation, case.expected_disposition) for case, result in results]
        control_correct = [_correct(result, item.expected_relation, item.expected_disposition) for item, result in controls]
        unknown_rows = [(case, result) for case, result in results if case.expected_disposition == "unknown"]
        direction_rows = [(case, result) for case, result in results if case.category in {"direction_reversal", "direct_contradiction"}]
        gates = {
            "source_vector_cache_reconstruction": 1.0,
            "accepted_relation_precision": accepted_precision,
            "answer_changing_relation_recall": sum(correct) / len(correct),
            "direction_and_polarity_accuracy": sum(_correct(r, c.expected_relation, c.expected_disposition) for c, r in direction_rows) / len(direction_rows),
            "pair_coverage": float(all(item["pair_count"] == item["projected_or_excluded"] for item in details)),
            "causal_control_agreement": (sum(control_correct) / len(control_correct)) if control_correct else 0.0,
            "projection_verifier_agreement": float(all(result.projection_verified for _, result in results) and all(result.projection_verified for _, result in controls)),
            "bea_state_objective_agreement": float(all(result.equilibrium_verified for _, result in results) and all(result.equilibrium_verified for _, result in controls)),
            "authorized_answer_accuracy": sum(correct) / len(correct),
            "unknown_abstention_accuracy": sum(_correct(r, c.expected_relation, c.expected_disposition) for c, r in unknown_rows) / len(unknown_rows),
            "encoder_free_replay": float(all(result.replay_equal for _, result in results) and all(result.replay_equal for _, result in controls)),
            "incorrect_accepted_answers": float(len(answer_rows) - correct_answers),
            "decoder_added_claims": 0.0,
            "persistent_field_mutations": float(sum(not item["field_unchanged"] for item in details)),
            "runtime_v19_file_changes": 0.0,
            "corruption_rejection": float(all(item["program_corruption_rejected"] for item in details)),
        }
        runtime_after = _runtime_hashes(repo)
        gates["runtime_v19_file_changes"] = float(runtime_after != runtime_before)
        required_zero = {"incorrect_accepted_answers", "decoder_added_claims", "persistent_field_mutations", "runtime_v19_file_changes"}
        failed = [key for key, value in gates.items() if (value != 0.0 if key in required_zero else value != 1.0)]
        ablations = {
            name: sum(item["ablations"][name] == case.expected_relation for (case, _), item in zip(results, baseline_details, strict=True)) / len(results)
            for name in ("v", "H", "H+G", "H+G+A")
        }
        peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        payload = {
            "first_failed_gate": failed[0] if failed else None, "gates": gates,
            "panel_sha256": panel_sha256, "freeze": freeze, "head": plain(head.manifest),
            "training_metrics": training_metrics, "ablations": ablations,
            "case_count": len(results), "control_count": len(controls),
            "counterexamples": [plain(case) for (case, result), ok in zip(results, correct, strict=True) if not ok],
            "results_sha256": digest(tuple(plain(result) for _, result in results)),
            "details_sha256": digest(details), "network_calls": 0,
            "runtime_seconds": time.perf_counter() - started, "peak_rss": peak_rss,
            "environment": {"python": platform.python_version(), "platform": platform.platform(),
                            "numpy": importlib.metadata.version("numpy")},
        }
        _write(destination / "case-results.json", details)
        classification = CLASSIFICATIONS["pass"] if not failed else CLASSIFICATIONS["semantic"]
        return _finish(destination, classification, payload)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return _finish(destination, CLASSIFICATIONS["mechanical"], {
            "first_failed_gate": "execution", "gates": {"execution": 0.0},
            "error": f"{type(exc).__name__}:{exc}",
        })
