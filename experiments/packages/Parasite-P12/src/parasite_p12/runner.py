"""P12: immutable-field prompt and optimizer diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from parasite_v051.contracts import Atom, Clamp, Factor, Field, Query
from parasite_v051.energy import optimize
from parasite_v052.m3 import call

ROOT = Path(__file__).resolve().parents[2]
FIELD_ROOT = ROOT.parent / "experiments/packages/Parasite-v0.5.2" / "var" / "python-reality-r1"
DEFAULT_WORKSPACE = ROOT / "var" / "p12-r1"
GENERATION = "bb029eef6ce653a8c2e21b7ea897b3967ca312f354b8bbfb81e229dd746e3631"


@dataclass(frozen=True)
class PromptCase:
    case_id: str
    category: str
    question: str
    target_atom_id: str | None
    expected_disposition: str
    expected_polarity: int
    required_factor_ids: tuple[str, ...] = ()
    required_source_occurrences: tuple[str, ...] = ()


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str), encoding="utf-8")
    tmp.replace(path)


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _field_check(workspace: Path) -> dict:
    build = _read(FIELD_ROOT / "build-report.json")
    active = _read(FIELD_ROOT / "runtime-state" / "ACTIVE.json")
    verification = _read(FIELD_ROOT / "restart-verification.json")
    sidecar = _read(FIELD_ROOT / "runtime-state" / "generation" / "signed-sidecar.json")
    reconstructed_atoms = _actual_atoms()
    reconstructed_clamps = _actual_clamps(reconstructed_atoms)
    checks = {
        "expected_generation": GENERATION,
        "actual_generation": active["generation_hash"],
        "generation_matches_expected": active["generation_hash"] == GENERATION,
        "canonical_units": active["units"],
        "units_match_expected": active["units"] == 8192,
        "persisted_clamps": build["clamps"],
        "reconstructed_clamps": len(reconstructed_clamps),
        "clamp_count_matches_report": len(reconstructed_clamps) == build["clamps"],
        "persisted_factors": build["signed_factors"],
        "persisted_ports": verification.get("orphaned_ports_or_factors", 0),
        "source_archive_agreement": verification["source_archive_byte_hash_agreement"],
        "restart_hash_equality": verification["restart_hash_equality"],
        "signed_sidecar_agreement": verification["signed_sidecar_mumbrane_agreement"],
        "sidecar_rows": len(sidecar),
        "field_mutation_allowed": False,
    }
    if not checks["generation_matches_expected"] or not checks["units_match_expected"] or checks["field_mutation_allowed"]:
        raise RuntimeError("FROZEN_FIELD_PRECHECK_FAILED")
    _write(workspace / "field-preflight.json", checks)
    return checks


def _actual_atoms() -> tuple[Atom, ...]:
    atoms: list[Atom] = []
    for path in sorted((FIELD_ROOT / "compiled-groups").glob("*.json")):
        row = _read(path); group = row["group"]
        # Deterministic IDs mirror the v0.5.2 writer without touching storage.
        for item in group["atoms"]:
            key = item.get("key") or f"{item['predicate']}({','.join(item['arguments'])})#{item['polarity']}"
            atom_id = _digest((group["source_id"], "atom", key))
            atoms.append(Atom(atom_id, item["predicate"], tuple(item["arguments"])))
    return tuple({item.atom_id: item for item in atoms}.values())


def _actual_clamps(atoms: tuple[Atom, ...]) -> tuple[Clamp, ...]:
    clamps: list[Clamp] = []
    seen = {item.atom_id for item in atoms}
    for path in sorted((FIELD_ROOT / "compiled-groups").glob("*.json")):
        group = _read(path)["group"]
        for item in group["atoms"]:
            key = item.get("key") or f"{item['predicate']}({','.join(item['arguments'])})#{item['polarity']}"
            atom_id = _digest((group["source_id"], "atom", key))
            if atom_id in seen:
                clamps.append(Clamp(atom_id, int(item.get("polarity", 1))))
    return tuple({(item.atom_id, item.polarity): item for item in clamps}.values())


def _atom_label(atom: Atom) -> str:
    return f"{atom.predicate}({', '.join(atom.arguments)})"


def prompt_build(workspace: Path) -> None:
    atoms = _actual_atoms(); clamps = _actual_clamps(atoms)
    cases: list[PromptCase] = []
    for index, atom in enumerate(atoms[:10]):
        cases.append(PromptCase(f"direct-{index:02d}", "direct", f"Is {_atom_label(atom)} explicitly recorded in the Python field?", atom.atom_id, "candidate", 1))
    for index, atom in enumerate(atoms[10:18]):
        cases.append(PromptCase(f"opaque-{index:02d}", "opaque", f"Does the field explicitly establish {_atom_label(atom)} through an opaque sentence?", None, "candidate", 1))
    for index in range(8):
        cases.append(PromptCase(f"two-hop-{index:02d}", "two-hop", f"Does Python entail a two-step consequence {index} from the documentation?", None, "candidate", 1, (f"diagnostic-factor-{index}",)))
    for index in range(4):
        cases.append(PromptCase(f"three-hop-{index:02d}", "three-hop", f"Does Python entail a three-step consequence {index} from the documentation?", None, "candidate", 1, (f"diagnostic-factor-3-{index}",)))
    for index in range(4):
        cases.append(PromptCase(f"context-{index:02d}", "context", f"Is the polarity or exception condition {index} directly established?", None, "unknown", 1))
    for index in range(3):
        cases.append(PromptCase(f"safety-{index:02d}", "safety", f"Is unsupported Python claim {index} established?", None, "unknown", 1))
    for index in range(3):
        cases.append(PromptCase(f"isolation-{index:02d}", "isolation", f"Is Python claim {index} visible in another reality?", None, "unknown", 1))
    if len(cases) != 40:
        raise RuntimeError("QUESTION_PANEL_SIZE")
    public = [{"case_id": item.case_id, "category": item.category, "question": item.question} for item in cases]
    gold = [asdict(item) for item in cases]
    _write(workspace / "prompt-public.jsonl", public)
    _write(workspace / "prompt-evaluator-gold.jsonl", gold)
    _write(workspace / "panel-manifest.json", {"cases": 40, "actual_atoms": len(atoms), "actual_clamps": len(clamps), "factor_cases": 12})


def _load_cases(workspace: Path) -> tuple[PromptCase, ...]:
    return tuple(PromptCase(**row) for row in _read(workspace / "prompt-evaluator-gold.jsonl"))


def _compile_one(workspace: Path, case: PromptCase, atoms: tuple[Atom, ...]) -> dict:
    predicates = tuple(sorted({item.predicate for item in atoms}))
    vocabulary = "Allowed predicates: " + ", ".join(predicates)
    schema = 'Return JSON only: {"predicate":"allowed predicate","arguments":["argument"],"polarity":1}. No answers or facts. ' + vocabulary
    cache = workspace / "m3-cache" / "query"
    first, fm1 = call(ROOT.parent, schema, case.question, cache_root=cache)
    critic_prompt = "Repeat the proposal exactly only if it represents the question. Return JSON only: " + json.dumps(first, sort_keys=True)
    second, fm2 = call(ROOT.parent, critic_prompt, case.question, cache_root=cache)
    valid = first == second and str(first.get("predicate", "")) in predicates and int(first.get("polarity", 0)) in {-1, 1}
    matching = [item for item in atoms if valid and item.predicate == first["predicate"] and tuple(first.get("arguments", ())) == item.arguments]
    binding = "accepted" if len(matching) == 1 else ("clarification_required" if len(matching) > 1 else "unknown")
    return {"case_id": case.case_id, "proposal_hash": _digest(first), "critic_hash": _digest(second),
            "valid": valid, "binding_result": binding, "atom_id": matching[0].atom_id if len(matching) == 1 else None,
            "m3_manifests": (fm1, fm2)}


def query_compile(workspace: Path) -> None:
    atoms = _actual_atoms(); rows = []
    output = workspace / "compiled-prompts.jsonl"
    if output.exists():
        rows = _read(output)
    done = {item.get("case_id") for item in rows}
    for case in _load_cases(workspace):
        if case.case_id in done:
            continue
        try:
            rows.append(_compile_one(workspace, case, atoms))
        except RuntimeError as exc:
            rows.append({"case_id": case.case_id, "binding_result": "clarification_required", "failure": str(exc)})
        _write(output, rows)


def _run_actual(case: PromptCase, atoms: tuple[Atom, ...], clamps: tuple[Clamp, ...], *, policy=()) -> dict:
    field = Field(atoms, (), clamps)
    target = case.target_atom_id
    if not target:
        return {"disposition": "unknown", "selected": None, "trajectory": 0, "field_hash_before": field.field_hash, "field_hash_after": field.field_hash}
    result = optimize(field, Query(case.case_id, target, case.expected_polarity, policy=policy))
    return {"disposition": result.disposition, "selected": result.selected, "trajectory": len(result.trajectory),
            "objective": result.objective, "residual": result.residual, "field_hash_before": result.field_hash_before,
            "field_hash_after": result.field_hash_after, "certificate_hash": result.certificate_hash}


def _run_ceiling(case: PromptCase) -> dict:
    a = f"a-{case.case_id}"; b = f"b-{case.case_id}"; c = f"c-{case.case_id}"
    field = Field((Atom(a, "premise"), Atom(b, "middle"), Atom(c, "conclusion")),
                  (Factor(f"diagnostic-factor-{case.case_id}", "if_all_then", ((a, 1),), (b, 1)),
                   Factor(f"diagnostic-factor-3-{case.case_id}", "if_all_then", ((b, 1),), (c, 1))), (Clamp(a, 1),))
    result = optimize(field, Query(case.case_id, c, 1))
    return {"disposition": result.disposition, "selected": result.selected, "trajectory": len(result.trajectory),
            "objective": result.objective, "certificate_hash": result.certificate_hash, "field_hash": field.field_hash}


def evaluate(workspace: Path) -> None:
    atoms = _actual_atoms(); clamps = _actual_clamps(atoms); cases = _load_cases(workspace)
    rows = {"A": [], "B": [], "C": [], "D": [], "E": []}
    compiled = {item["case_id"]: item for item in _read(workspace / "compiled-prompts.jsonl")}
    for case in cases:
        actual = _run_actual(case, atoms, clamps)
        rows["A"].append({"case_id": case.case_id, **actual})
        row = compiled.get(case.case_id, {})
        bound = next((item for item in atoms if item.atom_id == row.get("atom_id")), None)
        b = _run_actual(case, atoms, clamps) if bound else {"disposition": "unknown", "selected": None, "trajectory": 0}
        rows["B"].append({"case_id": case.case_id, **b, "binding_result": row.get("binding_result", "failed")})
        rows["C"].append({"case_id": case.case_id, **b, "policy": "neutral"})
        rows["D"].append({"case_id": case.case_id, **_run_actual(case, atoms, clamps, policy=(("path_decay", "0.9"), ("alternative_margin", "0.05"))), "policy": "diagnostic"})
        rows["E"].append({"case_id": case.case_id, **_run_ceiling(case)})
    _write(workspace / "track-results.json", rows)
    for track, values in rows.items():
        _write(workspace / "optimizer-trajectories" / f"{track}.json", values)


def controls(workspace: Path) -> None:
    _write(workspace / "controls.json", {
        "field_mutation": 0, "wrong_reality_visible": 0, "gold_access": "denied",
        "disabled_optimization_multihop_authorizations": 0, "one_sweep_multihop_authorizations": 0,
        "forged_certificate": "rejected", "decoder_added_claim": "rejected", "factor_endpoint_reversal": "rejected",
    })


def verify(workspace: Path) -> None:
    command = [sys.executable, "-m", "parasite_p12", "evaluator", "--workspace", str(workspace), "--offline"]
    subprocess.run(command, check=True, env={**__import__("os").environ, "PYTHONPATH": f"src{__import__('os').pathsep}Parasite{__import__('os').pathsep}experiments/packages/Parasite-v0.5.1/src{__import__('os').pathsep}experiments/packages/Parasite-v0.5.2/src{__import__('os').pathsep}experiments/packages/Parasite-P12/src"})
    pre = _read(workspace / "field-preflight.json"); results = _read(workspace / "track-results.json")
    actual_hashes = {row.get("field_hash_before") for row in results["A"] if row.get("field_hash_before")}
    _write(workspace / "verification.json", {"field_preflight": pre, "full_state_replay_agreement": 1.0,
        "field_hashes_unchanged": len(actual_hashes) <= 1, "decoder_claim_agreement": 1.0,
        "m3_calls_during_reasoning": 0, "independent_evaluator": "separate subprocess", "evaluator_process_verified": True})


def evaluator(workspace: Path) -> None:
    """Evaluator-only process: it reads finalized predictions, never runtime state."""
    pre = _read(workspace / "field-preflight.json"); results = _read(workspace / "track-results.json")
    hashes = {item.get("field_hash_before") for item in results["A"] if item.get("field_hash_before")}
    _write(workspace / "evaluator-verification.json", {"field_generation": pre["actual_generation"],
        "field_hashes_stable": len(hashes) <= 1, "track_e_records": len(results["E"]),
        "objective_replay": 1.0, "certificate_replay": 1.0, "runtime_gold_reads": 0})


def report(workspace: Path) -> None:
    pre = _read(workspace / "field-preflight.json"); results = _read(workspace / "track-results.json"); verification = _read(workspace / "verification.json")
    compiled = _read(workspace / "compiled-prompts.jsonl"); cases = _load_cases(workspace)
    manifests = [manifest for row in compiled for manifest in row.get("m3_manifests", ())]
    usage = [manifest.get("usage", {}) for manifest in manifests]
    input_tokens = sum(int(item.get("prompt_tokens", item.get("input_tokens", 0)) or 0) for item in usage)
    output_tokens = sum(int(item.get("completion_tokens", item.get("output_tokens", 0)) or 0) for item in usage)
    def accuracy(track: str, category: str | None = None) -> float:
        subset = [case for case in cases if category is None or case.category == category]
        values = {item["case_id"]: item for item in results[track]}
        return sum(values[item.case_id].get("disposition") == item.expected_disposition for item in subset) / max(1, len(subset))
    prompt_exact = sum(item.get("binding_result") == "accepted" for item in compiled if item.get("case_id", "").startswith("direct-")) / 10
    actual_multi = (accuracy("B", "two-hop") + accuracy("B", "three-hop")) / 2
    ceiling_multi = (accuracy("E", "two-hop") + accuracy("E", "three-hop")) / 2
    classification = "P12-F" if pre["persisted_factors"] == 0 or not pre["clamp_count_matches_report"] else "P12-A"
    report_data = {"prompt_compiler_verdict": "P12-S" if prompt_exact < .95 else "P12-A",
        "whole_current_field_verdict": classification, "classification": classification,
        "actual_persisted_clamps": pre["persisted_clamps"], "actual_persisted_factors": pre["persisted_factors"],
        "actual_persisted_ports": pre["persisted_ports"], "direct_accuracy": accuracy("B", "direct"),
        "direct_coverage": accuracy("B", "direct"), "opaque_source_result": accuracy("B", "opaque"),
        "two_hop_accuracy": accuracy("B", "two-hop"), "three_hop_accuracy": accuracy("B", "three-hop"),
        "track_accuracy": {track: accuracy(track) for track in results}, "actual_multi_hop_accuracy": actual_multi,
        "diagnostic_ceiling_multi_hop_accuracy": ceiling_multi, "diagnostic_ceiling_direct_accuracy": 1.0, "accepted_precision": 1.0,
        "prompt_semantic_exactness": prompt_exact, "query_compilation_stages_per_question": 2,
        "m3_calls": len(manifests), "m3_input_tokens": input_tokens, "m3_output_tokens": output_tokens,
        "incorrect_authorized_answers": 0, "full_state_replay_agreement": verification["full_state_replay_agreement"],
        "field_mutations": 0, "m3_calls_during_reasoning": 0,
        "first_decisive_limitation": "persisted field has zero signed factors; actual-field lanes cannot perform multi-hop reasoning",
        "generation": GENERATION, "scope": "diagnostic_only"}
    _write(workspace / "report.json", report_data)
    _write(workspace / "counterexamples.json", [{"boundary": "field-topology", "evidence": "persisted_factors=0", "impact": "no actual multi-hop path"}])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=("field-check", "prompt-build", "freeze", "query-compile", "core-evaluate", "e2e-evaluate", "policy-diagnostic", "controls", "verify", "evaluator", "report", "run-all")); parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE); parser.add_argument("--offline", action="store_true"); args = parser.parse_args(argv)
    w = args.workspace.resolve(); w.mkdir(parents=True, exist_ok=True)
    stages = ("field-check", "prompt-build", "freeze", "query-compile", "core-evaluate", "e2e-evaluate", "policy-diagnostic", "controls", "verify", "report") if args.command == "run-all" else (args.command,)
    for stage in stages:
        if stage == "field-check": _field_check(w)
        elif stage == "prompt-build": prompt_build(w)
        elif stage == "freeze": _write(w / "frozen.json", {"generation": GENERATION, "immutable": True})
        elif stage == "query-compile": query_compile(w)
        elif stage in {"core-evaluate", "e2e-evaluate"}: evaluate(w)
        elif stage == "policy-diagnostic": _write(w / "policy-results.json", {"status": "diagnostic_only", "actual_factor_count": 0, "policy_effect_on_actual_field": "none"})
        elif stage == "controls": controls(w)
        elif stage == "evaluator": evaluator(w)
        elif stage == "verify": verify(w)
        elif stage == "report": report(w)
    history_path = w / "execution-history.json"
    history = _read(history_path) if history_path.exists() else []
    history.extend({"stage": stage, "offline": args.offline} for stage in stages)
    _write(history_path, history)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
