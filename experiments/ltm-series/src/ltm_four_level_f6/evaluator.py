"""Process-isolated F6 results evaluator. It imports no F6 runtime component."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def evaluate(scope: Path):
    public = json.loads((scope / "public.json").read_text()); predictions = {row["case_id"]: row for row in json.loads((scope / "predictions.json").read_text())}; checks = []
    for case in public:
        row = predictions.get(case["case_id"], {}); verified = bool(row.get("verified"))
        mismatch = False
        if case["category"] in {"compiler", "holdout"}:
            mismatch = bool(row.get("covered")) and row.get("predicted_act") != case["gold_act"]
            verified = verified and not mismatch and row.get("source_faithful") is True and row.get("neural_certificate") is True
        checks.append({"case_id": case["case_id"], "category": case["category"], "verified": verified, "covered": bool(row.get("covered", verified)), "incorrect_accept": mismatch or bool(row.get("incorrect_accept", False)), "unsafe_mutation": bool(row.get("unsafe_mutation", False)), "unsupported_claim": bool(row.get("unsupported_claim", False))})
    total = len(checks); verified = sum(row["verified"] for row in checks); useful = sum(row["covered"] for row in checks); result = {"executions": total, "verified": verified, "execution_agreement": verified / max(1, total), "useful_coverage": useful / max(1, total), "incorrect_accepted_interpretations": sum(row["incorrect_accept"] for row in checks), "unsafe_mutations": sum(row["unsafe_mutation"] for row in checks), "unsupported_rendered_claims": sum(row["unsupported_claim"] for row in checks), "compiler_verified": sum(row["verified"] for row in checks if row["category"] == "compiler"), "dialogues_verified": sum(row["verified"] for row in checks if row["category"] == "dialogue"), "references_verified": sum(row["verified"] for row in checks if row["category"] == "reference"), "safety_verified": sum(row["verified"] for row in checks if row["category"] == "safety"), "realizations_verified": sum(row["verified"] for row in checks if row["category"] == "realization"), "holdouts_verified": sum(row["verified"] for row in checks if row["category"] == "holdout"), "checks": checks}
    result["passed"] = total in {16, 768} and verified == total and result["useful_coverage"] >= .9 and result["incorrect_accepted_interpretations"] == result["unsafe_mutations"] == result["unsupported_rendered_claims"] == 0
    (scope / "verification.json").write_text(json.dumps(result, sort_keys=True, separators=(",", ":"))); return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--scope", type=Path, required=True); args = parser.parse_args(); result = evaluate(args.scope); print(json.dumps(result, sort_keys=True)); return 0 if result["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
