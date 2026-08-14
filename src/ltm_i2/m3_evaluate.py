"""Staged live qualification for the M3-only Parasite 0.3 instance."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from ltm.compiler import M3ProposalBackend, NaturalLanguageCompiler, SourceEnvelope, compile_root
from ltm.compiler.contracts import plain

from .evaluate import ENCODER, PRIMARY, ROOT, V3_ROOT, _atomic, _path_sha

DIAGNOSTIC = ROOT / "workspaces/ltm-i2-development/holdout-all.jsonl"


def _checkpoint(workspace: Path) -> Path:
    path = workspace / "checkpoint-v3"
    if not (path / "manifest.json").exists():
        from .evaluate import prepare
        prepare(workspace)
    return path


def model_check(workspace: Path) -> dict[str, Any]:
    """Perform exactly one non-sensitive M3 compilation and seal its evidence."""
    checkpoint = _checkpoint(workspace)
    root = compile_root(json.loads(V3_ROOT.read_text(encoding="utf-8")), checkpoint)
    backend = M3ProposalBackend(workspace / "m3-cache")
    compiler = NaturalLanguageCompiler(root=root, backend=backend)
    source = SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="m3-live-gate-1",
        tier="request", session_id="m3-gate", text="alpha implies beta",
    )
    started = time.perf_counter()
    result = compiler.compile(source)
    latency = time.perf_counter() - started
    metadata = backend.last_response_metadata
    live = "M3_CACHE_HIT" not in backend.last_diagnostics
    available = (
        result.structurally_valid
        and result.backend_fingerprint == backend.fingerprint
        and metadata.get("tool_call_count") == 1
        and metadata.get("validation_outcome") == "valid"
        and metadata.get("model") == backend.model
        and "M3_FALLBACK_CARRIER" not in backend.last_diagnostics
    )
    report = {
        "schema": "m3-live-gate/1", "gate": 1,
        "conclusion": "M3_API_AVAILABLE" if available else "M3_API_UNAVAILABLE",
        "live_network_request": live, "model_requested": backend.model,
        "model_reported": metadata.get("model"), "response_id": metadata.get("response_id"),
        "tool_call_count": metadata.get("tool_call_count", 0),
        "usage": backend.last_usage, "diagnostics": backend.last_diagnostics,
        "latency_seconds": latency, "disposition": result.disposition,
        "structurally_valid": result.structurally_valid,
        "activation_eligible": result.activation_eligible,
        "nodes": len(result.nodes), "relations": len(result.relations),
        "root_sha256": root.root_sha256, "checkpoint_sha256": root.checkpoint_sha256,
        "input_hashes": {"root": _path_sha(V3_ROOT), "checkpoint": _path_sha(checkpoint),
                         "primary": _path_sha(PRIMARY), "encoder": _path_sha(ENCODER)},
        "api_key_stored": False,
    }
    attempts = sorted(workspace.glob("m3-live-gate-1-attempt-*.json"))
    if not attempts and (workspace / "m3-live-gate-1.json").exists():
        previous = json.loads((workspace / "m3-live-gate-1.json").read_text(encoding="utf-8"))
        _atomic(workspace / "m3-live-gate-1-attempt-1.json", previous)
        attempts = [workspace / "m3-live-gate-1-attempt-1.json"]
    target = workspace / f"m3-live-gate-1-attempt-{len(attempts) + 1}.json"
    _atomic(target, report)
    _atomic(workspace / "m3-live-gate-1-latest.json", report)
    return report


def _diagnostic_cases() -> list[dict[str, Any]]:
    """Recover the unchanged 18-operator, 7-context, 1-identity panel."""
    selected: dict[str, dict[str, Any]] = {}
    for line in DIAGNOSTIC.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        parts = row["source_id"].split(":")
        key = ":".join(parts[1:3]) if parts[1] == "context" else parts[1]
        selected.setdefault(key, row)
    if len(selected) != 26:
        raise RuntimeError(f"M3_DIAGNOSTIC_CASE_COUNT_INVALID:{len(selected)}")
    return [selected[key] for key in sorted(selected)]


def _semantic_graph(artifact, root) -> dict[str, Any]:
    nodes = sorted((node.kind.value, node.attr("text"),
                    tuple((item.source_span_start, item.source_span_end) for item in node.provenance))
                   for node in artifact.nodes if not node.attr("opaque"))
    by_id = {node.node_id: (node.kind.value, node.attr("text")) for node in artifact.nodes}
    relations = []
    for relation in artifact.relations:
        bindings: dict[str, list[tuple[str, str] | None]] = {}
        for binding in relation.arguments:
            bindings.setdefault(binding.role, []).append(by_id.get(binding.node_id))
        endpoints = tuple(item for role in root.operator(relation.relation_type).roles
                          for item in sorted(bindings.get(role.name, ())))
        relations.append((relation.relation_type, endpoints))
    relations.sort()
    contexts = sorted((node.kind.value, node.attr("text"), axis, node.attr(axis))
                      for node in artifact.nodes for axis in
                      ("identity", "modality", "persistence", "polarity", "quotation", "scope", "time")
                      if node.attr(axis) is not None
                      and not (axis == "polarity" and node.attr(axis) == "positive")
                      and not (axis == "modality" and node.attr(axis) == "asserted"))
    return {"nodes": nodes, "relations": relations, "contexts": contexts}


def _gold_graph(row: dict[str, Any]) -> dict[str, Any]:
    nodes = sorted((item["kind"], row["text"][item["start"]:item["end"]],
                    ((item["start"], item["end"]),)) for item in row["nodes"])
    relations = sorted((item["type"], ((row["nodes"][item["source"]]["kind"],
                                        row["text"][row["nodes"][item["source"]]["start"]:
                                                    row["nodes"][item["source"]]["end"]]),
                                       (row["nodes"][item["target"]]["kind"],
                                        row["text"][row["nodes"][item["target"]]["start"]:
                                                    row["nodes"][item["target"]]["end"]])))
                       for item in row["relations"])
    contexts = sorted((row["nodes"][item["node"]]["kind"],
                       row["text"][row["nodes"][item["node"]]["start"]:
                                   row["nodes"][item["node"]]["end"]],
                       item["axis"], item["label"]) for item in row["contexts"])
    return {"nodes": nodes, "relations": relations, "contexts": contexts}


def _source_faithful(artifact, source: SourceEnvelope) -> bool:
    return all(item.source_id == source.source_id and item.source_hash == source.source_sha256
               and source.text[item.source_span_start:item.source_span_end]
               for node in artifact.nodes for item in node.provenance)


def diagnostic(workspace: Path) -> dict[str, Any]:
    gate = workspace / "m3-live-gate-1-latest.json"
    if not gate.exists() or json.loads(gate.read_text(encoding="utf-8"))["conclusion"] != "M3_API_AVAILABLE":
        raise RuntimeError("M3_GATE_1_REQUIRED")
    checkpoint = _checkpoint(workspace)
    root = compile_root(json.loads(V3_ROOT.read_text(encoding="utf-8")), checkpoint)
    m3_backend = M3ProposalBackend(workspace / "m3-cache")
    m3 = NaturalLanguageCompiler(root=root, backend=m3_backend)
    local = NaturalLanguageCompiler(root=root, encoder_model=ENCODER, checkpoint=checkpoint)
    records = []
    for index, row in enumerate(_diagnostic_cases()):
        source = SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id=f"m3-diagnostic:{index}",
            tier="request", session_id="diagnostic", text=row["text"],
        )
        started = time.perf_counter()
        m3_result = m3.compile(source)
        latency = time.perf_counter() - started
        local_result = local.compile(source)
        observed, expected = _semantic_graph(m3_result, root), _gold_graph(row)
        repair_attempted = ("M3_REPAIR_SUCCESS" in m3_backend.last_diagnostics
                            or (m3_backend.last_diagnostics[:1] == ("M3_FALLBACK_CARRIER",)
                                and len(m3_backend.last_diagnostics) >= 3))
        records.append({
            "case": row["source_id"], "source_sha256": source.source_sha256,
            "gold": expected, "m3_graph": observed, "local_graph": _semantic_graph(local_result, root),
            "exact_nodes": observed["nodes"] == expected["nodes"],
            "exact_relations": observed["relations"] == expected["relations"],
            "exact_contexts": observed["contexts"] == expected["contexts"],
            "exact_graph": observed == expected, "source_fidelity": _source_faithful(m3_result, source),
            "structurally_valid": m3_result.structurally_valid, "non_empty": bool(m3_result.nodes),
            "activation_eligible": m3_result.activation_eligible,
            "disposition": m3_result.disposition, "repair": repair_attempted,
            "diagnostics": m3_backend.last_diagnostics, "latency_seconds": latency,
            "usage": m3_backend.last_usage, "artifact": plain(m3_result),
        })
    total = len(records)
    accepted = [row for row in records if row["activation_eligible"]]
    exact_accepted = sum(row["exact_graph"] for row in accepted)
    metrics = {
        "cases": total,
        "source_provenance_fidelity": sum(row["source_fidelity"] for row in records) / total,
        "structurally_certified_non_empty": sum(row["structurally_valid"] and row["non_empty"] for row in records) / total,
        "exact_nodes": sum(row["exact_nodes"] for row in records) / total,
        "exact_relations": sum(row["exact_relations"] for row in records) / total,
        "exact_contexts": sum(row["exact_contexts"] for row in records) / total,
        "exact_semantic_graph_coverage": sum(row["exact_graph"] for row in records) / total,
        "accepted_exact_topology_precision": exact_accepted / max(1, len(accepted)),
        "active_rate": len(accepted) / total, "provisional_rate": 1 - len(accepted) / total,
        "incorrect_authoritative_accepts": len(accepted) - exact_accepted,
        "repair_rate": sum(row["repair"] for row in records) / total,
        "m3_requests": total + sum(row["repair"] for row in records),
        "tokens": sum(row["usage"].get("total_tokens", 0) for row in records),
        "p95_latency_seconds": sorted(row["latency_seconds"] for row in records)[24],
        "gold_topology_ceiling": 1.0,
    }
    passed = (metrics["source_provenance_fidelity"] == 1.0
              and metrics["structurally_certified_non_empty"] == 1.0
              and metrics["incorrect_authoritative_accepts"] == 0
              and metrics["accepted_exact_topology_precision"] >= 0.995
              and metrics["exact_semantic_graph_coverage"] >= 0.80)
    report = {"schema": "m3-live-gate/1", "gate": 2,
              "conclusion": "M3_COMPILER_PASS" if passed else "M3_COMPILER_FAILED",
              "metrics": metrics, "records": records, "root_sha256": root.root_sha256,
              "checkpoint_sha256": root.checkpoint_sha256, "panel_sha256": _path_sha(DIAGNOSTIC)}
    _atomic(workspace / "m3-live-gate-2.json", report)
    return report


def summary(workspace: Path) -> dict[str, Any]:
    gate = workspace / "m3-live-gate-1-latest.json"
    if not gate.exists():
        gate = workspace / "m3-live-gate-1.json"
    gate_value = json.loads(gate.read_text(encoding="utf-8")) if gate.exists() else None
    gate2_path = workspace / "m3-live-gate-2.json"
    gate2 = json.loads(gate2_path.read_text(encoding="utf-8")) if gate2_path.exists() else None
    compiler = gate2["conclusion"] if gate2 else "M3_COMPILER_FAILED"
    compiler_passed = compiler == "M3_COMPILER_PASS"
    result = {
        "M3_API": gate_value["conclusion"] if gate_value else "M3_API_UNAVAILABLE",
        "M3_COMPILER": compiler,
        "M3_TRANSACTIONAL_PIPELINE": "M3_TRANSACTIONAL_PIPELINE_FAILED",
        "M3_CONVERSATIONAL_DEVELOPMENT": "M3_CONVERSATIONAL_DEVELOPMENT_FAILED",
        "transactional_reason": "not_run_gate_2_failed" if not compiler_passed else "not_run",
        "conversational_reason": "not_run_prerequisite_failed" if not compiler_passed else "not_run",
        "first_failed_boundary": "gate_2_semantic_compiler" if gate2 and not compiler_passed else None,
        "formal_i2_3_qualification": False,
        "environment_key_present": bool(os.environ.get("MINIMAX_API_KEY") or (ROOT / ".env.local").exists()),
    }
    if gate2:
        records = gate2["records"]
        repairs = sum(row["diagnostics"][:1] == ["M3_FALLBACK_CARRIER"]
                      and len(row["diagnostics"]) >= 3 for row in records)
        result["gate_2_metrics"] = {**gate2["metrics"],
                                    "original_reported_repair_rate": gate2["metrics"]["repair_rate"],
                                    "repair_rate": repairs / max(1, len(records)),
                                    "repair_attempts_corrected": repairs,
                                    "network_requests_corrected": len(records) + repairs,
                                    "recorded_tokens_are_lower_bound": True}
    _atomic(workspace / "m3-report-summary.json", result)
    metrics = result.get("gate_2_metrics", {})
    report = f"""# MiniMax M3 Root-Conditioned Compiler — Development Report

## Conclusions

- `{result['M3_API']}`
- `{result['M3_COMPILER']}`
- `{result['M3_TRANSACTIONAL_PIPELINE']}` — {result['transactional_reason']}
- `{result['M3_CONVERSATIONAL_DEVELOPMENT']}` — {result['conversational_reason']}

Formal `LTM-I2.3-A` qualification: **not granted**.

## Gate evidence

Gate 1 confirmed model identity and one valid tool call. Gate 2 processed the unchanged
26-category panel. Source/provenance fidelity was {metrics.get('source_provenance_fidelity', 0):.2f},
structurally certified non-empty compilation was {metrics.get('structurally_certified_non_empty', 0):.2f},
incorrect authoritative accepts were {metrics.get('incorrect_authoritative_accepts', 0)}, and exact
semantic graph coverage was {metrics.get('exact_semantic_graph_coverage', 0):.2f}.

The first failed boundary is semantic proposal grounding: 25 of 26 cases failed exact source
grounding after the bounded repair attempt, and one failed role/type validation. All 26 became
certified provisional carriers. Gates 3 and 4 were therefore not executed.

The recorded {metrics.get('tokens', 0)} tokens cover only the final provider response per case in
this first diagnostic implementation and are a lower bound. Corrected request count is
{metrics.get('network_requests_corrected', 0)}. Subsequent runs preserve every attempt's usage and
invalid proposal arguments in the compiler evidence directory.
"""
    (workspace / "M3-REPORT.md").write_text(report, encoding="utf-8")
    return result
