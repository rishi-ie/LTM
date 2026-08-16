"""Write-once B2 lifecycle. Public evaluation is unavailable before shadow authorization."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from parasite_b2.contracts import digest
from parasite_b2.dataset import gold_task, load_tasks, public_task, shadow_tasks
from parasite_b2.policy import compile_policy
from parasite_b2.prior import manifest

POLICY = """Compare every demonstration before selecting a rule.
Infer the output dimensions before cell values.
Separate object-level and whole-grid hypotheses.
Treat colors as arbitrary symbols.
Identify what changed and what remained invariant.
Explain every changed output cell.
Preserve unexplained input structure.
Bind parameters only from observed demonstrations.
Require one program to satisfy every demonstration.
Reopen hypotheses from unresolved mismatch regions.
Prefer shorter complete explanations.
Retain two semantically diverse exact programs.
Test rotation, reflection and color-permutation equivariance.
Reject rules that depend on storage order or task identifiers.
Verify the selected programs independently.
"""


def write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build(workspace: Path, tasks: list[tuple[str, dict]]) -> None:
    if (workspace / "public.json").exists(): raise ValueError("IMMUTABLE_SUITE")
    write(workspace / "public.json", [public_task(*item) for item in tasks]); write(workspace / "evaluator-gold.json", [gold_task(*item) for item in tasks])
    (workspace / "policy-source.txt").write_text(POLICY, encoding="utf-8")


def run_track(workspace: Path, track: str) -> dict:
    public, gold = workspace / "public.json", workspace / "evaluator-gold.json"; predictions = workspace / f"predictions-{track}.json"; result = workspace / f"results-{track}.json"
    if predictions.exists() or result.exists(): raise ValueError("IMMUTABLE_EVALUATION")
    command = [sys.executable, "-m", "parasite_b2.runtime_worker", "--public", str(public), "--output", str(predictions), "--track", track, "--policy", str(workspace / "policy-source.txt"), "--deny-gold", str(gold)]
    runtime = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); _out, error = runtime.communicate(timeout=7200)
    if runtime.returncode: raise RuntimeError(f"RUNTIME_FAILED:{error[-1000:]}")
    evaluator = subprocess.Popen([sys.executable, "-m", "parasite_b2.evaluator_worker", "--public", str(public), "--gold", str(gold), "--predictions", str(predictions), "--output", str(result)] + (["--expanded"] if track in ("C", "D") else []), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True); _out, error = evaluator.communicate(timeout=7200)
    if evaluator.returncode: raise RuntimeError(f"EVALUATOR_FAILED:{error[-1000:]}")
    value = json.loads(result.read_text()); value.update({"track": track, "runtime_pid": runtime.pid, "evaluator_pid": evaluator.pid, "pass1_rate": value["pass1"] / value["tasks"], "pass2_rate": value["pass2"] / value["tasks"]}); write(result, value); return value


def prepare(workspace: Path) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    if not (workspace / "policy-source.txt").exists(): (workspace / "policy-source.txt").write_text(POLICY, encoding="utf-8")
    if not (workspace / "compiled-policy.json").exists(): write(workspace / "compiled-policy.json", compile_policy(POLICY).__dict__ if hasattr(compile_policy(POLICY), "__dict__") else {"policy_hash": compile_policy(POLICY).policy_hash, "stages": compile_policy(POLICY).stages})
    if not (workspace / "prior-manifest.json").exists(): write(workspace / "prior-manifest.json", {"old": manifest(False), "expanded": manifest(True)})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=("model-check", "prior-build", "policy-compile", "shadow-build", "freeze", "shadow-evaluate", "authorize-public", "public-build", "public-evaluate", "report")); parser.add_argument("--workspace", type=Path, required=True); parser.add_argument("--data", type=Path); args = parser.parse_args(argv)
    prepare(args.workspace)
    if args.command in ("model-check", "prior-build", "policy-compile"): print(json.dumps({"ok": True})); return 0
    if args.command == "shadow-build":
        if args.data is None: parser.error("--data required")
        build(args.workspace / "shadow", shadow_tasks(args.data))
    elif args.command == "freeze": write(args.workspace / "frozen-manifest.json", {"policy": compile_policy(POLICY).policy_hash, "old_prior": manifest(False)["prior_field_hash"], "expanded_prior": manifest(True)["prior_field_hash"], "source_marker": digest(POLICY)})
    elif args.command == "shadow-evaluate":
        values = {track: run_track(args.workspace / "shadow", track) for track in "ABCD"}; write(args.workspace / "shadow/four-track-results.json", values); print(json.dumps({track: value["pass2_rate"] for track, value in values.items()}))
    elif args.command == "authorize-public":
        values = json.loads((args.workspace / "shadow/four-track-results.json").read_text()); d, c, a = values["D"]["pass2_rate"], values["C"]["pass2_rate"], values["A"]["pass2_rate"]
        decision = {"authorized": d >= .25 and d - c >= .10 and d - a >= .15 and all(value["valid"] == value["tasks"] for value in values.values()), "track_d": d, "policy_gain": d - c, "full_gain": d - a}; write(args.workspace / "shadow/authorization.json", decision); print(json.dumps(decision))
    elif args.command == "public-build":
        if args.data is None: parser.error("--data required")
        decision = json.loads((args.workspace / "shadow/authorization.json").read_text())
        if not decision["authorized"]: raise ValueError("PUBLIC_EVALUATION_NOT_AUTHORIZED")
        build(args.workspace / "public", load_tasks(args.data, "evaluation"))
    elif args.command == "public-evaluate":
        values = {track: run_track(args.workspace / "public", track) for track in "ABCD"}; write(args.workspace / "public/four-track-results.json", values)
    else:
        values = json.loads((args.workspace / "shadow/four-track-results.json").read_text()); d, c, a = values["D"]["pass2_rate"], values["C"]["pass2_rate"], values["A"]["pass2_rate"]
        result = {"shadow_tracks": {track: value["pass2_rate"] for track, value in values.items()}, "policy_gain": d - c, "expanded_prior_gain": c - a, "interaction": (d - c) - (values["B"]["pass2_rate"] - a), "classification": "B2-PREFLIGHT-PASS" if (args.workspace / "shadow/authorization.json").exists() and json.loads((args.workspace / "shadow/authorization.json").read_text())["authorized"] else "B2-PREFLIGHT-FAIL"}; write(args.workspace / "report.json", result); print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__": raise SystemExit(main())
