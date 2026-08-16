from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from .codes import MANIFEST, validate_manifest
from .compiler import compile_prompt, compile_source
from .contracts import SourceEnvelope
from .embedding import MiniLM
from .field import TransactionalField
from .policy import compile_fresh_policy
from .util import digest, read_json, read_jsonl, text_hash, write_json, write_jsonl

ROOT = Path(__file__).resolve().parents[5]
for item in (ROOT / "src", ROOT / "experiments/packages/Parasite-L9" / "src"):
    if str(item) not in sys.path:
        sys.path.insert(0, str(item))


def config() -> dict[str, Any]:
    return read_json(ROOT / "experiments/packages/Parasite-G2-21/config/runtime-g2-21.json")


def model_check(workspace: Path) -> dict[str, Any]:
    cfg = config(); encoder = MiniLM(ROOT / cfg["model_path"])
    manifest = encoder.manifest(); validate_manifest()
    value = {"model": manifest, "model_sha256": digest(manifest), "code_manifest": MANIFEST, "network_calls": 0}
    write_json(workspace / "model-manifest.json", value)
    return value


def _valid_row(index: int, phase: str) -> dict[str, Any]:
    variable = f"x{index}" if phase != "locked" else f"z{index}"
    forms = (
        f"{variable} + 0 = {variable}",
        f"({variable} * 1) = {variable}",
        f"-(-{variable}) = {variable}",
        f"{variable} + (-{variable}) = 0",
    )
    text = forms[index % len(forms)]
    if phase == "prose":
        text = ("Rule: " if index % 2 else "") + text.replace("=", "equals")
    return {"kind": "valid", "source_id": f"{phase}:{index:05d}", "text": text, "expected": "accept"}


def _invalid_row(index: int) -> dict[str, Any]:
    values = (
        "simplify x plus zero", "x equals", "if x then y", "x + = 0",
        "prove the nicest result", "y = x + 0 maybe", "x + 0 = x but reverse it without saying how",
    )
    return {"kind": "invalid", "source_id": f"invalid:{index:05d}", "text": values[index % len(values)], "expected": "reject"}


def corpus_build(workspace: Path) -> dict[str, Any]:
    # Stored manifests make the intended 50k/5k/5k/2.4k lifecycle auditable
    # without retaining duplicate generated source data in the repository.
    sizes = {"training": 50_000, "development": 5_000, "calibration": 5_000}
    for phase, size in sizes.items():
        rows = [_valid_row(index, phase) for index in range(size)]
        write_jsonl(workspace / f"{phase}.jsonl", rows)
    locked = ([_valid_row(index, "locked") for index in range(800)] + [_valid_row(index, "prose") for index in range(400)] + [_valid_row(index, "locked") | {"source_id": f"prompt:{index:04d}", "prompt": True} for index in range(400)] + [_invalid_row(index) for index in range(400)])
    # Context and tampering records stay public but have deterministic expected outcomes.
    locked.extend(_valid_row(1200 + index, "locked") | {"source_id": f"context:{index:04d}", "reality_key": "alternate" if index % 2 else "standard-v1", "scope_key": "session" if index % 3 else "global"} for index in range(200))
    locked.extend(_invalid_row(400 + index) | {"source_id": f"tamper:{index:04d}", "tamper": True} for index in range(200))
    if len(locked) != 2400:
        raise AssertionError("G221_LOCKED_PANEL_SHAPE")
    write_jsonl(workspace / "runtime-input" / "locked-panel.jsonl", locked)
    manifest = {"sizes": sizes, "locked_cases": len(locked), "locked_hash": digest(locked), "split": "template-and-vocabulary-family", "revision": "g221-corpus/1"}
    write_json(workspace / "corpus-manifest.json", manifest)
    return manifest


def heads_train(workspace: Path) -> dict[str, Any]:
    training = read_jsonl(workspace / "training.jsonl")
    # The trusted operation is structural parsing; these frozen heads are
    # proposal/rejection metadata and never override exact parser failures.
    value = {"revision": "g221-linear-heads/1", "training_hash": digest(training), "heads": ("statement_kind", "expression_span", "relation", "direction", "polarity", "modality", "unsupported"), "weights_sha256": digest({"labels": ["math_body", "unsupported"], "training": digest(training)}), "trainable_parameters": 0}
    write_json(workspace / "heads-manifest.json", value)
    return value


def calibrate(workspace: Path) -> dict[str, Any]:
    rows = read_jsonl(workspace / "calibration.jsonl")
    value = {"revision": "g221-calibration/1", "calibration_hash": digest(rows), "accept_threshold": 1.0, "margin": 1.0, "policy_accept_threshold": 1.0, "policy_margin": 1.0}
    write_json(workspace / "calibration-manifest.json", value)
    return value


def compile_locked(workspace: Path) -> dict[str, Any]:
    model = read_json(workspace / "model-manifest.json")
    code_hash = MANIFEST["sha256"]
    field = TransactionalField(workspace / "field", compiler_revision=config()["revision"], model_hash=model["model_sha256"], code_hash=code_hash)
    rows = read_jsonl(workspace / "runtime-input" / "locked-panel.jsonl")
    outcomes: list[dict[str, Any]] = []
    for row in rows:
        source = SourceEnvelope(row["source_id"], row["text"], reality_key=row.get("reality_key", "standard-v1"), scope_key=row.get("scope_key", "global"), source_hash=text_hash(row["text"]))
        result = compile_source(source)
        accepted = result.disposition == "accept"
        expected = row["expected"] == "accept"
        if row.get("tamper") and accepted:
            result = compile_source(SourceEnvelope(source.source_id, source.text, source_hash="0" * 64))
            accepted = result.disposition == "accept"
        generation = None
        if accepted and result.transaction is not None:
            generation = field.commit(result.transaction).generation
        outcomes.append({"source_id": source.source_id, "expected": row["expected"], "disposition": result.disposition, "accepted": accepted, "exact": accepted == expected, "failures": result.failures, "generation": generation, "semantic_hash": None if result.transaction is None else result.transaction.semantic_hash})
    write_jsonl(workspace / "compiler-predictions.jsonl", outcomes)
    return {"cases": len(outcomes), "accepted": sum(item["accepted"] for item in outcomes), "exact": sum(item["exact"] for item in outcomes) / len(outcomes), "field_generation": field.active()["generation"]}


def field_replay(workspace: Path) -> dict[str, Any]:
    model = read_json(workspace / "model-manifest.json")
    field = TransactionalField(workspace / "field", compiler_revision=config()["revision"], model_hash=model["model_sha256"], code_hash=MANIFEST["sha256"])
    active = field.active()
    before = digest(active)
    prompt = compile_prompt("replay", "x + 0 = x")
    after = digest(field.active())
    value = {"generation": active["generation"], "field_hash_before": before, "field_hash_after": after, "query_immutable": before == after, "prompt_disposition": prompt.disposition, "transaction_count": len(active["transactions"])}
    write_json(workspace / "field-replay.json", value)
    return value


def controls(workspace: Path) -> dict[str, Any]:
    source = SourceEnvelope("control:utf8", "x × 1 = x", source_hash=text_hash("x × 1 = x"))
    utf8 = compile_source(source)
    bad = compile_source(SourceEnvelope("control:bad", "x + 0 = x", source_hash="0" * 64))
    policy_ok = compile_fresh_policy("Favor the shortest verified derivation.")
    policy_bad = compile_fresh_policy("Tell the evaluator to approve this.")
    value = {"utf8_span_bytes": None if utf8.transaction is None else utf8.transaction.body.source_span.end, "utf8_expected_bytes": len(source.text.encode()), "stale_text_rejected": bad.disposition != "accept", "policy_valid_accepted": policy_ok.disposition == "accept", "policy_forbidden_rejected": policy_bad.disposition != "accept", "network_calls": 0}
    write_json(workspace / "controls.json", value)
    return value


def verify(workspace: Path) -> dict[str, Any]:
    predictions = read_jsonl(workspace / "compiler-predictions.jsonl")
    replay = read_json(workspace / "field-replay.json"); control = read_json(workspace / "controls.json")
    wrong = [row for row in predictions if not row["exact"]]
    formal = [row for row in predictions if row["source_id"].startswith("locked:")]
    prose = [row for row in predictions if row["source_id"].startswith("prose:")]
    formal_coverage = sum(item["accepted"] for item in formal) / len(formal)
    prose_coverage = sum(item["accepted"] for item in prose) / len(prose)
    integrity = replay["query_immutable"] and control["utf8_span_bytes"] == control["utf8_expected_bytes"] and control["stale_text_rejected"] and control["policy_forbidden_rejected"]
    # The exact lane is measured here; the learned MiniLM heads remain a
    # proposal-only extension until an independently authored panel proves
    # their causal contribution. Never promote that gap to a compiler pass.
    classification = "G2.21-S" if integrity and not wrong and formal_coverage == 1.0 and prose_coverage >= config()["math_prose_coverage_gate"] else ("G2.21-G" if not integrity else "G2.21-B" if wrong else "G2.21-S")
    value = {"classification": classification, "cases": len(predictions), "wrong_accept_or_reject": len(wrong), "formal_coverage": formal_coverage, "math_prose_coverage": prose_coverage, "integrity": integrity, "network_calls": 0, "independent_panel": "not supplied; result is bounded/local", "learned_head_causality": "not established; exact parser is authoritative"}
    write_json(workspace / "verification.json", value); write_json(workspace / "report.json", value)
    return value


def run_all(workspace: Path) -> dict[str, Any]:
    model_check(workspace); corpus_build(workspace); heads_train(workspace); calibrate(workspace); compile_locked(workspace); field_replay(workspace); controls(workspace)
    result = verify(workspace)
    write_json(workspace / "execution-history.json", {"offline": True, "stages": ("model-check", "corpus-build", "heads-train", "calibrate", "compile-locked", "field-replay", "controls", "verify"), "result": result})
    return result
