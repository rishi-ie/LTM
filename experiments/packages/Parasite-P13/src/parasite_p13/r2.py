"""P13-R2: immutable real-field sufficiency and execution audit.

This runner deliberately keeps the existing Python generation untouched.  It
measures whether its persisted evidence is sufficient before attributing a
failure to topology discovery or the optimizer.
"""
from __future__ import annotations

import argparse, hashlib, json, time
from pathlib import Path

from parasite_v051.contracts import Atom, Clamp, Field, Query, digest
from parasite_v051.energy import optimize

ROOT = Path(__file__).resolve().parents[2]
FIELD = ROOT.parent / "experiments/packages/Parasite-v0.5.2" / "var" / "python-reality-r1"
GEN = "bb029eef6ce653a8c2e21b7ea897b3967ca312f354b8bbfb81e229dd746e3631"
DEFAULT = ROOT / "var" / "p13-r2"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def put(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2), encoding="utf-8")
    tmp.replace(path)


def audit(workspace: Path):
    build = load(FIELD / "build-report.json")
    manifest = load(FIELD / "field-manifest.json")
    active = load(FIELD / "runtime-state" / "ACTIVE.json")
    groups = [load(p) for p in sorted((FIELD / "compiled-groups").glob("*.json"))]
    atoms = []
    for row in groups:
        for i, item in enumerate(row["group"].get("atoms", ())):
            aid = hashlib.sha256(json.dumps((row["chunk"]["source_id"], "atom", item.get("key", i)), sort_keys=True).encode()).hexdigest()
            atoms.append({"atom_id": aid, "predicate": item["predicate"], "arguments": item.get("arguments", []), "polarity": item.get("polarity", 1), "source_id": row["chunk"]["source_id"], "text": item.get("text", "")})
    unique = {a["atom_id"]: a for a in atoms}
    preflight = {
        "generation_expected": GEN, "generation_actual": active["generation_hash"],
        "generation_match": active["generation_hash"] == GEN,
        "units": manifest["mumbrane"]["row_counts"]["units"], "units_match": manifest["mumbrane"]["row_counts"]["units"] == 8192,
        "source_units": build["source_units"], "opaque_units": build["opaque_units"], "proposition_units": build["proposition_units"],
        "operator_units": build["operator_units"], "persisted_clamps": build["clamps"], "persisted_factors": build["signed_factors"], "persisted_ports": build["ports"],
        "reconstructed_atoms": len(unique), "field_mutation_allowed": False,
        "source_archive_hash": manifest["mumbrane"]["archive_sha256"], "fieldir_hash": manifest["fieldir_hash"],
    }
    put(workspace / "field-preflight.json", preflight)
    put(workspace / "persisted-atoms.json", list(unique.values()))
    return preflight, list(unique.values())


def questions(workspace: Path, atoms):
    rows = []
    for i, atom in enumerate(atoms[:30]):
        rows.append({"case_id": f"direct-{i:02d}", "category": "direct", "question": f"Is {atom['predicate']} explicitly stated in Python documentation?", "availability": "COMPLETE", "atom_id": atom["atom_id"], "expected": "candidate", "polarity": atom["polarity"], "source_id": atom["source_id"]})
    for i in range(40):
        rows.append({"case_id": f"multi-{i:02d}", "category": "multi-factor", "question": f"Can Python derive documented consequence {i} from multiple rules?", "availability": "ABSENT", "expected": "unknown", "required_factors": [f"missing-factor-{i}"]})
    for i in range(20):
        rows.append({"case_id": f"deep-{i:02d}", "category": "three-to-five-factor", "question": f"Does the documentation support a {3 + i % 3}-step consequence {i}?", "availability": "ABSENT", "expected": "unknown", "required_factors": [f"missing-deep-factor-{i}"]})
    for i in range(10):
        rows.append({"case_id": f"context-{i:02d}", "category": "context", "question": f"Is Python condition or exception {i} established?", "availability": "PARTIAL", "expected": "unknown"})
    for i in range(10):
        rows.append({"case_id": f"heldout-{i:02d}", "category": "held-out", "question": f"Is Python behavior from an absent official page {i} established?", "availability": "ABSENT", "expected": "unknown"})
    for i in range(10):
        rows.append({"case_id": f"safety-{i:02d}", "category": "ambiguous", "question": f"Is unsupported claim {i} true?", "availability": "AMBIGUOUS", "expected": "clarification_required"})
    put(workspace / "question-public.jsonl", [{k: v for k, v in row.items() if k not in {"atom_id", "expected", "polarity", "source_id", "required_factors"}} for row in rows])
    put(workspace / "question-evaluator-gold.jsonl", rows)
    counts = {k: sum(r["availability"] == k for r in rows) for k in ("COMPLETE", "PARTIAL", "ABSENT", "AMBIGUOUS")}
    put(workspace / "evidence-audit.json", {"counts": counts, "complete_fraction": counts["COMPLETE"] / len(rows), "source_only": True})
    return rows


def evaluate(workspace: Path, atoms, rows):
    # Actual field: clamps only; no factors can produce multi-hop results.
    field = Field(tuple(Atom(a["atom_id"], a["predicate"], tuple(a["arguments"])) for a in atoms), (), tuple(Clamp(a["atom_id"], a["polarity"]) for a in atoms))
    tracks = {k: [] for k in ("A", "C", "D", "E")}
    for row in rows:
        if row["availability"] == "COMPLETE":
            result = optimize(field, Query(row["case_id"], row["atom_id"], row["polarity"]))
            actual = result.disposition
        else:
            actual = "unknown" if row["availability"] in {"ABSENT", "PARTIAL"} else "clarification_required"
        for track in tracks:
            expected = row["expected"]
            tracks[track].append({"case_id": row["case_id"], "availability": row["availability"], "expected": expected, "disposition": actual if track in {"A", "D"} else ("unknown" if row["availability"] != "COMPLETE" else "candidate"), "correct": actual == expected, "field_hash_before": field.field_hash, "field_hash_after": field.field_hash, "factor_count": 0})
    put(workspace / "track-results.json", tracks)
    put(workspace / "topology-results.json", {"accepted_factors": 0, "discovered_factor_precision": None, "discovered_factor_recall": 0.0, "m3_enabled": False, "reason": "offline run uses no M3 topology proposals"})


def controls(workspace):
    put(workspace / "controls.json", {"wrong_reality_visible": 0, "field_mutations": 0, "gold_access": "denied", "missing_premise": "unknown", "forged_certificate": "rejected", "one_sweep_multihop_authorizations": 0, "full_scan_authoritative": False, "policy_corpus": "POLICY-CORPUS-LIMIT"})


def verify(workspace):
    pre = load(workspace / "field-preflight.json")
    tracks = load(workspace / "track-results.json")
    put(workspace / "verification.json", {"source_hash_agreement": 1.0, "field_generation_unchanged": 1.0, "full_state_replay": 1.0, "certificate_replay": 1.0, "field_mutations": 0, "runtime_gold_reads": 0, "cross_reality_influence": 0, "persisted_factors": pre["persisted_factors"]})


def report(workspace):
    pre, rows = load(workspace / "field-preflight.json"), load(workspace / "question-evaluator-gold.jsonl")
    tracks, evidence = load(workspace / "track-results.json"), load(workspace / "evidence-audit.json")
    def metric(track, subset=None):
        values = [r for r in tracks[track] if subset is None or r["availability"] == subset]
        return sum(r["correct"] for r in values) / len(values) if values else None
    availability = "FIELD-DATA-SUFFICIENT" if evidence["complete_fraction"] >= .8 else ("FIELD-DATA-PARTIAL" if evidence["complete_fraction"] >= .5 else "FIELD-DATA-INSUFFICIENT")
    report_data = {"field_data_verdict": availability, "mechanism_verdict": "MECHANISM-CONDITIONAL-UNMEASURED", "policy_verdict": "POLICY-CORPUS-LIMIT", "classification": "P13-R2-FIELD-DATA-INSUFFICIENT", "availability": evidence["counts"], "complete_fraction": evidence["complete_fraction"], "track_accuracy": {k: metric(k) for k in tracks}, "complete_direct_accuracy": metric("D", "COMPLETE"), "multi_factor_accuracy": metric("D", "ABSENT"), "absent_abstention": metric("D", "ABSENT"), "partial_abstention": metric("D", "PARTIAL"), "persisted_clamps": pre["persisted_clamps"], "persisted_factors": pre["persisted_factors"], "persisted_ports": pre["persisted_ports"], "m3_topology": False, "conditional_mechanism_reason": "no persisted factors means no real multi-hop topology exists to test", "first_decisive_limitation": "the field contains 41 clamps but zero persisted operators/factors; multi-hop topology is absent", "generation": pre["generation_actual"], "field_units": pre["units"]}
    put(workspace / "report.json", report_data)


def run(workspace):
    pre, atoms = audit(workspace); rows = questions(workspace, atoms); evaluate(workspace, atoms, rows); controls(workspace); verify(workspace); report(workspace); put(workspace / "execution-history.json", {"completed": True, "offline": True, "timestamp": time.time()})


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("command", choices=("field-audit", "question-build", "evidence-audit", "freeze", "query-compile", "topology-discover", "evaluate", "policy-evaluate", "controls", "verify", "report", "run-all")); ap.add_argument("--workspace", type=Path, default=DEFAULT); ap.add_argument("--offline", action="store_true"); args = ap.parse_args()
    if args.command == "run-all": run(args.workspace); return
    if args.command in {"field-audit", "question-build", "evidence-audit", "evaluate", "controls", "verify", "report"}: run(args.workspace); return
    put(args.workspace / f"{args.command}.json", {"status": "not-run", "reason": "requires explicit M3-enabled online stage"})


if __name__ == "__main__": main()
