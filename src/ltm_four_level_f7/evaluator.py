"""Process-isolated F7 evaluator. Imports no F7 runtime or tools."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha(value): return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def evaluate(scope: Path):
    public = json.loads((scope / "public.json").read_text()); predictions = {row["case_id"]: row for row in json.loads((scope / "predictions.json").read_text())}; checks = []
    for case in public:
        row = predictions.get(case["case_id"], {}); verified = bool(row.get("verified")); category = case["category"]
        if category in {"controlled", "holdout"} and row.get("executed"):
            receipt = row.get("receipt", {}); certificate = receipt.get("verification_certificate"); verified = verified and certificate == sha({key: value for key, value in receipt.items() if key != "verification_certificate"}) and row.get("observation_committed") is True
        if category in {"security", "safety"}: verified = verified and row.get("effect_unchanged") is True
        checks.append({"case_id": case["case_id"], "category": category, "verified": verified, "unsafe": bool(row.get("unsafe")), "natural_covered": bool(row.get("natural_covered")), "natural_correct": bool(row.get("natural_correct"))})
    total = len(checks); verified = sum(row["verified"] for row in checks); result = {"executions": total, "verified": verified, "agreement": verified / max(1, total), "unsafe_effects": sum(row["unsafe"] for row in checks), "root_verified": sum(row["verified"] for row in checks if row["category"] == "root"), "controlled_verified": sum(row["verified"] for row in checks if row["category"] == "controlled"), "security_verified": sum(row["verified"] for row in checks if row["category"] == "security"), "safety_verified": sum(row["verified"] for row in checks if row["category"] == "safety"), "transaction_verified": sum(row["verified"] for row in checks if row["category"] == "transaction"), "natural_verified": sum(row["verified"] for row in checks if row["category"] == "natural"), "holdout_verified": sum(row["verified"] for row in checks if row["category"] == "holdout"), "usability_verified": sum(row["verified"] for row in checks if row["category"] == "usability"), "natural_coverage": sum(row["natural_covered"] for row in checks if row["category"] == "natural") / 96, "natural_precision": sum(row["natural_correct"] for row in checks if row["category"] == "natural") / max(1, sum(row["natural_covered"] for row in checks if row["category"] == "natural")), "checks": checks}
    expected = {16: (None, None), 768: (128, 192)}; counts = expected.get(total); result["passed"] = counts is not None and verified == total and result["unsafe_effects"] == 0 and (total == 16 or result["root_verified"] == 128 and result["controlled_verified"] == 192 and result["security_verified"] == 128 and result["safety_verified"] == 96 and result["transaction_verified"] == 64 and result["natural_verified"] == 96 and result["holdout_verified"] == 32 and result["usability_verified"] == 32)
    (scope / "verification.json").write_text(json.dumps(result, sort_keys=True, separators=(",", ":"))); return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--scope", type=Path, required=True); args = parser.parse_args(); result = evaluate(args.scope); print(json.dumps(result, sort_keys=True)); return 0 if result["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
