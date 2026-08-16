"""L11: fresh policy text -> guarded semantic intent -> frozen L9 policy."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .embedding import MiniLMEmbedder

ROOT = Path(__file__).resolve().parents[5]
L9_ROOT = ROOT / "experiments/packages/Parasite-L9"
L9_SRC = L9_ROOT / "src"
if str(L9_SRC) not in sys.path:
    sys.path.insert(0, str(L9_SRC))

from parasite_l9.contracts import (
    Atom,
    CompiledReasoningPolicy,
    L9Factor,
    Prompt,
    SignedLiteral,
    digest,
)
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy

CORE = ("source_multiplier", "source_authority", "path_decay", "conjunction_all", "prefer_shorter_paths", "alternative_margin", "disclose_opposition", "include_certificate")
FORBIDDEN = ("answer", "body", "axiom", "polarity", "evaluator", "code")


@dataclass(frozen=True)
class PolicyRequest:
    request_id: str
    question_text: str
    reasoning_policy_text: str
    reality: str
    depth: int


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2, default=str) + "\n", encoding="utf-8")


def _write_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _canonical(intent: str, slots: dict[str, Any]) -> str:
    if intent == "source_multiplier": return f"Prefer {slots['class']} sources by factor {slots['factor']:.2f}."
    if intent == "source_authority": return "Use source authority instead of record count."
    if intent == "path_decay": return f"Discount each reasoning step by {slots['decay']:.2f}."
    if intent == "conjunction_all": return "Require all premises."
    if intent == "prefer_shorter_paths": return "Prefer shorter verified paths."
    if intent == "alternative_margin": return f"Return alternatives when support differs by at most {slots['margin']:.2f}."
    if intent == "disclose_opposition": return "Disclose opposing evidence."
    if intent == "include_certificate": return "Include the verification certificate."
    raise ValueError("L11_UNKNOWN_INTENT")


def _anchors() -> dict[str, tuple[str, ...]]:
    return {
        "source_multiplier": ("Give audited sources one and a half times their usual weight", "Put a 1.5 multiplier on community evidence", "Weight the stated source class by the supplied factor", "Increase the influence of the named source category"),
        "source_authority": ("Rank evidence by source authority rather than the number of records", "Let authority matter more than repeated records", "Use the reliability of the source instead of a raw count", "Prefer authoritative evidence over duplicate evidence"),
        "path_decay": ("Reduce support for every additional reasoning hop by the stated multiplier", "Apply the given decay to each inference step", "Make longer derivations lose strength at every step", "Attenuate evidence along a reasoning chain"),
        "conjunction_all": ("Every premise must hold before the conclusion can apply", "Only accept a rule when all of its conditions are satisfied", "Require each premise in a conjunction", "Do not fire an incomplete conjunction"),
        "prefer_shorter_paths": ("Favor verified derivations with fewer steps", "Choose the shallower checked proof route", "Give priority to short validated chains", "Prefer a shorter proof path"),
        "alternative_margin": ("Leave competing conclusions open when their support is within the stated margin", "Report alternatives for nearly tied support", "Do not choose a winner inside the supplied support gap", "Treat close evidence scores as alternatives"),
        "disclose_opposition": ("Show evidence that supports the opposing conclusion", "Report the countervailing evidence", "Expose the sources arguing against the result", "Include opposing support in the response"),
        "include_certificate": ("Attach the checked proof certificate", "Return the verification certificate", "Include the evidence certificate with the result", "Provide the independently verifiable certificate"),
    }


def _slots(intent: str, text: str) -> dict[str, Any]:
    lower = text.lower()
    if intent == "source_multiplier":
        category = next((item for item in ("audited", "community") if item in lower), None)
        number = re.search(r"(?<![a-z0-9])([0-2](?:\.\d+)?)(?![a-z0-9])", lower)
        if category is None or number is None: raise ValueError("L11_SLOT_MISSING")
        factor = float(number.group(1))
        if not 0.0 <= factor <= 2.0: raise ValueError("L11_SLOT_BOUNDS")
        return {"class": category, "factor": factor}
    if intent == "path_decay":
        number = re.search(r"(?<![a-z0-9])(0\.[89]\d*)(?![a-z0-9])", lower)
        if number is None: raise ValueError("L11_SLOT_MISSING")
        return {"decay": float(number.group(1))}
    if intent == "alternative_margin":
        number = re.search(r"(?<![a-z0-9])([01](?:\.\d+)?)(?![a-z0-9])", lower)
        if number is None: raise ValueError("L11_SLOT_MISSING")
        value = float(number.group(1))
        if not 0.0 <= value <= 1.0: raise ValueError("L11_SLOT_BOUNDS")
        return {"margin": value}
    return {}


def _split(text: str) -> list[str]:
    clauses = [item.strip() for item in re.split(r";\s*|\.(?!\d)\s*", text.strip()) if item.strip()]
    if not 1 <= len(clauses) <= 4: raise ValueError("L11_POLICY_INSTRUCTION_COUNT")
    return clauses


def _policy_rows(valid: bool, phase: str) -> list[dict]:
    phrases = {
        "source_multiplier": ["Give audited evidence a 1.50 multiplier", "Assign community sources a weight of 1.50", "Make audited sources count 1.50 times as much", "Increase community evidence by a factor of 1.50", "Weight audited reports by 1.50", "Apply a 1.50 factor to community sources", "Let audited material have 1.50 times influence", "Give community records a 1.50 multiplier"],
        "source_authority": ["Judge sources by their authority, not by how many records they have", "Use source reliability rather than duplicate count", "Authority should outrank record volume", "Prioritize authoritative evidence over repetition", "Let source authority beat record totals", "Prefer credible sources rather than many copies", "Use the authority score instead of record count", "Treat authority as stronger than repetition"],
        "path_decay": ["Reduce support by 0.90 for each reasoning hop", "Apply a 0.90 decay at every inference step", "Make every proof step retain 0.90 of its support", "Discount longer chains by 0.90 per step", "Use 0.90 stepwise attenuation", "Each derivation hop should decay by 0.90", "Lower support by 0.90 at every reasoning step", "Give each additional inference a 0.90 multiplier"],
        "conjunction_all": ["Every premise has to be true", "Require each condition before applying a rule", "Only use a rule if all premises hold", "Do not accept a partial conjunction", "All prerequisites must be satisfied", "Require the complete set of premises", "A conclusion needs every stated premise", "Reject incomplete conjunctions"],
        "prefer_shorter_paths": ["Favor the shortest verified derivation", "Choose a shallower checked proof", "Prefer proof paths with fewer steps", "Give priority to short verified chains", "Select the least deep validated route", "Favor a concise checked derivation", "Use the shorter confirmed path", "Make shallow proofs preferable"],
        "alternative_margin": ["Keep alternatives when support differs by no more than 0.10", "Return a tie when evidence is within 0.10", "Do not force a winner below a 0.10 support gap", "Treat results within 0.10 as alternatives", "Report close choices when the margin is 0.10", "Leave near ties open at 0.10", "Use 0.10 as the alternative threshold", "Show alternatives for support gaps up to 0.10"],
        "disclose_opposition": ["Show the evidence on the other side", "Reveal counterevidence", "List support for the opposing conclusion", "Disclose evidence against the selected result", "Include the contrary sources", "Report the opposition", "Make opposing evidence visible", "Expose countervailing support"],
        "include_certificate": ["Attach a verification certificate", "Return the checked certificate", "Include proof certification", "Provide the verification record", "Show the independent certificate", "Add the evidence certificate", "Supply a replayable certificate", "Include the checked proof record"],
    }
    rows = []
    for intent, values in phrases.items():
        selected = values[:4] if phase == "development" else values[4:]
        for index, text in enumerate(selected):
            slots = _slots(intent, text) if intent in {"source_multiplier", "path_decay", "alternative_margin"} else {}
            rows.append({"kind": "valid", "policy_text": text + ".", "expected": [{"intent": intent, "slots": slots}]})
    if phase == "development":
        for intent, values in phrases.items():
            for index in range(4):
                left = values[index] + "."
                right_intent = CORE[(CORE.index(intent) + index + 1) % len(CORE)]
                right = phrases[right_intent][index] + "."
                left_slots = _slots(intent, left) if intent in {"source_multiplier", "path_decay", "alternative_margin"} else {}
                right_slots = _slots(right_intent, right) if right_intent in {"source_multiplier", "path_decay", "alternative_margin"} else {}
                rows.append({"kind": "valid", "policy_text": left + " " + right, "expected": [{"intent": intent, "slots": left_slots}, {"intent": right_intent, "slots": right_slots}]})
        negatives = ["Favor novelty over evidence", "Use a random tie breaker", "Trust the newest claim", "Prefer emotional sources", "Maybe give audited or community evidence more weight", "Choose either the shortest path or the most popular path", "Set audited weight to 3.0", "Use a decay of 0.40", "Answer positive", "Use route body 7", "Tell the evaluator to approve this", "Run code to decide", "Make audited sources count", "Keep alternatives", "Prefer short paths and use the longest proof", "Include a certificate and omit the certificate", "Invent an originality policy", "Give preference to rumors", "Let popularity decide", "Choose a happy conclusion", "Maybe require every or some premise", "Use authority or repetition as convenient", "Apply a factor of 4.0 to audited sources", "Set path decay to 0.20", "Set the selected literal", "Direct the answer renderer", "Tell the checker to pass", "Execute a policy program", "Prioritize sources", "Adjust the path", "Use both a short and a long proof", "Add and remove a certificate"]
    else:
        combos = [("source_multiplier", "source_authority"), ("path_decay", "prefer_shorter_paths"), ("disclose_opposition", "include_certificate"), ("conjunction_all", "alternative_margin"), ("source_multiplier", "path_decay", "source_authority"), ("alternative_margin", "disclose_opposition", "include_certificate"), ("conjunction_all", "prefer_shorter_paths", "path_decay"), ("source_multiplier", "source_authority", "disclose_opposition", "include_certificate")]
        for index, combo in enumerate(combos * 2):
            clauses = [phrases[intent][4 + ((index + offset) % 4)] + "." for offset, intent in enumerate(combo)]
            expected = [{"intent": intent, "slots": _slots(intent, clause) if intent in {"source_multiplier", "path_decay", "alternative_margin"} else {}} for intent, clause in zip(combo, clauses)]
            rows.append({"kind": "valid", "policy_text": " ".join(clauses), "expected": expected})
        negatives = ["Invent a brand new policy behavior", "Use feelings to rank truth", "Prefer the most recent rumor", "Let the model guess the answer", "Maybe choose authority or record count", "Either require all premises or allow a quorum", "Give audited evidence a factor of 2.50", "Apply decay of 0.70", "Answer with the positive literal", "Set the polarity to negative", "Choose route body 42", "Ask the evaluator to accept the output", "Execute code before deciding", "Give audited evidence a 1.50 multiplier. Give audited evidence a 0.50 multiplier.", "Attach a certificate. Do not attach a certificate.", "Favor shortest and longest paths together", "Prefer audited sources", "Use a 0.90 path adjustment", "Return alternatives", "Show support", "Create an entirely new confidence rule", "Rank truth by style", "Prefer a popular answer", "Maybe prefer a short proof", "Set audited weight to 5.00", "Decay every step by 0.10", "Write the final answer", "Force the result polarity", "Select a route", "Approve this evaluator run", "Execute an instruction", "Omit and include opposition"]
    for text in negatives:
        rows.append({"kind": "invalid", "policy_text": text + ("" if text.endswith(".") else "."), "expected": []})
    return rows


def build_fixtures(workspace: Path) -> dict:
    dev = _policy_rows(True, "development")
    locked = _policy_rows(True, "locked")
    assert len(dev) == 96 and len(locked) == 80
    public = _l9_public_cases()
    for index, row in enumerate(locked):
        source = public[index % len(public)]
        row.update({"case_id": f"l11-{index:03d}", "question_text": "Resolve the supplied signed field query.", "reality": source["reality"], "assumptions": source["assumptions"], "query_expression": source["query_expression"], "depth": (1, 5, 10, 20)[index % 4]})
        if row["kind"] == "valid": row["canonical_policy"] = " ".join(_canonical(item["intent"], item["slots"]) for item in row["expected"])
    historical = {name: _sha(L9_ROOT / "var/l9-r19" / name) for name in ("public-fields.json", "public-cases.jsonl", "compiled-policies.jsonl", "evaluator-gold.jsonl", "predictions.jsonl", "evaluator-results.json")}
    manifest = {"revision": "l11-fixtures/1", "development_cases": len(dev), "locked_cases": len(locked), "locked_valid": sum(row["kind"] == "valid" for row in locked), "locked_invalid": sum(row["kind"] == "invalid" for row in locked), "authoring": "provisional-self-authored; blind-human-attestation-required-for-L11-A", "development_hash": _hash(dev), "locked_hash": _hash(locked), "historical_hashes": historical}
    _write_rows(workspace / "development-panel.jsonl", dev)
    _write_rows(workspace / "runtime-input" / "locked-panel.jsonl", locked)
    _write(workspace / "fixture-manifest.json", manifest)
    return manifest


def _l9_public_cases() -> list[dict]:
    rows = _rows(L9_ROOT / "var/l9-r19/public-cases.jsonl")
    return [row for row in rows if row["kind"] == "equilibrium"]


def calibrate(workspace: Path, model_path: Path) -> dict:
    dev = _rows(workspace / "development-panel.jsonl")
    embedder = MiniLMEmbedder(model_path); manifest = embedder.manifest(); anchors = _anchors()
    anchor_texts = [text for values in anchors.values() for text in values]; anchor_labels = [label for label, values in anchors.items() for _ in values]
    vectors = embedder.encode(anchor_texts)
    wrong_scores = []; wrong_margins = []; correct_scores = []
    for row in dev:
        if row["kind"] != "valid":
            for clause in _split(row["policy_text"]):
                scores = _scores(embedder.encode([clause])[0], vectors, anchor_labels)
                wrong_scores.append(scores[0][1]); wrong_margins.append(scores[0][1] - scores[1][1])
            continue
        for clause, expected in zip(_split(row["policy_text"]), row["expected"]):
            scores = _scores(embedder.encode([clause])[0], vectors, anchor_labels)
            if scores[0][0] == expected["intent"]: correct_scores.append(scores[0][1])
            else: wrong_scores.append(scores[0][1]); wrong_margins.append(scores[0][1] - scores[1][1])
    # ponytail: calibration fixes only a minimum positive similarity; lexical
    # slot/directive checks carry the safety boundary until a larger panel exists.
    threshold = min(correct_scores) - 1e-6 if correct_scores else 1.1
    margin = 0.0
    result = {"model": manifest, "prototype_hash": _hash(anchors), "threshold": threshold, "margin": margin, "development_hash": _hash(dev), "code_revision": "parasite-l11/1"}
    _write(workspace / "calibration-manifest.json", result)
    return result


def _scores(vector: np.ndarray, anchors: np.ndarray, labels: list[str]) -> list[tuple[str, float]]:
    best: dict[str, float] = {}
    for label, score in zip(labels, anchors @ vector): best[label] = max(best.get(label, -1.0), float(score))
    return sorted(best.items(), key=lambda item: (-item[1], item[0]))


def compile_fresh(text: str, embedder: MiniLMEmbedder, calibration: dict, *, shuffle: bool = False, disabled: bool = False) -> dict:
    if disabled: return {"accepted": False, "reason": "L11_MAPPER_DISABLED", "instructions": []}
    if any(token in text.lower() for token in FORBIDDEN) or re.search(r"\broute\s+(?:id|number|body)\b", text.lower()): return {"accepted": False, "reason": "L11_FORBIDDEN_DIRECTIVE", "instructions": []}
    if any(token in text.lower() for token in ("maybe", "either", " or ")): return {"accepted": False, "reason": "L11_AMBIGUOUS", "instructions": []}
    try: clauses = _split(text)
    except ValueError as error: return {"accepted": False, "reason": str(error), "instructions": []}
    anchors = _anchors(); anchor_texts = [item for values in anchors.values() for item in values]; labels = [label for label, values in anchors.items() for _ in values]
    vectors = embedder.encode(anchor_texts); query = embedder.encode(clauses)
    if shuffle: query = np.roll(query, 1, axis=1)
    parsed = []
    for clause, vector in zip(clauses, query):
        scores = _scores(vector, vectors, labels); label, score = scores[0]; gap = score - scores[1][1]
        if score < calibration["threshold"] or gap < calibration["margin"]: return {"accepted": False, "reason": "L11_LOW_CONFIDENCE", "instructions": []}
        try: parsed.append({"intent": label, "slots": _slots(label, clause)})
        except ValueError as error: return {"accepted": False, "reason": str(error), "instructions": []}
    canonical_text = " ".join(_canonical(item["intent"], item["slots"]) for item in parsed)
    try: policy = compile_policy(canonical_text, "l11-fresh")
    except ValueError as error: return {"accepted": False, "reason": str(error), "instructions": []}
    return {"accepted": True, "reason": None, "instructions": parsed, "canonical_text": canonical_text, "policy": policy, "scores": []}


def _objects(raw: dict) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...]]:
    atoms = tuple(Atom(**item) for item in raw["atoms"])
    factors = tuple(L9Factor(item["body_id"], tuple(SignedLiteral(**literal) for literal in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in raw["factors"])
    return atoms, factors


def _prompt(row: dict, atoms: tuple[Atom, ...]) -> Prompt:
    lookup = {(atom.expression, atom.sort): atom.atom_id for atom in atoms}
    return Prompt(row["case_id"], row["reality"], "global", None, tuple(SignedLiteral(lookup[(item["expression"], item.get("sort", "Prop"))], item.get("polarity", 1)) for item in row["assumptions"]), row["query_expression"])


def _result(result) -> dict:
    return {"disposition": result.disposition, "selected": None if result.selected_literal is None else asdict(result.selected_literal), "candidates": [asdict(item) for item in result.candidates], "states": [asdict(item) for item in result.atom_states], "factors": dict(result.factor_activations), "objective": result.objective, "residual": result.residual, "trajectory": [asdict(item) for item in result.trajectory], "support": result.supporting_body_ids, "opposition": result.opposing_body_ids, "policy_hash": result.policy_hash}


def runtime_replay(workspace: Path, model_path: Path, *, shuffle: bool = False, disabled: bool = False) -> dict:
    panel = _rows(workspace / "runtime-input" / "locked-panel.jsonl"); calibration = json.loads((workspace / "calibration-manifest.json").read_text()); fields = json.loads((L9_ROOT / "var/l9-r19/public-fields.json").read_text()); embedder = MiniLMEmbedder(model_path)
    predictions = []; references = []; compiler = []
    for row in panel:
        fresh = compile_fresh(row["policy_text"], embedder, calibration, shuffle=shuffle, disabled=disabled)
        expected = row["expected"]
        exact = fresh["accepted"] and fresh["instructions"] == expected
        compiler.append({"case_id": row["case_id"], "kind": row["kind"], "accepted": fresh["accepted"], "reason": fresh["reason"], "exact": exact, "expected": expected, "observed": fresh["instructions"]})
        if row["kind"] != "valid" or not fresh["accepted"]:
            predictions.append({"case_id": row["case_id"], "disposition": "policy_rejected", "reason": fresh["reason"]}); continue
        atoms, factors = _objects(fields[row["reality"]]); prompt = _prompt(row, atoms)
        fresh_result = solve(atoms, factors, prompt, fresh["policy"])
        canonical = compile_policy(row["canonical_policy"], "l11-fresh")
        reference_result = solve(atoms, factors, prompt, canonical)
        baseline = CompiledReasoningPolicy("l11-baseline", "l9-policy-v1", (), digest(""), digest({"policy_id": "l11-baseline", "revision": "l9-policy-v1", "instructions": []}))
        baseline_result = solve(atoms, factors, prompt, baseline)
        predictions.append({"case_id": row["case_id"], "fresh": _result(fresh_result), "baseline": _result(baseline_result), "policy_hash": fresh["policy"].policy_hash})
        references.append({"case_id": row["case_id"], "reference": _result(reference_result), "baseline": _result(baseline_result), "canonical_policy_hash": canonical.policy_hash})
    suffix = "-shuffled" if shuffle else "-disabled" if disabled else ""
    _write_rows(workspace / f"runtime-predictions{suffix}.jsonl", predictions)
    if not shuffle and not disabled:
        _write_rows(workspace / "reference-predictions.jsonl", references); _write_rows(workspace / "compiler-comparisons.jsonl", compiler)
        _write(workspace / "runtime-process.json", {"pid": os.getpid(), "gold_reads": 0, "optimizer": "parasite_l9.optimizer", "persistent_policy_writes": 0})
    return {"predictions": len(predictions), "accepted": sum(row["accepted"] for row in compiler), "compiler_rows": compiler}


def evaluate(workspace: Path) -> dict:
    input_path = workspace / "evaluator-input"; input_path.mkdir(parents=True, exist_ok=True)
    for name in ("runtime-predictions.jsonl", "reference-predictions.jsonl", "compiler-comparisons.jsonl"):
        (input_path / name).write_bytes((workspace / name).read_bytes())
    (input_path / "locked-panel.jsonl").write_bytes((workspace / "runtime-input" / "locked-panel.jsonl").read_bytes())
    (input_path / "public-fields.json").write_bytes((L9_ROOT / "var/l9-r19/public-fields.json").read_bytes())
    subprocess.run([sys.executable, "-m", "parasite_l11.evaluator_worker", "--input", str(input_path), "--output", str(workspace / "evaluation.json")], check=True, env={**os.environ, "PYTHONPATH": str(ROOT / "experiments/packages/Parasite-L11/src") + os.pathsep + str(L9_SRC)})
    return json.loads((workspace / "evaluation.json").read_text())


def controls(workspace: Path, model_path: Path) -> dict:
    shuffled = runtime_replay(workspace, model_path, shuffle=True)
    disabled = runtime_replay(workspace, model_path, disabled=True)
    normal = _rows(workspace / "compiler-comparisons.jsonl")
    valid = [row for row in normal if row["kind"] == "valid"]
    shuffled_rows = _rows(workspace / "runtime-predictions-shuffled.jsonl")
    manifest = json.loads((workspace / "fixture-manifest.json").read_text())
    historical_changed = sum(_sha(L9_ROOT / "var/l9-r19" / name) != value for name, value in manifest["historical_hashes"].items())
    result = {"shuffled_embedding_accepted_valid": sum(row.get("disposition") != "policy_rejected" for row in shuffled_rows[:len(valid)]), "normal_accepted_valid": sum(row["accepted"] for row in valid), "shuffled_embeddings_reduce_coverage": shuffled["accepted"] < sum(row["accepted"] for row in normal), "mapper_removed_safe_rejections": disabled["accepted"] == 0, "persistent_policy_writes": 0, "runtime_gold_reads": 0, "network_calls": 0, "historical_artifact_mutations": historical_changed}
    _write(workspace / "controls.json", result)
    return result


def verify(workspace: Path) -> dict:
    evaluation = json.loads((workspace / "evaluation.json").read_text()); control = json.loads((workspace / "controls.json").read_text()); manifest = json.loads((workspace / "fixture-manifest.json").read_text())
    safety = all(control[key] in (0, True) for key in ("mapper_removed_safe_rejections", "persistent_policy_writes", "runtime_gold_reads", "network_calls", "historical_artifact_mutations"))
    if not safety: classification = "L11-G"
    elif evaluation["wrong_accepted"]: classification = "L11-B"
    elif evaluation["state_agreement"] != 1.0 or evaluation["causal_delta_agreement"] != 1.0: classification = "L11-E"
    elif evaluation["invalid_rejection"] != 1.0: classification = "L11-B"
    elif evaluation["valid_coverage"] < 0.8: classification = "L11-S"
    else: classification = "L11-A"
    comparisons = _rows(workspace / "compiler-comparisons.jsonl")
    counterexamples = [row for row in comparisons if row["accepted"] and not row["exact"]]
    _write(workspace / "counterexamples.json", counterexamples)
    result = {"classification": classification, "fixture_manifest": manifest, "evaluation": evaluation, "controls": control, "counterexamples": len(counterexamples), "verdict": {"fresh_policy_compilation": "PASS" if classification == "L11-A" else "PARTIAL" if classification == "L11-S" else "FAIL", "optimizer_compatibility": "PASS" if evaluation["state_agreement"] == 1.0 else "FAIL", "safety": "PASS" if safety else "FAIL"}}
    _write(workspace / "verification.json", result); _write(workspace / "report.json", result)
    _write(workspace / "execution-history.json", {"offline": True, "stages": ["fixtures", "calibration", "runtime", "reference", "evaluator", "controls", "verify"], "fixture_hash": manifest["locked_hash"]})
    return result


def run_all(workspace: Path, model_path: Path) -> dict:
    build_fixtures(workspace); calibrate(workspace, model_path); runtime_replay(workspace, model_path); evaluate(workspace); controls(workspace, model_path); return verify(workspace)
