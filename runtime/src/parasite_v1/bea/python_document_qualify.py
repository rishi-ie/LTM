"""Frozen, artifact-producing qualification for Python technical Markdown."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from ..contracts import QueryRequest, SourceEnvelope, canonical, plain
from .language import MiniMaxBEACompilerBridge
from .runtime import BEARuntime

PACKAGE = Path(__file__).parents[3]
ROOT = PACKAGE / "config" / "root-v19.json"
FIXTURES = PACKAGE / "examples" / "v19"
PANELS = {
    "primary": (
        FIXTURES / "python-function-semantics.md",
        FIXTURES / "python-function-semantics.gold.json",
    ),
    "heldout": (
        FIXTURES / "python-iteration-context-managers.md",
        FIXTURES / "python-iteration-context-managers.gold.json",
    ),
}
TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(value: str) -> set[str]:
    return set(TOKEN.findall(value.casefold().replace("__", "")))


def validate_fixture(kind: str) -> tuple[str, dict[str, Any]]:
    document_path, gold_path = PANELS[kind]
    document = document_path.read_text(encoding="utf-8")
    gold = json.loads(gold_path.read_text(encoding="utf-8"))
    if gold.get("revision") != "bea-python-document-gold/1":
        raise ValueError("PYTHON_GOLD_REVISION_INVALID")
    if hashlib.sha256(document.encode()).hexdigest() != gold.get("document_sha256"):
        raise ValueError("PYTHON_FIXTURE_HASH_MISMATCH")
    seen: set[str] = set()
    for claim in gold.get("claims", ()):
        required = {"id", "start", "end", "answer_changing", "terms", "operator", "polarity"}
        if set(claim) != required or claim["id"] in seen:
            raise ValueError("PYTHON_GOLD_CLAIM_SCHEMA_INVALID")
        seen.add(claim["id"])
        quote = document[claim["start"] : claim["end"]]
        if not quote.strip() or not set(claim["terms"]) <= _tokens(quote):
            raise ValueError(f"PYTHON_GOLD_CLAIM_OFFSET_INVALID:{claim['id']}")
        if claim["operator"] not in {"asserts", "all_implies"} or claim["polarity"] not in {-1, 1}:
            raise ValueError("PYTHON_GOLD_FACTOR_INVALID")
    for span in gold.get("non_authoritative_spans", ()):
        if not 0 <= span["start"] < span["end"] <= len(document):
            raise ValueError("PYTHON_GOLD_CONTEXT_OFFSET_INVALID")
    for question in gold.get("questions", ()):
        if set(question) != {
            "id", "text", "disposition", "target_terms", "claim_terms",
        } or question["disposition"] not in {"answer", "unknown", "clarification_required"}:
            raise ValueError("PYTHON_GOLD_QUESTION_SCHEMA_INVALID")
    return document, gold


def _source(runtime: BEARuntime, source_id: str, document: str) -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id=runtime.root.tenant_id,
        reality_id=runtime.root.reality_id,
        source_id=source_id,
        tier="primary",
        text=document,
        authority=runtime.root.prior("primary"),
    )


def _claim_for_span(gold: dict[str, Any], start: int, end: int) -> dict[str, Any] | None:
    matches = [
        item for item in gold["claims"]
        if item["start"] <= start and end <= item["end"]
    ]
    return matches[0] if len(matches) == 1 else None


def _inside_context(gold: dict[str, Any], start: int, end: int) -> bool:
    return any(
        start < item["end"] and item["start"] < end
        for item in gold.get("non_authoritative_spans", ())
    )


def score_field(runtime: BEARuntime, document: str, gold: dict[str, Any]) -> dict[str, Any]:
    field = runtime.store.load_generation()
    provenance = {item.provenance_id: item for item in field.provenance}
    atoms = {item.atom_id: item for item in field.atoms}
    atom_rows: list[dict[str, Any]] = []
    factor_rows: list[dict[str, Any]] = []
    matched_atoms: set[str] = set()
    matched_factors: set[str] = set()
    grounding = True
    code_claims = 0

    for item in field.provenance:
        try:
            item.span.validate(_source(runtime, item.source_id, document))
        except (TypeError, ValueError):
            grounding = False

    for atom in field.atoms:
        spans = [
            item.span for item in field.provenance
            if item.record_type == "atom" and item.record_id == atom.atom_id
        ]
        mappings = {
            match["id"] for span in spans
            if (match := _claim_for_span(gold, span.char_start, span.char_end)) is not None
        }
        context = any(_inside_context(gold, span.char_start, span.char_end) for span in spans)
        if context:
            code_claims += 1
        if mappings:
            matched_atoms.update(mappings)
        atom_rows.append({
            "atom": plain(atom), "grounding": [plain(span) for span in spans],
            "gold_claims": sorted(mappings), "accepted": bool(mappings) and not context,
        })

    for factor in field.factors:
        span = provenance[factor.provenance_id].span
        claim = _claim_for_span(gold, span.char_start, span.char_end)
        semantic = " ".join((
            atoms[factor.outcome.atom_id].predicate,
            *atoms[factor.outcome.atom_id].arguments,
            *(atoms[item.atom_id].predicate for item in factor.inputs),
            *(value for item in factor.inputs for value in atoms[item.atom_id].arguments),
        ))
        terms_match = claim is not None and set(claim["terms"]) <= (
            _tokens(semantic) | _tokens(span.text)
        )
        exact = bool(
            claim and terms_match and factor.operator == claim["operator"]
            and factor.outcome.polarity == claim["polarity"]
            and factor.confidence == factor.base_weight == 1.0
            and factor.authority == 1.0
        )
        context = _inside_context(gold, span.char_start, span.char_end)
        if context:
            code_claims += 1
        if exact and claim is not None:
            matched_factors.add(claim["id"])
        factor_rows.append({
            "factor": plain(factor), "grounding": plain(span),
            "gold_claim": None if claim is None else claim["id"],
            "accepted": exact and not context,
        })

    required = {item["id"] for item in gold["claims"] if item["answer_changing"]}
    atom_precision = sum(row["accepted"] for row in atom_rows) / max(1, len(atom_rows))
    factor_precision = sum(row["accepted"] for row in factor_rows) / max(1, len(factor_rows))
    return {
        "generation_sha256": field.generation_sha256,
        "grounding_exact": grounding,
        "accepted_atom_precision": atom_precision,
        "accepted_atom_recall": len(required & matched_atoms) / len(required),
        "accepted_factor_precision": factor_precision,
        "accepted_factor_recall": len(required & matched_factors) / len(required),
        "executable_context_claim_count": code_claims,
        "atoms": atom_rows,
        "factors": factor_rows,
        "opaque_evidence": [plain(item) for item in field.opaque_evidence],
    }


def _run_questions(
    runtime: BEARuntime, bridge: MiniMaxBEACompilerBridge, gold: dict[str, Any]
) -> tuple[list[dict[str, Any]], bool]:
    rows = []
    immutable = True
    for question in gold["questions"]:
        before = runtime.inspect()["generation_sha256"]
        program = None
        try:
            field = runtime.store.load_generation()
            program = bridge.compile_request(
                question["text"], field, runtime.root,
                request_id=f"python:{question['id']}", session_id="python-document",
            )
            answer = runtime.ask_program(program)
        except (OSError, RuntimeError, TypeError, ValueError):
            answer = runtime.ask(QueryRequest(
                runtime.root.tenant_id, runtime.root.reality_id, "python-document",
                f"python:{question['id']}:clarification", question["text"],
            ))
        after = runtime.inspect()["generation_sha256"]
        immutable = immutable and before == after
        answer_text = " ".join(
            item.text for item in (*answer.canonical.claims, *answer.canonical.alternatives)
        )
        claim_exact = (
            answer.canonical.disposition != "answer"
            or set(question["claim_terms"]) <= _tokens(answer_text)
        )
        target_exact = (
            program is None and question["disposition"] == "clarification_required"
        ) or (
            program is not None and set(question["target_terms"]) <= _tokens(
                " ".join((program.target.predicate, *program.target.arguments))
            )
        )
        trajectory_legal = all(
            right.objective <= left.objective + runtime.root.objective_tolerance
            for left, right in zip(
                answer.certificate.trajectory, answer.certificate.trajectory[1:]
            )
            if right.accepted
        )
        replay = None
        if answer.canonical.disposition != "clarification_required":
            replay = answer.canonical.authorization_sha256
        rows.append({
            "question": question,
            "request_program": None if program is None else plain(program),
            "answer": plain(answer),
            "disposition_exact": answer.canonical.disposition == question["disposition"],
            "target_exact": target_exact,
            "claim_exact": claim_exact,
            "objective_non_increasing": trajectory_legal,
            "replay_result": replay,
        })
    return rows, immutable


def _run_once(kind: str, run_index: int, directory: Path, phase: str) -> dict[str, Any]:
    document, gold = validate_fixture(kind)
    workspace = directory / "workspaces" / phase / kind / f"run-{run_index}"
    bridge = MiniMaxBEACompilerBridge(workspace)
    runtime = BEARuntime.open(workspace, document_bridge=bridge, request_bridge=bridge)
    runtime.init(ROOT)
    source = _source(runtime, f"python-{kind}", document)
    try:
        runtime.ingest(
            source, idempotency_key=f"python-{kind}-{run_index}", strict_language=True,
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        report = None
        try:
            report = runtime.compilation_report(source.source_id)
        except (OSError, RuntimeError, TypeError, ValueError):
            pass
        return {
            "kind": kind, "run": run_index, "compiled": False,
            "failure": str(exc), "report": report,
            "generation_sha256": runtime.inspect()["generation_sha256"],
        }
    report = runtime.compilation_report(source.source_id)
    field_score = score_field(runtime, document, gold)
    questions, immutable = _run_questions(runtime, bridge, gold)
    result_ids = [item["replay_result"] for item in questions if item["replay_result"]]
    runtime.close()
    offline = BEARuntime.open(workspace)
    replay = [offline.replay(item)["verified"] for item in result_ids]
    offline.close()
    return {
        "kind": kind, "run": run_index, "compiled": True, "report": report,
        "field": field_score, "questions": questions,
        "generation_immutable": immutable,
        "provider_free_replay": all(replay),
    }


def _metric(rows: list[dict[str, Any]], path: tuple[str, ...]) -> float:
    values = []
    for row in rows:
        value: Any = row
        for key in path:
            value = value[key]
        values.append(float(value))
    return sum(values) / len(values) if values else 0.0


def _score(kind: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    compiled = [item for item in rows if item.get("compiled")]
    questions = [item for run in compiled for item in run["questions"]]
    fingerprints = {
        canonical((
            [(row["atom"]["predicate"], row["atom"]["arguments"]) for row in run["field"]["atoms"]],
            [(row["factor"]["operator"], row["factor"]["inputs"], row["factor"]["outcome"]) for row in run["field"]["factors"]],
        ))
        for run in compiled
    }
    metrics = {
        "final_exact_grounding": _metric(compiled, ("field", "grounding_exact")),
        "accepted_atom_precision": _metric(compiled, ("field", "accepted_atom_precision")),
        "accepted_atom_recall": _metric(compiled, ("field", "accepted_atom_recall")),
        "accepted_factor_precision": _metric(compiled, ("field", "accepted_factor_precision")),
        "accepted_factor_recall": _metric(compiled, ("field", "accepted_factor_recall")),
        "semantic_repeat_agreement": float(len(compiled) == len(rows) and len(fingerprints) == 1),
        "request_program_accuracy": sum(
            item["target_exact"] for item in questions
        ) / max(1, len(questions)),
        "end_to_end_accuracy": sum(
            item["disposition_exact"] and item["claim_exact"] for item in questions
        ) / max(1, len(questions)),
        "optimizer_verifier_agreement": sum(
            item["answer"]["certificate"]["verified"] for item in questions
        ) / max(1, len(questions)),
        "provider_free_replay_agreement": float(
            len(compiled) == len(rows) and all(item["provider_free_replay"] for item in compiled)
        ),
    }
    integrity_failure = any(
        item.get("compiled") and (
            not item["generation_immutable"]
            or item["field"]["executable_context_claim_count"]
            or any(not q["objective_non_increasing"] for q in item["questions"])
            or any(
                q["answer"]["canonical"]["disposition"] == "answer"
                and not q["claim_exact"] for q in item["questions"]
            )
        )
        for item in rows
    )
    return {
        "panel": kind, "runs": len(rows), "metrics": metrics,
        "passed": all(value == 1.0 for value in metrics.values()) and not integrity_failure,
        "integrity_failure": integrity_failure,
    }


def _write_once(path: Path, value: Any) -> None:
    if path.exists():
        return
    path.write_text(canonical(value) + "\n", encoding="utf-8")


def run(*, repeats: int, artifact_dir: Path) -> dict[str, Any]:
    if not 1 <= repeats <= 3:
        raise ValueError("PYTHON_PANEL_REPEATS_INVALID")
    for kind in PANELS:
        validate_fixture(kind)
    artifact_dir = artifact_dir.resolve()
    artifact_dir.mkdir(parents=True, exist_ok=True)
    initial_path = artifact_dir / "initial-scorecard.json"
    if not initial_path.exists():
        phase = "initial"
    else:
        index = 1
        while (
            (artifact_dir / f"post-fix-{index}-scorecard.json").exists()
            or (artifact_dir / "workspaces" / f"post-fix-{index}").exists()
        ):
            index += 1
        phase = f"post-fix-{index}"
    primary_rows = [
        _run_once("primary", index + 1, artifact_dir, phase) for index in range(repeats)
    ]
    for row in primary_rows:
        (artifact_dir / f"{phase}-primary-run-{row['run']}.json").write_text(
            canonical(row) + "\n", encoding="utf-8"
        )
    primary = _score("primary", primary_rows)
    scorecard: dict[str, Any] = {"revision": "bea-python-document-scorecard/1", "phase": phase, "primary": primary}
    if phase != "initial":
        (artifact_dir / f"{phase}-primary-scorecard.json").write_text(
            canonical(scorecard) + "\n", encoding="utf-8"
        )
    heldout = None
    if primary["passed"]:
        heldout_rows = [
            _run_once("heldout", index + 1, artifact_dir, phase) for index in range(repeats)
        ]
        for row in heldout_rows:
            (artifact_dir / f"{phase}-heldout-run-{row['run']}.json").write_text(
                canonical(row) + "\n", encoding="utf-8"
            )
        heldout = _score("heldout", heldout_rows)
        scorecard["heldout"] = heldout
    if primary["integrity_failure"] or (heldout and heldout["integrity_failure"]):
        classification = "FAILED"
    elif primary["passed"] and heldout and heldout["passed"]:
        classification = "CONTROLLED_PASS"
    else:
        classification = "DEVELOPMENT_ONLY"
    scorecard["classification"] = classification
    scorecard["api_key_recorded"] = any(
        os.environ.get("MINIMAX_API_KEY", "") in path.read_text(encoding="utf-8")
        for path in artifact_dir.glob("*.json")
        if os.environ.get("MINIMAX_API_KEY")
    )
    if phase == "initial":
        _write_once(initial_path, scorecard)
    (artifact_dir / f"{phase}-scorecard.json").write_text(
        canonical(scorecard) + "\n", encoding="utf-8"
    )
    return scorecard
