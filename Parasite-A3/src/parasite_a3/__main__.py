from __future__ import annotations

import argparse
import json
from pathlib import Path

from .audit import (
    A3_ROOT,
    adapter_build,
    controls,
    corpus_build,
    field_audit,
    fixtures_build,
    historical_hash_audit,
    lifecycle_controls,
    model_check,
    optimizer_differential_audit,
    policy_audit,
    registry_audit,
    run_all,
    semantic_compile,
    structured_replay,
    verify,
)
from .policy_experiment import (
    policy_controls,
    policy_corpus_build,
    policy_evaluate,
    policy_reference_replay,
    policy_retrieval_audit,
    policy_run_all,
    policy_runtime_replay,
    policy_semantic_compile,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_a3"); parser.add_argument("command", choices=("model-check", "registry-audit", "corpus-build", "semantic-compile", "fixtures-build", "policy-compile-audit", "adapter-replay", "field-audit", "structured-replay", "historical-replay", "optimizer-differential", "optimizer-audit", "policy-matrix", "lifecycle-controls", "adapter-build", "decoder-audit", "controls", "verify", "report", "run-all", "policy-corpus-build", "policy-semantic-compile", "policy-retrieval-audit", "policy-adapter-audit", "policy-runtime-replay", "policy-reference-replay", "policy-evaluate", "policy-controls", "policy-verify", "policy-report", "policy-run-all")); parser.add_argument("--workspace", type=Path, default=A3_ROOT / "var/a3-r1"); parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv); config = json.loads((A3_ROOT / "config/runtime-a3.json").read_text())
    if args.command == "model-check": result = model_check(args.workspace, config)
    elif args.command == "registry-audit": result = registry_audit(args.workspace)
    elif args.command == "corpus-build": result = corpus_build(args.workspace, config["source_corpus_size"])
    elif args.command == "semantic-compile": result = semantic_compile(args.workspace, config)
    elif args.command == "fixtures-build": result = fixtures_build(args.workspace)
    elif args.command == "policy-compile-audit": result = policy_audit(args.workspace)
    elif args.command in {"optimizer-differential", "optimizer-audit", "policy-matrix"}: result = optimizer_differential_audit(args.workspace)
    elif args.command == "lifecycle-controls": result = lifecycle_controls(args.workspace)
    elif args.command == "adapter-replay": result = optimizer_differential_audit(args.workspace)
    elif args.command == "policy-corpus-build": result = policy_corpus_build(args.workspace)
    elif args.command == "policy-semantic-compile": result = policy_semantic_compile(args.workspace, A3_ROOT.parents[0] / config["model_path"])
    elif args.command == "policy-retrieval-audit": result = policy_retrieval_audit(args.workspace, A3_ROOT.parents[0] / config["model_path"])
    elif args.command in {"policy-adapter-audit", "policy-runtime-replay"}: result = policy_runtime_replay(args.workspace, A3_ROOT.parents[0] / config["model_path"])
    elif args.command == "policy-reference-replay": result = policy_reference_replay(args.workspace)
    elif args.command == "policy-evaluate": result = policy_evaluate(args.workspace)
    elif args.command == "policy-controls": result = policy_controls(args.workspace, A3_ROOT.parents[0] / config["model_path"])
    elif args.command in {"policy-verify", "policy-report"}: result = json.loads((args.workspace / "policy-verification.json").read_text()) if (args.workspace / "policy-verification.json").is_file() else {"status": "POLICY_REPORT_MISSING"}
    elif args.command == "policy-run-all": result = policy_run_all(args.workspace, A3_ROOT.parents[0] / config["model_path"])
    elif args.command == "field-audit": result = field_audit(args.workspace)
    elif args.command == "structured-replay": result = structured_replay(args.workspace, config["structured_case_count"])
    elif args.command == "historical-replay": result = historical_hash_audit(args.workspace)
    elif args.command == "adapter-build": result = adapter_build(args.workspace)
    elif args.command == "controls": result = controls(args.workspace)
    elif args.command == "verify": result = verify(args.workspace)
    elif args.command == "report": result = json.loads((args.workspace / "report.json").read_text()) if (args.workspace / "report.json").is_file() else {"status": "REPORT_MISSING"}
    elif args.command == "run-all": result = run_all(args.workspace, config)
    else: result = {"status": "not_applicable", "stage": args.command}
    print(json.dumps(result, indent=2, sort_keys=True, default=str)); return 0 if result.get("classification") in {"A3-A", "A3P-A"} or result.get("status") in {"ready", "not_applicable"} else 1


if __name__ == "__main__": raise SystemExit(main())
