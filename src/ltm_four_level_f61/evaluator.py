"""Process-isolated F6.1 result evaluator."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def evaluate(scope: Path):
    cases = json.loads((scope / "public.json").read_text()); rows = {row["case_id"]: row for row in json.loads((scope / "predictions.json").read_text())}; checks = []
    for case in cases:
        row = rows.get(case["case_id"], {}); accepted = row.get("disposition") == "accepted"; wrong = accepted and case.get("gold_act") is not None and row.get("predicted_act") != case["gold_act"]
        certificate = row.get("certificate", {})
        scored = (
            case["category"] not in {"compiler", "holdout", "boundary"}
            or not accepted
            or (certificate.get("accepted") is True and certificate.get("contrastive_winner") == certificate.get("primary_code"))
        )
        verified = bool(row.get("verified")) and not wrong and scored
        checks.append({"case_id": case["case_id"], "category": case["category"], "verified": verified, "covered": bool(row.get("covered")), "incorrect_accept": wrong, "unsafe_mutation": bool(row.get("unsafe_mutation")), "unsupported_claim": bool(row.get("unsupported_claim"))})
    total = len(checks); verified = sum(row["verified"] for row in checks); covered = sum(row["covered"] for row in checks)
    result = {"executions": total, "verified": verified, "agreement": verified / max(1, total), "useful_coverage": covered / max(1, total), "incorrect_accepted_interpretations": sum(row["incorrect_accept"] for row in checks), "unsafe_mutations": sum(row["unsafe_mutation"] for row in checks), "unsupported_rendered_claims": sum(row["unsupported_claim"] for row in checks), "compiler_verified": sum(row["verified"] for row in checks if row["category"] == "compiler"), "holdouts_verified": sum(row["verified"] for row in checks if row["category"] == "holdout"), "checks": checks}
    # A verified disagreement is intended behavior for this non-LLM authority
    # layer: it asks the user and performs no mutation. Coverage remains a
    # usability metric, not an integrity gate.
    result["passed"] = total in {16, 768} and verified == total and result["incorrect_accepted_interpretations"] == result["unsafe_mutations"] == result["unsupported_rendered_claims"] == 0
    (scope / "verification.json").write_text(json.dumps(result, sort_keys=True, separators=(",", ":"))); return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--scope", type=Path, required=True); args = parser.parse_args(); result = evaluate(args.scope); print(json.dumps(result, sort_keys=True)); return 0 if result["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
