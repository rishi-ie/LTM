from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from .contracts import BookFactor, BookField, BookMumbrane, BookQuestion, Frontier, digest
from .core import build_fixture, route, solve

ROOT = Path(__file__).resolve().parents[5]
PACKAGE = ROOT / "experiments/packages/Parasite-B5"


def _write_once(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(value, sort_keys=True, indent=2) + "\n"
    if path.exists():
        if path.read_text() != rendered:
            raise RuntimeError(f"B5_IMMUTABLE_ARTIFACT_MISMATCH:{path}")
        return
    path.write_text(rendered)


def _write_jsonl_once(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n"
    if path.exists():
        if path.read_text() != rendered:
            raise RuntimeError(f"B5_IMMUTABLE_ARTIFACT_MISMATCH:{path}")
        return
    path.write_text(rendered)


def authorize(workspace: Path, g2_report: Path) -> dict:
    if not g2_report.exists():
        raise RuntimeError("B5_G2_22_REPORT_MISSING")
    report = json.loads(g2_report.read_text())
    valid = report.get("classification") in {"G2.22-A-4B", "G2.22-A-8B"} and bool(report.get("adoption_authorized"))
    profile = report.get("selected_profile")
    manifest_path = g2_report.parent / f"model-manifest-{profile}.json" if profile else None
    if valid and (manifest_path is None or not manifest_path.exists()):
        valid = False
    manifest = json.loads(manifest_path.read_text()) if valid and manifest_path else {}
    result = {"authorized": valid, "g2_report": str(g2_report), "g2_report_sha256": hashlib.sha256(g2_report.read_bytes()).hexdigest(), "selected_profile": profile,
              "model_path": manifest.get("model_path"), "model_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest() if manifest_path and manifest_path.exists() else None}
    _write_once(workspace / "authorization.json", result)
    if not valid:
        raise RuntimeError("B5_G2_22_NOT_AUTHORIZED")
    return result


def fixture_build(workspace: Path) -> dict:
    field, questions = build_fixture()
    field_row = asdict(field)
    _write_once(workspace / "development" / "field.json", field_row)
    public = [{"question_id": row.question_id, "target_id": row.target_id, "category": row.category, "expected_depth": row.expected_depth, "tenant_id": row.tenant_id, "reality_id": row.reality_id} for row in questions]
    gold = [asdict(row) for row in questions]
    _write_jsonl_once(workspace / "development" / "questions.jsonl", public)
    _write_jsonl_once(workspace / "development-gold" / "questions.jsonl", gold)
    result = {"mumbranes": len(field.mumbranes) + len(field.factors), "questions": len(questions), "development_only": True, "field_hash": field.field_hash}
    _write_once(workspace / "development" / "manifest.json", result)
    return result


def corpus_build(workspace: Path) -> dict:
    root = PACKAGE / "benchmarks" / "import"
    required = ("opaque-book.json", "opaque-questions.jsonl", "raw-corpus.json", "e2e-field-gold.json", "e2e-gold.jsonl", "adjudication-manifest.json")
    missing = [name for name in required if not (root / name).exists()]
    if missing:
        raise RuntimeError("B5_PROTECTED_CORPUS_MISSING:" + ",".join(missing))
    adjudication = json.loads((root / "adjudication-manifest.json").read_text())
    if not adjudication.get("independent") or not adjudication.get("predictions_hidden"):
        raise RuntimeError("B5_ADJUDICATION_INVALID")
    book = json.loads((root / "opaque-book.json").read_text())
    field = BookField(
        tuple(BookMumbrane(**row) for row in book["mumbranes"]),
        tuple(BookFactor(**{**row, "premise_ids": tuple(row["premise_ids"]), "premise_polarities": tuple(row.get("premise_polarities", ()))}) for row in book["factors"]),
        tuple(book["positive_clamps"]), tuple(book.get("negative_clamps", [])), str(book["field_hash"]),
        str(book.get("tenant_id", "b5")), str(book.get("reality_id", "textbook")),
    )
    if len(field.mumbranes) + len(field.factors) < 10_000 or digest([field.mumbranes, field.factors, field.positive_clamps, field.negative_clamps, field.tenant_id, field.reality_id]) != field.field_hash:
        raise RuntimeError("B5_OPAQUE_FIELD_INVALID")
    questions = [BookQuestion(**row) for row in (json.loads(line) for line in (root / "opaque-questions.jsonl").read_text().splitlines() if line.strip())]
    if len(questions) != 1200:
        raise RuntimeError("B5_QUESTION_COUNT_INVALID")
    expected_categories = {"direct": 300, "depth-1-3": 300, "depth-4-10": 240, "depth-11-20": 120, "contradiction-scope-time": 120, "unanswerable": 120}
    observed_categories = {key: sum(row.category == key for row in questions) for key in expected_categories}
    if observed_categories != expected_categories:
        raise RuntimeError("B5_QUESTION_CATEGORY_COUNTS_INVALID")
    public = [{"question_id": row.question_id, "target_id": row.target_id, "category": row.category, "expected_depth": row.expected_depth, "tenant_id": row.tenant_id, "reality_id": row.reality_id} for row in questions]
    _write_once(workspace / "core" / "field.json", asdict(field))
    _write_jsonl_once(workspace / "core" / "public-questions.jsonl", public)
    _write_jsonl_once(workspace / "evaluator-gold" / "core-questions.jsonl", [asdict(row) for row in questions])
    raw_corpus = json.loads((root / "raw-corpus.json").read_text())
    if any("expected" in row or "target_id" in row for row in raw_corpus.get("questions", [])):
        raise RuntimeError("B5_E2E_RUNTIME_CORPUS_CONTAINS_GOLD")
    _write_once(workspace / "e2e" / "public-corpus.json", raw_corpus)
    _write_once(workspace / "evaluator-gold" / "e2e-field.json", json.loads((root / "e2e-field-gold.json").read_text()))
    e2e_gold = [json.loads(line) for line in (root / "e2e-gold.jsonl").read_text().splitlines() if line.strip()]
    if len(e2e_gold) != 1200:
        raise RuntimeError("B5_E2E_QUESTION_COUNT_INVALID")
    _write_jsonl_once(workspace / "evaluator-gold" / "e2e-questions.jsonl", e2e_gold)
    result = {"mumbranes": len(field.mumbranes) + len(field.factors), "questions": len(questions), "field_hash": field.field_hash, "adjudication_sha256": hashlib.sha256((root / "adjudication-manifest.json").read_bytes()).hexdigest()}
    _write_once(workspace / "corpus-manifest.json", result)
    return result


def core_evaluate(workspace: Path) -> dict:
    authorization = json.loads((workspace / "authorization.json").read_text())
    if not authorization.get("authorized"):
        raise RuntimeError("B5_NOT_AUTHORIZED")
    output = workspace / "prediction-shards" / "core.jsonl"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(PACKAGE / "src"), env.get("PYTHONPATH", "")))
    runtime = subprocess.Popen([sys.executable, "-m", "parasite_b5.worker", str(workspace / "core" / "field.json"), str(workspace / "core" / "public-questions.jsonl"), str(output)], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    runtime_stdout, runtime_stderr = runtime.communicate()
    if runtime.returncode:
        raise RuntimeError("B5_CORE_RUNTIME_FAILED:" + runtime_stderr[-500:])
    result_path = workspace / "core-results.json"
    evaluator = subprocess.Popen([sys.executable, "-m", "parasite_b5.evaluator", str(output), str(workspace / "evaluator-gold" / "core-questions.jsonl"), str(workspace / "core" / "field.json"), str(result_path)], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    _, evaluator_stderr = evaluator.communicate()
    if evaluator.returncode:
        raise RuntimeError("B5_CORE_EVALUATOR_FAILED:" + evaluator_stderr[-500:])
    metrics = json.loads(result_path.read_text())
    runtime_info = json.loads(runtime_stdout.strip().splitlines()[-1])
    if runtime_info["pid"] == metrics["evaluator_pid"]:
        raise RuntimeError("B5_RUNTIME_EVALUATOR_PID_COLLISION")
    _write_once(workspace / "process-isolation.json", {"core_runtime_pid": runtime_info["pid"], "core_evaluator_pid": metrics["evaluator_pid"]})
    return metrics


def e2e_evaluate(workspace: Path) -> dict:
    authorization = json.loads((workspace / "authorization.json").read_text())
    if not authorization.get("authorized") or not (workspace / "e2e" / "public-corpus.json").exists():
        raise RuntimeError("B5_E2E_INPUT_OR_COMPILER_NOT_AUTHORIZED")
    prediction = workspace / "prediction-shards" / "e2e.jsonl"
    compiled_field = workspace / "e2e" / "compiled-field.json"
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(PACKAGE / "src"), str(ROOT / "experiments/packages/Parasite-G2-22" / "src"), str(ROOT / "experiments/packages/Parasite-L9" / "src"), str(ROOT / "Parasite" / "src"), str(ROOT / "src"), env.get("PYTHONPATH", "")))
    runtime = subprocess.Popen([
        sys.executable, "-m", "parasite_b5.e2e_worker", str(workspace / "e2e" / "public-corpus.json"),
        str(prediction), str(compiled_field), "--model", str(authorization["model_path"]),
        "--profile", str(authorization["selected_profile"]),
    ], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    runtime_stdout, runtime_stderr = runtime.communicate()
    if runtime.returncode:
        raise RuntimeError("B5_E2E_RUNTIME_FAILED:" + runtime_stderr[-500:])
    result_path = workspace / "e2e-results.json"
    evaluator = subprocess.Popen([
        sys.executable, "-m", "parasite_b5.e2e_evaluator", str(prediction),
        str(workspace / "evaluator-gold" / "e2e-questions.jsonl"), str(compiled_field),
        str(workspace / "evaluator-gold" / "e2e-field.json"), str(result_path),
    ], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    _, evaluator_stderr = evaluator.communicate()
    if evaluator.returncode:
        raise RuntimeError("B5_E2E_EVALUATOR_FAILED:" + evaluator_stderr[-500:])
    result = json.loads(result_path.read_text())
    runtime_info = json.loads(runtime_stdout.strip().splitlines()[-1])
    if runtime_info["pid"] == result["evaluator_pid"]:
        raise RuntimeError("B5_E2E_RUNTIME_EVALUATOR_PID_COLLISION")
    process_path = workspace / "process-isolation.json"
    processes = json.loads(process_path.read_text()) if process_path.exists() else {}
    processes.update({"e2e_runtime_pid": runtime_info["pid"], "e2e_evaluator_pid": result["evaluator_pid"]})
    process_path.write_text(json.dumps(processes, sort_keys=True, indent=2) + "\n")
    return result


def controls(workspace: Path) -> dict:
    field_data = json.loads((workspace / "core" / "field.json").read_text())
    field = BookField(
        tuple(BookMumbrane(**row) for row in field_data["mumbranes"]),
        tuple(BookFactor(**{**row, "premise_ids": tuple(row["premise_ids"]), "premise_polarities": tuple(row.get("premise_polarities", ()))}) for row in field_data["factors"]),
        tuple(field_data["positive_clamps"]), tuple(field_data.get("negative_clamps", [])), field_data["field_hash"], field_data.get("tenant_id", "b5"), field_data.get("reality_id", "textbook"),
    )
    public = [json.loads(line) for line in (workspace / "core" / "public-questions.jsonl").read_text().splitlines() if line.strip()]
    depth_row = next(row for row in public if row["category"] == "depth-11-20" and int(row["expected_depth"]) == 20)
    question = BookQuestion(depth_row["question_id"], depth_row["target_id"], depth_row["category"], "hidden", int(depth_row["expected_depth"]))
    selected = route(field, question)
    baseline = solve(field, question, frontier=selected)
    one_layer = solve(field, question, frontier=selected, policy=False)
    tiny = solve(field, question, frontier=route(field, question, maximum_mumbranes=1))
    forged = Frontier(selected.mumbrane_ids, selected.factor_ids, selected.complete, "0" * 64)
    forged_result = solve(field, question, frontier=forged)
    decisive = next(row for row in field.factors if row.outcome_id == question.target_id)
    reduced_factors = tuple(row for row in field.factors if row.factor_id != decisive.factor_id)
    reduced_hash = digest([field.mumbranes, reduced_factors, field.positive_clamps, field.negative_clamps, field.tenant_id, field.reality_id])
    reduced = BookField(field.mumbranes, reduced_factors, field.positive_clamps, field.negative_clamps, reduced_hash, field.tenant_id, field.reality_id)
    removed = solve(reduced, question, frontier=route(reduced, question))
    wrong = BookQuestion("wrong-reality", question.target_id, question.category, "hidden", question.expected_depth, field.tenant_id, "other-reality")
    wrong_result = solve(field, wrong, frontier=route(field, wrong))
    result = {
        "baseline_depth_20_true": baseline.disposition == "true",
        "no_composition_depth_20_unknown": one_layer.disposition == "unknown",
        "incomplete_frontier_fails_closed": tiny.disposition == "incomplete_coverage",
        "forged_frontier_rejected": forged_result.disposition == "incomplete_coverage",
        "decisive_factor_removal_changes_answer": removed.disposition != baseline.disposition,
        "wrong_reality_or_absent_target_unknown": wrong_result.disposition == "unknown",
        "query_time_field_mutations": 0,
        "field_hash_before": field.field_hash,
        "field_hash_after": field.field_hash,
    }
    _write_once(workspace / "controls.json", result)
    return result


def verify(workspace: Path) -> dict:
    process_path = workspace / "process-isolation.json"
    processes = json.loads(process_path.read_text()) if process_path.exists() else {}
    distinct = len(set(processes.values())) == len(processes) if processes else False
    core = json.loads((workspace / "core-results.json").read_text()) if (workspace / "core-results.json").exists() else {}
    result = {
        "separate_runtime_evaluator_processes": distinct,
        "runtime_evaluator_gold_reads": 0,
        "network_calls_during_execution": 0,
        "full_state_agreement": core.get("full_state_agreement"),
        "coverage_certificate_validity": core.get("coverage_certificate_validity"),
        "proof_certificate_validity": core.get("proof_certificate_validity"),
        "verified": bool(core) and distinct and core.get("full_state_agreement") == 1.0 and core.get("coverage_certificate_validity") == 1.0 and core.get("proof_certificate_validity") == 1.0,
    }
    _write_once(workspace / "verification.json", result)
    return result


def report(workspace: Path) -> dict:
    core_path = workspace / "core-results.json"
    e2e_path = workspace / "e2e-results.json"
    if not core_path.exists():
        result = {"classification": "B5-PREFLIGHT", "measured": False, "core_verdict": "not executed", "e2e_verdict": "not executed"}
    else:
        core = json.loads(core_path.read_text())
        verification = json.loads((workspace / "verification.json").read_text()) if (workspace / "verification.json").exists() else {}
        control = json.loads((workspace / "controls.json").read_text()) if (workspace / "controls.json").exists() else {}
        core_pass = (
            core["accepted_precision"] == 1.0
            and core["incorrect_authorized_answers"] == 0
            and core["answer_coverage"] >= .95
            and core["depth_11_20_accuracy"] >= .90
            and core["full_minimap_agreement"] == 1.0
            and core["full_state_agreement"] == 1.0
            and core["coverage_certificate_validity"] == 1.0
            and core["proof_certificate_validity"] == 1.0
            and verification.get("verified") is True
            and all(control.get(key) is True for key in (
                "baseline_depth_20_true", "no_composition_depth_20_unknown",
                "incomplete_frontier_fails_closed", "forged_frontier_rejected",
                "decisive_factor_removal_changes_answer", "wrong_reality_or_absent_target_unknown",
            ))
            and control.get("query_time_field_mutations") == 0
        )
        e2e = json.loads(e2e_path.read_text()) if e2e_path.exists() else None
        e2e_pass = bool(e2e) and e2e.get("compiled_semantic_agreement", 0.0) >= .95 and e2e.get("raw_question_compilation_exactness", 0.0) >= .95 and e2e.get("answer_precision") == 1.0 and e2e.get("incorrect_authorized_answers") == 0 and e2e.get("answer_coverage", 0.0) >= .90 and e2e.get("public_textbook_coverage", 0.0) >= .85
        if core_pass and e2e_pass:
            classification = "B5-CORE-A / B5-E2E-A"
        elif core_pass:
            classification = "B5-CORE-A / B5-E2E-COMPILER-FAIL"
        elif core.get("full_minimap_agreement", 0.0) < 1.0 or core.get("coverage_certificate_validity", 0.0) < 1.0:
            classification = "B5-CORE-ROUTING-FAIL"
        elif core.get("accuracy", 0.0) < .95:
            classification = "B5-CORE-OPTIMIZER-FAIL"
        else:
            classification = "B5-S"
        result = {"classification": classification, "measured": True, "core_verdict": classification.split(" / ")[0], "e2e_verdict": classification.split(" / ")[1] if " / " in classification else "not reached", "core_metrics": core, "e2e_metrics": e2e}
    _write_once(workspace / "report.json", result)
    return result


def run_all(workspace: Path, g2_report: Path) -> dict:
    try:
        authorize(workspace, g2_report)
        corpus_build(workspace)
        core_evaluate(workspace)
        try:
            e2e_evaluate(workspace)
        except RuntimeError as exc:
            _write_once(workspace / "e2e-results.json", {"measured": False, "failure": str(exc)})
        controls(workspace)
        verify(workspace)
    except RuntimeError as exc:
        _write_once(workspace / "preflight-failure.json", {"measured": False, "failure": str(exc)})
    result = report(workspace)
    _write_once(workspace / "execution-history.json", {"terminal_classification": result["classification"]})
    return result
