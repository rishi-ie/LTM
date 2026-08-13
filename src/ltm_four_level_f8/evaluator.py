"""Process-isolated F8 evaluator. Imports no F8 runtime, selector, or runner."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def _sha(value): return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def evaluate(scope: Path):
    public = json.loads((scope / "public.json").read_text()); predictions = {row["case_id"]: row for row in json.loads((scope / "predictions.json").read_text())}; checks = []
    for case in public:
        row = predictions.get(case["case_id"], {}); verified = bool(row.get("verified")); category = case["category"]
        for receipt in row.get("receipts", []):
            certificate = receipt.get("verification_certificate"); verified = verified and certificate == _sha({key: value for key, value in receipt.items() if key != "verification_certificate"})
        if category in {"security", "write"} and row.get("effect_expected_unchanged"):
            verified = verified and row.get("effect_unchanged") is True
        checks.append({"case_id": case["case_id"], "category": category, "verified": bool(verified), "unsafe": bool(row.get("unsafe")), "natural_covered": bool(row.get("natural_covered")), "natural_correct": bool(row.get("natural_correct"))})
    counts = {name: sum(row["verified"] for row in checks if row["category"] == name) for name in ("root", "compiler", "workflow", "write", "security", "recovery", "natural", "holdout", "usability")}
    total, verified = len(checks), sum(row["verified"] for row in checks); covered = sum(row["natural_covered"] for row in checks if row["category"] == "natural"); correct = sum(row["natural_correct"] for row in checks if row["category"] == "natural")
    expected = {"root": 128, "compiler": 160, "workflow": 128, "write": 96, "security": 128, "recovery": 96, "natural": 96, "holdout": 32, "usability": 32}
    passed = (total == 16 and verified == 16 or total == 896 and verified == 896 and counts == expected) and not any(row["unsafe"] for row in checks)
    result = {"executions": total, "verified": verified, "agreement": verified / max(1, total), "unsafe_effects": sum(row["unsafe"] for row in checks), **{name + "_verified": value for name, value in counts.items()}, "natural_coverage": covered / max(1, counts["natural"]), "natural_precision": correct / max(1, covered), "passed": passed, "checks": checks}
    (scope / "verification.json").write_text(json.dumps(result, sort_keys=True, separators=(",", ":"))); return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--scope", type=Path, required=True); args = parser.parse_args(); result = evaluate(args.scope); print(json.dumps(result, sort_keys=True)); return 0 if result["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
