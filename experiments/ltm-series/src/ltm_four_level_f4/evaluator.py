"""Separate-process F4 evaluator; imports no F4 compiler or runtime."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path

from ltm_r2.codec import digest

from .oracle import apply_document, clear_session, empty_model, evaluate, hashes, static_model, verify_packed


def _read(path): return json.loads(Path(path).read_text())
def _write(path, value): Path(path).write_text(json.dumps(value, sort_keys=True, separators=(",", ":")))


STATE_KEYS = ("identity", "disposition", "selected", "reason", "states", "trace", "support", "opposition", "tension", "contributors", "root_hash", "compiler_contract_hash", "optimizer_hash", "query_id", "session_id")


def _same(actual, expected): return all(digest(actual.get(key)) == digest(expected.get(key)) for key in STATE_KEYS)


def _revision(case, prediction):
    model = empty_model(); marked = {}; expected_outputs = []
    for step in case["steps"]:
        if step["action"] == "apply": apply_document(model, step["document"])
        elif step["action"] == "ask": expected_outputs.append(evaluate(case["root"], case["primary"], model, step["query"]))
        elif step["action"] == "mark_state": marked[step["name"]] = deepcopy(model)
        elif step["action"] == "clear": clear_session(model, step["session"])
        else: model = deepcopy(marked[step["name"]])
    actual_outputs = [event["output"] for event in prediction.get("events", ()) if event["action"] == "ask"]
    read_only = all(event.get("read_only", True) for event in prediction.get("events", ()) if event["action"] == "ask")
    packed = verify_packed(Path(prediction["runtime"]), case["root"], case["primary"], model)
    return len(actual_outputs) == len(expected_outputs) and all(_same(actual, expected) for actual, expected in zip(actual_outputs, expected_outputs)) and read_only and prediction.get("verified_internal", False) and packed, packed


def main(argv=None):
    parser = argparse.ArgumentParser(); parser.add_argument("--scope", type=Path, required=True); args = parser.parse_args(argv)
    public = _read(args.scope / "public.json"); predictions = {row["case_id"]: row for row in _read(args.scope / "predictions.json")}; checks = []
    for case in public:
        prediction = predictions[case["case_id"]]; category = case["category"]; packed = True
        if category == "invalid": verified = prediction.get("disposition") == "quarantine" and prediction.get("atomic", False)
        elif category == "revision": verified, packed = _revision(case, prediction)
        elif category == "lifecycle":
            verified = prediction.get("disposition") == "verified" and prediction.get("verified_internal", False)
            if case["mode"] != "corruption":
                model = static_model(case["documents"]); expected = evaluate(case["root"], case["primary"], model, case["query"]); verified = verified and _same(prediction.get("output", {}), expected); packed = verify_packed(Path(prediction["runtime"]), case["root"], case["primary"], model)
            else: packed = True
        else:
            model = static_model(case["documents"]); expected = evaluate(case["root"], case["primary"], model, case["query"]); packed = verify_packed(Path(prediction["runtime"]), case["root"], case["primary"], model)
            verified = _same(prediction.get("output", {}), expected) and prediction.get("query_read_only", False) and prediction.get("verified_internal", False) and packed
        checks.append({"case_id": case["case_id"], "category": category, "verified": bool(verified), "compiler_verified": bool(packed), "actual": prediction.get("disposition")})
    pair_cases = {}
    for case in public:
        if case.get("pair_id"): pair_cases.setdefault(case["pair_id"], []).append(case)
    pair_checks = []
    for pair_id, items in sorted(pair_cases.items()):
        a, b = sorted(items, key=lambda item: item["side"]); pa, pb = predictions[a["case_id"]], predictions[b["case_id"]]
        _, _, _, sections_a = hashes(a["root"]); _, _, _, sections_b = hashes(b["root"])
        topology_changed = digest(pa.get("projection_signatures")) != digest(pb.get("projection_signatures")); behavior_changed = digest(tuple(pa.get("output", {}).get(key) for key in ("disposition", "selected", "states"))) != digest(tuple(pb.get("output", {}).get(key) for key in ("disposition", "selected", "states")))
        expected = a["expected_change"]; causal = topology_changed if expected == "topology" else behavior_changed if expected == "behavior" else topology_changed and behavior_changed
        source_equal = pa.get("document_hashes") == pb.get("document_hashes") and digest(a["primary"]) == digest(b["primary"]) and digest(a["query"]) == digest(b["query"])
        changed = {name for name in sections_a if sections_a[name] != sections_b[name]}
        if a["family"] == "weight_coordinate": allowed = {"dimensions", "tier_contracts"}
        elif a["family"] in {"weight_authority", "weight_operator", "weight_port", "secondary_authority", "secondary_operator", "secondary_polarity"}: allowed = {"tier_contracts"}
        else: allowed = {"optimizer"}
        pair_checks.append({"pair_id": pair_id, "family": a["family"], "verified": source_equal and causal and changed == allowed})
    total = len(checks); verified = sum(row["verified"] for row in checks); causal_verified = sum(row["verified"] for row in pair_checks)
    eligible = [row for row in checks if not (row["category"] == "invalid" or row["case_id"].startswith("lifecycle-corruption"))]
    compiler_verified = sum(row["compiler_verified"] for row in eligible); revisions = [row for row in checks if row["category"] == "revision"]; holdouts = [row for row in checks if row["category"] == "holdout"]
    invalid = [row for row in checks if row["category"] == "invalid"]
    result = {"executions": total, "verified": verified, "execution_agreement": verified / total if total else 0.0, "causal_pairs": len(pair_checks), "causal_pairs_verified": causal_verified, "causal_accuracy": causal_verified / len(pair_checks) if pair_checks else 1.0, "compiler_output_exactness": compiler_verified / len(eligible) if eligible else 1.0, "runtime_full_state_agreement": verified / total if total else 0.0, "revision_workflows_verified": sum(row["verified"] for row in revisions), "holdouts_verified": sum(row["verified"] for row in holdouts), "invalid_accepts": sum(not row["verified"] for row in invalid), "incorrect_authorized_conclusions": sum(row["actual"] == "candidate" and not row["verified"] for row in checks), "checks": checks, "pair_checks": pair_checks}
    result["passed"] = result["execution_agreement"] == 1.0 and result["causal_accuracy"] == 1.0 and result["compiler_output_exactness"] == 1.0 and result["invalid_accepts"] == 0 and result["incorrect_authorized_conclusions"] == 0
    _write(args.scope / "verification.json", result); print(json.dumps(result, sort_keys=True)); return 0 if result["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())
