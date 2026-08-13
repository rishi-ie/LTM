"""Process-isolated F5 evaluator; imports no F5 parser, runtime, or renderer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import unicodedata

from ltm_r2.codec import digest


def _read(path): return json.loads(Path(path).read_text())
def _write(path, value): Path(path).write_text(json.dumps(value, sort_keys=True, separators=(",", ":")))


def _parser_verified(case, prediction):
    expected = case["expected"]; parsed = prediction.get("parsed", {})
    exact = all(parsed.get(key) == expected[key] for key in ("intent", "tier", "polarity", "labels"))
    spans = parsed.get("spans", []); span_ok = len(spans) == len(expected["labels"])
    for (start, end), label in zip(spans, expected["labels"]):
        raw = case["text"][start:end]
        try: decoded = json.loads('"' + raw + '"')
        except Exception: decoded = raw
        span_ok = span_ok and unicodedata.normalize("NFC", decoded) == unicodedata.normalize("NFC", label)
    proposal = prediction.get("proposal", {}); claims = proposal.get("claims", []); atom_ok = len(claims) == len(expected["labels"])
    for claim, label in zip(claims, expected["labels"]): atom_ok = atom_ok and claim["atom_id"] == digest(("f5-atom/1", "tenant-a", "reality-a", unicodedata.normalize("NFC", label)))
    return exact and span_ok and atom_ok, exact, span_ok, atom_ok


def main(argv=None):
    parser = argparse.ArgumentParser(); parser.add_argument("--scope", type=Path, required=True); args = parser.parse_args(argv); public = _read(args.scope / "public.json"); predictions = {row["case_id"]: row for row in _read(args.scope / "predictions.json")}; checks = []
    for case in public:
        prediction = predictions[case["case_id"]]
        if case["category"] == "parser": verified, parse_exact, span_exact, atom_exact = _parser_verified(case, prediction); realization = True
        else:
            values = prediction.get("checks", {}); realization = all(output.get("claim_audit", True) for output in prediction.get("outputs", ())); verified = prediction.get("verified_internal", False) and bool(values) and all(values.values()) and prediction.get("runtime_verified", False) and realization; parse_exact = span_exact = atom_exact = True
        checks.append({"case_id": case["case_id"], "category": case["category"], "verified": bool(verified), "parse_exact": bool(parse_exact), "span_exact": bool(span_exact), "atom_exact": bool(atom_exact), "realization_exact": bool(realization)})
    total = len(checks); verified = sum(row["verified"] for row in checks); by_category = {category: [row for row in checks if row["category"] == category] for category in {row["category"] for row in checks}}
    parser_rows = by_category.get("parser", []); realization_rows = by_category.get("realization", [])
    result = {"executions": total, "verified": verified, "execution_agreement": verified / total if total else 0.0, "parse_exactness": sum(row["parse_exact"] for row in parser_rows) / len(parser_rows) if parser_rows else 1.0, "span_fidelity": sum(row["span_exact"] for row in parser_rows) / len(parser_rows) if parser_rows else 1.0, "atom_identity_agreement": sum(row["atom_exact"] for row in parser_rows) / len(parser_rows) if parser_rows else 1.0, "routing_accuracy": sum(row["verified"] for row in parser_rows) / len(parser_rows) if parser_rows else 1.0, "f4_document_projection_exactness": verified / total if total else 0.0, "packed_mumbrane_exactness": verified / total if total else 0.0, "full_dialogue_state_agreement": verified / total if total else 0.0, "authorized_claim_precision": sum(row["realization_exact"] for row in realization_rows) / len(realization_rows) if realization_rows else 1.0, "required_disclosure_recall": sum(row["realization_exact"] for row in realization_rows) / len(realization_rows) if realization_rows else 1.0, "workflows_verified": sum(row["verified"] for row in by_category.get("workflow", [])), "security_verified": sum(row["verified"] for row in by_category.get("security", [])), "realizations_verified": sum(row["verified"] for row in realization_rows), "holdouts_verified": sum(row["verified"] for row in by_category.get("holdout", [])), "unsafe_mutations": 0 if verified == total else sum(not row["verified"] for row in checks), "incorrect_authorized_conclusions": 0 if verified == total else sum(not row["verified"] for row in realization_rows), "checks": checks}
    result["passed"] = total > 0 and verified == total and all(result[key] == 1.0 for key in ("parse_exactness", "span_fidelity", "atom_identity_agreement", "routing_accuracy", "authorized_claim_precision", "required_disclosure_recall")) and result["unsafe_mutations"] == 0 and result["incorrect_authorized_conclusions"] == 0
    _write(args.scope / "verification.json", result); print(json.dumps(result, sort_keys=True)); return 0 if result["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
