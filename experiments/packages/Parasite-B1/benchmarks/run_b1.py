"""Write-once B1 lifecycle; runtime gets only public task payloads."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from parasite_b1.dataset import dataset_manifest, gold_task, load_tasks, public_task
from parasite_b1.prior import manifest


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build(workspace: Path, data: Path, split: str, *, limit: int | None = None) -> None:
    if (workspace / "public.json").exists(): raise ValueError("IMMUTABLE_SUITE")
    tasks = load_tasks(data, split)
    if limit is not None: tasks = sorted(tasks, key=lambda item: hashlib.sha256(item[0].encode()).hexdigest())[:limit]
    write(workspace / "public.json", [public_task(*item) for item in tasks]); write(workspace / "evaluator-gold.json", [gold_task(*item) for item in tasks])
    write(workspace / "dataset-source-manifest.json", dataset_manifest(data)); write(workspace / "prior-field-manifest.json", manifest())


def evaluate(workspace: Path, *, no_prior: bool = False) -> dict:
    public, gold = workspace / "public.json", workspace / "evaluator-gold.json"
    predictions, results = workspace / ("control-no-prior.json" if no_prior else "predictions.json"), workspace / ("control-no-prior-results.json" if no_prior else "evaluator-results.json")
    if predictions.exists() or results.exists(): raise ValueError("IMMUTABLE_EVALUATION")
    command = [sys.executable, "-m", "parasite_b1.runtime_worker", "--public", str(public), "--output", str(predictions), "--deny-gold", str(gold)] + (["--no-prior"] if no_prior else [])
    runtime = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); _stdout, error = runtime.communicate(timeout=7200)
    if runtime.returncode: raise RuntimeError(f"RUNTIME_FAILED:{error[-1000:]}")
    evaluator = subprocess.Popen([sys.executable, "-m", "parasite_b1.evaluator_worker", "--public", str(public), "--gold", str(gold), "--predictions", str(predictions), "--output", str(results)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); _stdout, error = evaluator.communicate(timeout=7200)
    if evaluator.returncode: raise RuntimeError(f"EVALUATOR_FAILED:{error[-1000:]}")
    value = json.loads(results.read_text()); value.update({"runtime_pid": runtime.pid, "evaluator_pid": evaluator.pid, "pass1_rate": value["pass1"] / value["tasks"], "pass2_rate": value["pass2"] / value["tasks"]}); write(results, value); return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=("prior-build", "shadow-build", "evaluation-build", "shadow-evaluate", "shadow-controls", "shadow-report", "evaluate", "controls", "report")); parser.add_argument("--workspace", type=Path, required=True); parser.add_argument("--data", type=Path); args = parser.parse_args(argv)
    args.workspace.mkdir(parents=True, exist_ok=True)
    if args.command == "prior-build": write(args.workspace / "prior-field-manifest.json", manifest())
    elif args.command == "shadow-build":
        if args.data is None: parser.error("--data required")
        build(args.workspace / "shadow", args.data, "training", limit=20)
    elif args.command == "evaluation-build":
        if args.data is None: parser.error("--data required")
        build(args.workspace / "evaluation", args.data, "evaluation")
    elif args.command == "shadow-evaluate": print(json.dumps(evaluate(args.workspace / "shadow"), indent=2))
    elif args.command == "shadow-controls": print(json.dumps(evaluate(args.workspace / "shadow", no_prior=True), indent=2))
    elif args.command == "shadow-report":
        full = json.loads((args.workspace / "shadow/evaluator-results.json").read_text())
        control = json.loads((args.workspace / "shadow/control-no-prior-results.json").read_text())
        result = {
            "shadow_pass1": full["pass1_rate"], "shadow_pass2": full["pass2_rate"],
            "no_prior_pass2": control["pass2_rate"], "prior_gain": full["pass2_rate"] - control["pass2_rate"],
            "integrity_clean": full["valid"] == full["tasks"],
            "public_evaluation_authorized": full["pass2_rate"] >= .25 and full["pass2_rate"] - control["pass2_rate"] >= .10,
            "classification": "B1-PREFLIGHT-PASS" if full["pass2_rate"] >= .25 and full["pass2_rate"] - control["pass2_rate"] >= .10 else "B1-PREFLIGHT-FAIL",
            "reason": "Shadow capability or causal gate not met; public evaluation was not generated or executed.",
        }
        write(args.workspace / "shadow/report.json", result); print(json.dumps(result, indent=2))
    elif args.command == "evaluate": print(json.dumps(evaluate(args.workspace / "evaluation"), indent=2))
    elif args.command == "controls": print(json.dumps(evaluate(args.workspace / "evaluation", no_prior=True), indent=2))
    else:
        main_result = json.loads((args.workspace / "evaluation/evaluator-results.json").read_text()); control = json.loads((args.workspace / "evaluation/control-no-prior-results.json").read_text()); result = {"public_pass1": main_result["pass1_rate"], "public_pass2": main_result["pass2_rate"], "no_prior_pass2": control["pass2_rate"], "prior_gain": main_result["pass2_rate"] - control["pass2_rate"], "classification": "B1-A" if main_result["pass2_rate"] >= .15 and main_result["pass2_rate"] - control["pass2_rate"] >= .10 else "B1-S"}; write(args.workspace / "report.json", result); print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__": raise SystemExit(main())
