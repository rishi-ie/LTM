"""Explicit-cost live qualification for the v19 MiniMax language bridge."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any

from ..contracts import QueryRequest, SourceEnvelope
from ..environment import load_local_environment
from .language import MiniMaxBEACompilerBridge
from .runtime import BEARuntime

ROOT = Path(__file__).parents[3] / "config" / "root-v19.json"

CASES = (
    {
        "id": "direct",
        "sources": (("direct", "The color of the sky is blue."),),
        "question": "What is the color of sky?",
        "atoms": (("color", ("sky", "blue")),),
        "factor_polarities": (1,),
        "disposition": "answer",
    },
    {
        "id": "composition",
        "sources": (
            ("seed", "The seed is ready."),
            ("rule", "If the seed is ready, then the result is complete."),
        ),
        "question": "What is the state of result?",
        "atoms": (("state", ("seed", "ready")), ("state", ("result", "complete"))),
        "factor_polarities": (1, 1),
        "disposition": "answer",
    },
    {
        "id": "negative",
        "sources": (("negative", "The system is not safe."),),
        "question": "Is the system safe?",
        "atoms": (("safety", ("system", "safe")),),
        "factor_polarities": (-1,),
        "disposition": "answer",
    },
    {
        "id": "alternatives",
        "sources": (
            ("choice-a", "The item has choice A."),
            ("choice-b", "The item has choice B."),
        ),
        "question": "Which choice does item have?",
        "atoms": (("choice", ("item", "a")), ("choice", ("item", "b"))),
        "factor_polarities": (1, 1),
        "disposition": "alternatives",
    },
    {
        "id": "ambiguous",
        "sources": (("ambiguous-data", "The color of the sky is blue."),),
        "question": "What is it?",
        "atoms": (("color", ("sky", "blue")),),
        "factor_polarities": (1,),
        "disposition": "clarification_required",
    },
)


def _source(root, source_id: str, text: str) -> SourceEnvelope:
    return SourceEnvelope.from_text(
        tenant_id=root.tenant_id, reality_id=root.reality_id, source_id=source_id,
        tier="primary", text=text, authority=root.prior("primary"),
    )


def _run_once(workspace: Path, run_index: int) -> dict[str, Any]:
    bridge = MiniMaxBEACompilerBridge(workspace)
    results = []
    semantic_fingerprints = []
    replay = []
    for case in CASES:
        case_workspace = workspace / f"{case['id']}-{run_index}"
        runtime = BEARuntime.open(
            case_workspace, document_bridge=bridge, request_bridge=bridge,
        )
        runtime.init(ROOT)
        reports = []
        envelopes = {}
        for source_id, text in case["sources"]:
            envelope = _source(runtime.root, source_id, text)
            envelopes[source_id] = envelope
            runtime.ingest(
                envelope, idempotency_key=f"{case['id']}:{source_id}", strict_language=True,
            )
            reports.append(runtime.compilation_report(source_id))
        field = runtime.store.load_generation()
        actual_atoms = tuple(sorted((item.predicate, item.arguments) for item in field.atoms))
        expected_atoms = tuple(sorted(case["atoms"]))
        actual_polarities = tuple(sorted(item.outcome.polarity for item in field.factors))
        expected_polarities = tuple(sorted(case["factor_polarities"]))
        target = None
        try:
            program = bridge.compile_request(
                case["question"], field, runtime.root,
                request_id=f"{case['id']}-{run_index}", session_id="main",
            )
            target = (program.target.predicate, program.target.arguments)
            answer = runtime.ask_program(program)
        except (OSError, RuntimeError, TypeError, ValueError):
            answer = runtime.ask(QueryRequest(
                runtime.root.tenant_id, runtime.root.reality_id, "main",
                f"{case['id']}-{run_index}", case["question"],
            ))
        grounding_exact = not any(report["rejected_proposals"] for report in reports)
        if grounding_exact:
            try:
                for item in field.provenance:
                    item.span.validate(envelopes[item.source_id])
            except (KeyError, TypeError, ValueError):
                grounding_exact = False
        semantic_fingerprints.append((case["id"], actual_atoms, actual_polarities))
        if answer.canonical.disposition != "clarification_required":
            replay.append(runtime.replay(answer.canonical.authorization_sha256)["verified"])
        results.append({
            "case_id": case["id"],
            "grounding_exact": grounding_exact,
            "atoms_exact": actual_atoms == expected_atoms,
            "factors_exact": actual_polarities == expected_polarities,
            "disposition_exact": answer.canonical.disposition == case["disposition"],
            "actual_disposition": answer.canonical.disposition,
            "target": target,
            "verified": answer.certificate.verified,
        })
        runtime.close()
    return {
        "results": tuple(results),
        "semantic_fingerprint": tuple(semantic_fingerprints),
        "provider_free_replay": all(replay),
    }


def run(
    *,
    authorize_cost: bool = False,
    panel: str = "frozen",
    repeats: int = 3,
    artifact_dir: Path | None = None,
) -> dict[str, Any]:
    load_local_environment()
    if not authorize_cost:
        return {"status": "not_run", "reason": "COST_AUTHORIZATION_REQUIRED"}
    if not os.environ.get("MINIMAX_API_KEY"):
        return {"status": "not_run", "reason": "MINIMAX_API_KEY_REQUIRED"}
    if panel == "python-document":
        from .python_document_qualify import run as run_python_document

        if artifact_dir is None:
            artifact_dir = Path.cwd() / "workspaces/parasite-v19-python-document-r1"
        value = run_python_document(repeats=repeats, artifact_dir=artifact_dir)
        return {
            "status": "passed" if value["classification"] == "CONTROLLED_PASS" else "failed",
            **value,
        }
    if panel != "frozen":
        raise ValueError("BEA_LANGUAGE_PANEL_INVALID")
    if not 1 <= repeats <= 3:
        raise ValueError("BEA_LANGUAGE_REPEATS_INVALID")
    try:
        with tempfile.TemporaryDirectory(prefix="parasite-bea-language-") as temporary:
            runs = tuple(_run_once(Path(temporary), index) for index in range(repeats))
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return {"status": "failed", "reason": str(exc)}
    rows = tuple(row for item in runs for row in item["results"])
    exact_grounding = sum(item["grounding_exact"] for item in rows) / len(rows)
    atom_precision = sum(item["atoms_exact"] for item in rows) / len(rows)
    factor_precision = sum(item["factors_exact"] for item in rows) / len(rows)
    request_accuracy = sum(item["disposition_exact"] for item in rows) / len(rows)
    verification = sum(item["verified"] for item in rows) / len(rows)
    repeat_agreement = float(len({repr(item["semantic_fingerprint"]) for item in runs}) == 1)
    replay_agreement = float(all(item["provider_free_replay"] for item in runs))
    metrics = {
        "exact_evidence_grounding": exact_grounding,
        "accepted_atom_precision": atom_precision,
        "accepted_atom_recall": atom_precision,
        "accepted_factor_precision": factor_precision,
        "accepted_factor_recall": factor_precision,
        "natural_request_accuracy": request_accuracy,
        "optimizer_verifier_agreement": verification,
        "semantic_repeat_agreement": repeat_agreement,
        "provider_free_replay_agreement": replay_agreement,
    }
    return {
        "status": "passed" if all(value == 1.0 for value in metrics.values()) else "failed",
        "model": "MiniMax-M2.7", "runs": repeats, "case_count": len(CASES),
        "metrics": metrics, "cases": rows,
    }
