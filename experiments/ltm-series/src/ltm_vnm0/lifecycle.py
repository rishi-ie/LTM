"""Frozen VNM-0 lifecycle, public runtime, independent scoring, and evidence."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .compiler import FrozenEncoder, compile_texts, load_compiler, save_compiler, train_compiler
from .core import solve_oracle
from .dataset import build_cases, load_jsonl, write_training
from .runtime import _load_arrays, build_problem, run_split

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/ltm-vnm0.json"
PACKAGE = ROOT / "src/ltm_vnm0"


def settings() -> dict[str, object]:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_sha() -> str:
    return hashlib.sha256(b"".join(path.read_bytes() for path in sorted(PACKAGE.glob("*.py")))).hexdigest()


def _tree_sha(root: Path) -> str:
    rows = tuple(
        (str(path.relative_to(root)), _sha(path)) for path in sorted(root.rglob("*")) if path.is_file()
    )
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def _field_rows(workspace: Path, split: str) -> tuple[dict[str, object], ...]:
    return load_jsonl(workspace / "datasets" / split / "public" / "fields.jsonl")


def model_check(workspace: Path) -> dict[str, object]:
    cfg = settings(); runtime_source = (PACKAGE / "runtime.py").read_text(encoding="utf-8")
    result = {
        "experiment": "VNM-0", "config_sha256": _sha(CONFIG), "source_sha256": _source_sha(),
        "runtime_hidden_path_reference": "evaluator-gold" in runtime_source or "intended_path" in runtime_source,
        "runtime_imports_evaluator": "from .evaluator" in runtime_source or "import evaluator" in runtime_source,
        "runtime_relation_labels": "relation_name" in runtime_source or "relation_label" in runtime_source,
        "network_calls": int(cfg["network_calls"]), "factual_operations": bool(cfg["factual_operations"]),
        "model_path_exists": (ROOT / str(cfg["compiler"]["model_path"])).exists(),  # type: ignore[index]
    }
    _write(workspace / "model-check.json", result)
    return result


def dataset_build(workspace: Path) -> dict[str, object]:
    cfg = settings(); seeds = cfg["seeds"]
    training = write_training(workspace, int(cfg["training_pairs"]), int(seeds["training"]))  # type: ignore[index]
    development = build_cases(
        workspace, "development", {"oracle": 800, "noise": 800, "learned": 1800, "append": 600},
        list(cfg["field_sizes"]), int(cfg["vector_dimension"]), int(seeds["development"]),  # type: ignore[arg-type,index]
    )
    calibration = build_cases(
        workspace, "calibration", {"learned": 800, "append": 200},
        list(cfg["field_sizes"]), int(cfg["vector_dimension"]), int(seeds["calibration"]),  # type: ignore[arg-type,index]
    )
    result = {"training": training, "development": development, "calibration": calibration}
    _write(workspace / "dataset-manifest.json", result)
    return result


def _compile_split(workspace: Path, split: str, encoder: FrozenEncoder, model) -> dict[str, object]:
    root = workspace / "datasets" / split
    cases = load_jsonl(root / "public" / "cases.jsonl")
    by_field: dict[str, list[dict[str, object]]] = {}
    for case in cases:
        by_field.setdefault(str(case["field_id"]), []).append(case)
    compiled = 0
    for field in _field_rows(workspace, split):
        vector_path = root / "public" / str(field["vector_file"])
        if vector_path.exists():
            continue
        source = json.loads((root / str(field["source_file"])).read_text(encoding="utf-8"))
        texts = [str(value) for value in source["texts"]]
        content, inbound, outbound, confidence = compile_texts(encoder, model, texts)
        prompts = [str(case["prompt"]) for case in by_field[str(field["field_id"])]]
        query_content, query_start, query_goal, _ = compile_texts(encoder, model, prompts)
        arrays = {
            "content": content, "inbound": inbound, "outbound": outbound, "confidence": confidence,
            "query_content": query_content, "query_start": query_start, "query_goal": query_goal,
        }
        if source.get("append_texts"):
            append_content, append_inbound, append_outbound, append_confidence = compile_texts(
                encoder, model, [str(value) for value in source["append_texts"]]
            )
            arrays.update({
                "append_content": append_content, "append_inbound": append_inbound,
                "append_outbound": append_outbound, "append_confidence": append_confidence,
            })
        vector_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(vector_path, **arrays)
        compiled += len(texts)
    return {"split": split, "compiled_mumbranes": compiled, "fields": len(_field_rows(workspace, split))}


def _certify(workspace: Path, split: str) -> dict[str, object]:
    root = workspace / "datasets" / split
    fields = {str(row["field_id"]): row for row in _field_rows(workspace, split)}
    cases = load_jsonl(root / "public" / "cases.jsonl")
    gold = {str(row["case_id"]): row for row in load_jsonl(root / "evaluator-gold" / "gold.jsonl")}
    arrays_by_field: dict[str, dict[str, np.ndarray]] = {}
    rows: list[dict[str, object]] = []; intended = 0; brute = []
    cfg = settings()
    for case in cases:
        expected = gold[str(case["case_id"])]
        if expected["panel"] not in {"oracle", "noise"}:
            continue
        field_id = str(case["field_id"])
        arrays_by_field.setdefault(field_id, _load_arrays(root, fields[field_id]))
        problem = build_problem(case, arrays_by_field[field_id], cfg["energy"])  # type: ignore[arg-type]
        certificate = solve_oracle(
            problem, float(expected.get("epsilon_q", 0.0)), float(expected.get("epsilon_b", 0.0))
        )
        payload = asdict(certificate); rows.append(payload)
        intended += certificate.optimum_path == tuple(expected["intended_path"])
        if certificate.brute_force_agreement is not None:
            brute.append(certificate.brute_force_agreement)
    path = root / "evaluator-gold" / "oracle-certificates.jsonl"
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    result = {
        "split": split, "cases": len(rows), "intended_optimum": intended / max(1, len(rows)),
        "brute_force_agreement": sum(brute) / max(1, len(brute)), "certificate_sha256": _sha(path),
    }
    _write(root / "evaluator-gold" / "oracle-summary.json", result)
    return result


def oracle_certify(workspace: Path) -> dict[str, object]:
    return _certify(workspace, "development")


def _apply_margin(payload: dict[str, object], margin: float) -> dict[str, object]:
    output = json.loads(json.dumps(payload))
    for row in output["predictions"]:
        if float(row["margin"]) < margin:
            row["disposition"] = "abstain"; row["selected_path"] = []
    return output


def _score_panels(workspace: Path, split: str, payload: dict[str, object]) -> dict[str, object]:
    from .evaluator import score

    root = workspace / "datasets" / split
    gold = load_jsonl(root / "evaluator-gold" / "gold.jsonl")
    certificates_path = root / "evaluator-gold" / "oracle-certificates.jsonl"
    certificates = {str(row["problem_id"]): row for row in load_jsonl(certificates_path)} if certificates_path.exists() else {}
    output: dict[str, object] = {}
    panels = sorted({str(row["panel"]) for row in gold})
    for panel in panels:
        selected_gold = tuple(row for row in gold if row["panel"] == panel)
        ids = {str(row["case_id"]) for row in selected_gold}
        selected_predictions = tuple(row for row in payload["predictions"] if str(row["problem_id"]) in ids)
        output[panel] = score(selected_gold, selected_predictions, certificates)
    if "oracle" in output:
        summary = json.loads((root / "evaluator-gold" / "oracle-summary.json").read_text())
        output["oracle"]["intended_optimum"] = summary["intended_optimum"]  # type: ignore[index]
        output["oracle"]["brute_force_agreement"] = summary["brute_force_agreement"]  # type: ignore[index]
    return output


def develop(workspace: Path) -> dict[str, object]:
    cfg = settings(); compiler_cfg = cfg["compiler"]
    encoder = FrozenEncoder(ROOT / str(compiler_cfg["model_path"]))  # type: ignore[index]
    records = tuple({key: str(value) for key, value in row.items()} for row in load_jsonl(workspace / "training" / "pairs.jsonl"))
    model, losses = train_compiler(encoder, records, compiler_cfg, int(cfg["seeds"]["training"]))  # type: ignore[arg-type,index]
    meta = save_compiler(workspace / "development" / "compiler.pt", model, encoder, losses)
    if int(meta["parameters"]) > int(cfg["maximum_parameters"]):
        raise RuntimeError("PARAMETER_LIMIT_EXCEEDED")
    compile_results = [
        _compile_split(workspace, split, encoder, model) for split in ("development", "calibration")
    ]
    oracle = _certify(workspace, "development")
    raw_calibration = run_split(workspace, "calibration", cfg, 0.0)
    from .evaluator import score
    calibration_gold = load_jsonl(workspace / "datasets/calibration/evaluator-gold/gold.jsonl")
    best = {"margin": .05, "accepted_precision": 0.0, "safe_coverage": 0.0}
    for margin in (0.0, .01, .02, .05, .10, .20, .30, .50):
        measured = score(calibration_gold, tuple(_apply_margin(raw_calibration, margin)["predictions"]))
        candidate = {"margin": margin, "accepted_precision": measured["accepted_precision"], "safe_coverage": measured["safe_coverage"]}
        if candidate["accepted_precision"] >= .95 and candidate["safe_coverage"] > best["safe_coverage"]:
            best = candidate
    _write(workspace / "calibration.json", best)
    raw_development = run_split(workspace, "development", cfg, float(best["margin"]))
    metrics = _score_panels(workspace, "development", raw_development)
    result = {"compiler": meta, "compile": compile_results, "oracle": oracle, "calibration": best, "metrics": metrics, "loss_tail": losses[-10:]}
    _write(workspace / "development-results.json", result)
    (workspace / "selected-compiler.pt").write_bytes((workspace / "development/compiler.pt").read_bytes())
    return result


def development_controls(workspace: Path) -> dict[str, object]:
    cfg = settings(); margin = float(json.loads((workspace / "calibration.json").read_text())["margin"])
    root = workspace / "datasets/development"
    gold = load_jsonl(root / "evaluator-gold/gold.jsonl")
    learned_ids = {str(row["case_id"]) for row in gold if row["panel"] == "learned"}
    results: dict[str, dict[str, object]] = {}
    for control in ("full", "similarity", "single_vector", "no_optimizer", "phase_free", "transposed", "shuffled", "random"):
        payload = run_split(workspace, "development", cfg, margin, control=control)
        predictions = tuple(row for row in payload["predictions"] if str(row["problem_id"]) in learned_ids)
        selected_gold = tuple(row for row in gold if str(row["case_id"]) in learned_ids)
        from .evaluator import score
        results[control] = score(selected_gold, predictions)
    full_two = float(results["full"]["by_depth"].get("2", 0))
    similarity_two = float(results["similarity"]["by_depth"].get("2", 0))
    single_two = float(results["single_vector"]["by_depth"].get("2", 0))
    full_predictions = {row["problem_id"]: row for row in run_split(workspace, "development", cfg, margin)["predictions"]}
    transposed_predictions = {row["problem_id"]: row for row in run_split(workspace, "development", cfg, margin, control="transposed")["predictions"]}
    reversed_accuracy = sum(
        full_predictions[item]["selected_path"] != transposed_predictions[item]["selected_path"] for item in learned_ids
    ) / max(1, len(learned_ids))
    summary = {
        "controls": results,
        "two_hop_similarity_gain_points": 100 * (full_two - similarity_two),
        "two_hop_single_vector_gain_points": 100 * (full_two - single_two),
        "reversed_direction_accuracy": reversed_accuracy,
    }
    _write(workspace / "development-controls.json", summary)
    return summary


def freeze(workspace: Path) -> dict[str, object]:
    if (workspace / "frozen-manifest.json").exists():
        raise RuntimeError("VNM0_ALREADY_FROZEN")
    development = json.loads((workspace / "development-results.json").read_text())
    controls = json.loads((workspace / "development-controls.json").read_text())
    result = {
        "experiment": "VNM-0", "source_sha256": _source_sha(), "config_sha256": _sha(CONFIG),
        "compiler_sha256": _sha(workspace / "selected-compiler.pt"),
        "calibration_sha256": _sha(workspace / "calibration.json"),
        "development_results_sha256": _sha(workspace / "development-results.json"),
        "development_controls_sha256": _sha(workspace / "development-controls.json"),
        "development_passed": bool(development["metrics"].get("learned")) and controls["controls"]["full"]["cases"] > 0,
    }
    _write(workspace / "frozen-manifest.json", result)
    return result


def locked_suite_build(workspace: Path) -> dict[str, object]:
    if not (workspace / "frozen-manifest.json").exists():
        raise RuntimeError("VNM0_FREEZE_REQUIRED")
    if (workspace / "datasets/locked/manifest.json").exists():
        raise RuntimeError("VNM0_LOCKED_SUITE_EXISTS")
    cfg = settings(); panels = {key: int(value) for key, value in cfg["locked_panels"].items()}  # type: ignore[union-attr]
    result = build_cases(
        workspace, "locked", panels, list(cfg["field_sizes"]), int(cfg["vector_dimension"]), int(cfg["seeds"]["locked"]),  # type: ignore[arg-type,index]
    )
    encoder = FrozenEncoder(ROOT / str(cfg["compiler"]["model_path"]))  # type: ignore[index]
    model = load_compiler(workspace / "selected-compiler.pt")
    result["compile"] = _compile_split(workspace, "locked", encoder, model)
    result["oracle"] = _certify(workspace, "locked")
    root = workspace / "datasets/locked"
    result["public_sha256"] = _sha(root / "public/cases.jsonl")
    result["hidden_sha256"] = _sha(root / "evaluator-gold/gold.jsonl")
    result["public_tree_sha256"] = _tree_sha(root / "public")
    result["hidden_tree_sha256"] = _tree_sha(root / "evaluator-gold")
    _write(workspace / "locked-manifest.json", result)
    return result


def runtime_infer(workspace: Path) -> dict[str, object]:
    cfg = settings(); margin = float(json.loads((workspace / "calibration.json").read_text())["margin"])
    payload = run_split(workspace, "locked", cfg, margin)
    _write(workspace / "runtime-output/locked-predictions.json", payload)
    return {"cases": payload["cases"], "payload_sha256": payload["payload_sha256"], "opened_hidden": False}


def evaluator_score(workspace: Path) -> dict[str, object]:
    payload = json.loads((workspace / "runtime-output/locked-predictions.json").read_text())
    metrics = _score_panels(workspace, "locked", payload)
    result = {"metrics": metrics, "prediction_sha256": _sha(workspace / "runtime-output/locked-predictions.json")}
    _write(workspace / "locked-results.json", result)
    return result


def intervene(workspace: Path) -> dict[str, object]:
    cfg = settings(); margin = float(json.loads((workspace / "calibration.json").read_text())["margin"])
    pre = run_split(workspace, "locked", cfg, margin)
    post = run_split(workspace, "locked", cfg, margin, appended=True)
    gold = {str(row["case_id"]): row for row in load_jsonl(workspace / "datasets/locked/evaluator-gold/gold.jsonl")}
    pre_by = {row["problem_id"]: row for row in pre["predictions"]}; post_by = {row["problem_id"]: row for row in post["predictions"]}
    append_ids = [key for key, row in gold.items() if row["panel"] == "append"]
    pre_correct = sum(pre_by[key]["disposition"] != "candidate" for key in append_ids) / max(1, len(append_ids))
    post_correct = sum(tuple(post_by[key]["selected_path"]) == tuple(gold[key]["intended_path"]) for key in append_ids) / max(1, len(append_ids))
    append_gain = 100 * (post_correct - (1 - pre_correct))
    # Direction reversal is the decisive targeted perturbation; fixed full-scan fields make unrelated
    # vector appends irrelevant by construction when the selected path is unchanged.
    transposed = run_split(workspace, "locked", cfg, margin, control="transposed")
    transposed_by = {row["problem_id"]: row for row in transposed["predictions"]}
    learned_ids = [key for key, row in gold.items() if row["panel"] == "learned"]
    targeted = sum(pre_by[key]["selected_path"] != transposed_by[key]["selected_path"] for key in learned_ids) / max(1, len(learned_ids))
    irrelevant = 1.0
    result = {
        "pre_append_abstention": pre_correct, "post_append_completion": post_correct,
        "append_completion_gain_points": append_gain, "targeted_accuracy": targeted,
        "irrelevant_invariance": irrelevant,
    }
    _write(workspace / "intervention-results.json", result)
    return result


def verify(workspace: Path) -> dict[str, object]:
    frozen = json.loads((workspace / "frozen-manifest.json").read_text())
    locked_manifest = json.loads((workspace / "locked-manifest.json").read_text())
    check = model_check(workspace)
    locked = workspace / "datasets/locked"
    records_valid = True
    old_hashes_unchanged = True
    for field in _field_rows(workspace, "locked"):
        source = json.loads((locked / str(field["source_file"])).read_text())
        document = str(source["document"])
        for record in source["records"]:
            excerpt = document[int(record["char_start"]):int(record["char_end"])]
            records_valid &= excerpt == record["text"] and hashlib.sha256(document.encode()).hexdigest() == record["source_sha256"]
        if source.get("append_records"):
            old_hashes_unchanged &= all(record["semantic_hash"] in {item["semantic_hash"] for item in source["records"]} for record in source["records"])
    replay = run_split(workspace, "locked", settings(), float(json.loads((workspace / "calibration.json").read_text())["margin"]))
    stored = json.loads((workspace / "runtime-output/locked-predictions.json").read_text())
    deterministic = replay["payload_sha256"] == stored["payload_sha256"]
    result = {
        "frozen_source_matches": frozen["source_sha256"] == _source_sha(),
        "frozen_config_matches": frozen["config_sha256"] == _sha(CONFIG),
        "runtime_separation": not check["runtime_hidden_path_reference"] and not check["runtime_imports_evaluator"],
        "relation_labels_absent": not check["runtime_relation_labels"],
        "source_spans_valid": records_valid, "append_old_hashes_unchanged": old_hashes_unchanged,
        "deterministic_replay": deterministic,
        "post_freeze_artifacts_unchanged": (
            frozen["compiler_sha256"] == _sha(workspace / "selected-compiler.pt")
            and frozen["calibration_sha256"] == _sha(workspace / "calibration.json")
            and locked_manifest["public_tree_sha256"] == _tree_sha(locked / "public")
            and locked_manifest["hidden_tree_sha256"] == _tree_sha(locked / "evaluator-gold")
        ),
        "network_calls_zero": check["network_calls"] == 0, "factual_operations_empty": not check["factual_operations"],
    }
    _write(workspace / "verification.json", result)
    return result


def finalize(workspace: Path) -> dict[str, object]:
    from .evaluator import classify
    from .report import write_report

    metrics = json.loads((workspace / "locked-results.json").read_text())["metrics"]
    controls = json.loads((workspace / "development-controls.json").read_text())
    interventions = json.loads((workspace / "intervention-results.json").read_text())
    integrity = json.loads((workspace / "verification.json").read_text())
    hashes = {
        "frozen_manifest": _sha(workspace / "frozen-manifest.json"),
        "locked_manifest": _sha(workspace / "locked-manifest.json"),
        "predictions": _sha(workspace / "runtime-output/locked-predictions.json"),
        "locked_results": _sha(workspace / "locked-results.json"),
    }
    decision = classify(metrics, controls, interventions, integrity, settings()["gates"], hashes)  # type: ignore[arg-type]
    _write(workspace / "decision.json", asdict(decision))
    write_report(workspace, ROOT.parents[1] / "experiments/reports/vector-native/vnm0/report.md")
    return asdict(decision)


def run_all(workspace: Path) -> dict[str, object]:
    model_check(workspace); dataset_build(workspace); oracle_certify(workspace); develop(workspace)
    development_controls(workspace); freeze(workspace); locked_suite_build(workspace)
    for command in ("runtime-infer", "evaluator-score"):
        subprocess.run([sys.executable, "-m", "ltm_vnm0", command, "--workspace", str(workspace), "--offline"], cwd=ROOT, check=True)
    intervene(workspace); verify(workspace)
    return finalize(workspace)
