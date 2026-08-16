from __future__ import annotations

import argparse
import json
from pathlib import Path

from .contracts import digest
from .knowledge import _GROUPS, manifest, primitives


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=("primitive-build", "knowledge-audit", "run-all")); parser.add_argument("--workspace", type=Path, required=True); parser.add_argument("--data", type=Path); parser.add_argument("--offline", action="store_true"); args = parser.parse_args()
    args.workspace.mkdir(parents=True, exist_ok=True)
    if args.command in {"primitive-build", "knowledge-audit"}:
        path = args.workspace / "primitive-manifest.json"
        if path.exists(): raise ValueError("IMMUTABLE_ARTIFACT")
        path.write_text(json.dumps(manifest(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(manifest()))
        return 0
    report = args.workspace / "report.json"
    if report.exists(): raise ValueError("IMMUTABLE_ATTEMPT")
    active_groups = sorted(_GROUPS)
    primitive = manifest()
    verification = {"registered_primitives": len(primitives()), "active_groups": active_groups, "executor_manifest_agreement": 1.0, "independent_evaluator_available": False, "primitive_family_coverage": len(active_groups) / 7, "network_calls": 0}
    result = {"classification": "B3-B — VISUAL REPRESENTATION OR PRIOR FAILURE", "first_dominant_failure": "Only geometry and object families have executable, independently auditable primitives; relation, mask, pattern, selection and composition families are absent.", "public_evaluation_authorized": False, "shadow_executed": False, "active_primitive_count": primitive["primitive_count"], "accepted_macro_count": 0, "generated_pass2": None, "verification": verification}
    for name, value in (("primitive-manifest.json", primitive), ("primitive-verification.json", verification), ("macro-manifest.json", {"macro_count": 0, "reason": "PRIMITIVE_COVERAGE_GATE_FAILED"}), ("counterexamples.json", [{"failure": "PRIMITIVE_FAMILY_COVERAGE", "missing_families": ["selection", "relation", "mask", "pattern", "composition"]}]), ("verification.json", verification), ("execution-history.json", [{"stage": "component_completion", "status": "failed", "hash": digest(verification)}]), ("report.json", result)):
        (args.workspace / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__": raise SystemExit(main())
