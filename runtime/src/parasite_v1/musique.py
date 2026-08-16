"""Sealed gold-context MuSiQue multihop measurement."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import replace
from itertools import pairwise, product
from pathlib import Path
from typing import Any

import numpy as np

from .anthropic_transport import MiniMaxAnthropicTransport
from .compiler import LocalEncoder
from .contracts import (
    FlowProblem,
    QueryRequest,
    RootProgram,
    SourceEnvelope,
    canonical,
    digest,
    plain,
)
from .environment import load_local_environment
from .hotpot import LiveBudget
from .observations import snapshot as observation_snapshot
from .optimizer import optimize
from .runtime import ParasiteRuntime
from .verifier import solve_oracle

ROOT_V15 = Path(__file__).resolve().parents[2] / "config" / "root-v15.json"
ROOT_V16 = Path(__file__).resolve().parents[2] / "config" / "root-v16.json"
REVISION = "parasite-v1-musique-live/7"
SEED = "parasite-v14-musique-gold-12/1"


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(value), encoding="utf-8")
    os.replace(temporary, path)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rows(path: Path) -> list[dict[str, Any]]:
    values = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    if not values or not all(isinstance(item, dict) for item in values):
        raise ValueError("MUSIQUE_DATASET_INVALID")
    return values


def _depth(item: dict[str, Any]) -> int:
    match = re.match(r"([234])hop", str(item.get("id", "")))
    if match is None:
        raise ValueError("MUSIQUE_CASE_ID_INVALID")
    return int(match.group(1))


def _selected(rows: list[dict[str, Any]], profile: str, case_id: str | None) -> list[dict[str, Any]]:
    if profile == "single":
        matches = [item for item in rows if item.get("answerable") is True and item.get("id") == case_id]
        if len(matches) != 1 or _depth(matches[0]) != 2:
            raise ValueError("MUSIQUE_SINGLE_CASE_INVALID")
        return matches
    if profile not in {"gold-12", "calibration-6", "holdout-6"} or case_id is not None:
        raise ValueError("MUSIQUE_PROFILE_INVALID")
    output = []
    for depth in (2, 3, 4):
        candidates = [item for item in rows if item.get("answerable") is True and _depth(item) == depth]
        ordered = sorted(candidates, key=lambda item: hashlib.sha256(
            f"{SEED}:{item['id']}".encode()
        ).hexdigest())
        if len(ordered) < 4:
            raise ValueError("MUSIQUE_SAMPLE_INCOMPLETE")
        selected = ordered[:4]
        output.extend(
            selected[:2] if profile == "calibration-6"
            else selected[2:] if profile == "holdout-6"
            else selected
        )
    return output


def _profile_count(profile: str) -> int:
    return 1 if profile == "single" else 6 if profile in {"calibration-6", "holdout-6"} else 12


def _run_name(profile: str) -> str:
    return "musique-single.json" if profile == "single" else f"musique-{profile}.json"


def prepare(workspace: Path, dataset: Path, root_path: Path = ROOT_V15, *,
            profile: str = "gold-12", case_id: str | None = None) -> dict[str, Any]:
    if (workspace / "musique-blinded.json").exists() or (workspace / "musique-gold.json").exists():
        raise ValueError("MUSIQUE_PREPARATION_EXISTS")
    root = RootProgram.load(root_path)
    dataset_sha256 = _sha(dataset)
    blinded, gold = [], {}
    for item in _selected(_rows(dataset), profile, case_id):
        supports = tuple(int(row["paragraph_support_idx"]) for row in item["question_decomposition"])
        paragraphs = {int(row["idx"]): row for row in item["paragraphs"]}
        if len(supports) != _depth(item) or any(index not in paragraphs for index in supports):
            raise ValueError("MUSIQUE_SUPPORT_INVALID")
        contexts = []
        support_ids = []
        for index in supports:
            paragraph = paragraphs[index]
            source_id = f"mq_{digest((item['id'], index))[:24]}"
            contexts.append({"source_id": source_id, "title": str(paragraph["title"]),
                             "text": str(paragraph["paragraph_text"])})
            support_ids.append(source_id)
        blinded.append({"case_id": str(item["id"]), "hop_depth": _depth(item),
                        "question": str(item["question"]), "contexts": contexts})
        gold[str(item["id"])] = {
            "answer": str(item["answer"]), "aliases": tuple(str(value) for value in item.get("answer_aliases", ())),
            "support_source_ids": tuple(support_ids), "decomposition": item["question_decomposition"],
        }
    payload = {"revision": REVISION, "root_sha256": root.sha256, "dataset_sha256": dataset_sha256,
               "profile": profile, "case_id": case_id,
               "sample_seed": SEED, "case_count": len(blinded), "cases": blinded}
    _atomic(workspace / "musique-blinded.json", payload)
    _atomic(workspace / "musique-gold.json", {"revision": REVISION, "dataset_sha256": dataset_sha256,
                                                "cases": gold})
    return {"execution_status": "complete", "case_count": len(blinded), "root_sha256": root.sha256,
            "dataset_sha256": dataset_sha256, "payload_sha256": digest(payload)}


def _encoder(root: RootProgram) -> LocalEncoder:
    path = Path(root.encoder_path)
    if not path.is_absolute():
        path = Path.cwd() / path
    if not path.exists():
        path = Path(__file__).resolve().parents[3] / root.encoder_path
    return LocalEncoder(path)


def _preflight(root: RootProgram) -> dict[str, Any]:
    payload = {"model": root.model, "messages": [
                   {"role": "system", "content": "You must call musique_preflight exactly once. Do not answer with text."},
                   {"role": "user", "content": "Call musique_preflight with value 1 now."},
               ],
               "tools": [{"type": "function", "function": {"name": "musique_preflight",
                          "description": "MuSiQue benchmark transport probe.",
                          "parameters": {"type": "object", "properties": {"value": {"type": "integer"}},
                                         "required": ["value"], "additionalProperties": False}}}],
               "tool_choice": {"type": "tool", "name": "musique_preflight"}, "max_completion_tokens": 512,
               "temperature": 0.0}
    try:
        response = MiniMaxAnthropicTransport(root.endpoint, 20)(payload, os.environ["MINIMAX_API_KEY"])
        calls = response["choices"][0]["message"]["tool_calls"]
        if response.get("model") != root.model or len(calls) != 1 or calls[0]["function"]["name"] != "musique_preflight":
            raise ValueError("PREFLIGHT_TOOL_CALL_INVALID")
        return {"passed": True, "model": response["model"], "response_id": response.get("id"),
                "usage": response.get("usage", {}), "failure_codes": []}
    except (KeyError, RuntimeError, TypeError, ValueError) as exc:
        return {"passed": False, "model": root.model, "failure_codes": [str(exc) or type(exc).__name__]}


def _offline_transport(*_args: Any, **_kwargs: Any) -> dict[str, Any]:
    raise RuntimeError("PROVIDER_REPLAY_FORBIDDEN")


_RETRYABLE = frozenset({"PROVIDER_UNAVAILABLE", "PROVIDER_RATE_LIMITED", "PROVIDER_SERVICE_ERROR", "PROVIDER_TIMEOUT"})


def _codes(record: dict[str, Any]) -> set[str]:
    return {str(value) for value in record.get("failure_codes", ())}


def _attempts(workspace: Path, case_id: str) -> list[dict[str, Any]]:
    directory = workspace / "attempts" / case_id
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(directory.glob("*.json"))] if directory.is_dir() else []


def _summary_path(workspace: Path, case_id: str) -> Path:
    return workspace / "case-summaries" / f"{case_id}.json"


def _write_attempt(workspace: Path, case: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    prior = _attempts(workspace, case["case_id"])
    value = {"revision": REVISION, "case_id": case["case_id"], "hop_depth": case["hop_depth"],
             "attempt": len(prior) + 1, "record": record}
    value["attempt_sha256"] = digest(value)
    _atomic(workspace / "attempts" / case["case_id"] / f"{value['attempt']:03d}-{value['attempt_sha256']}.json", value)
    return value


def _diagnosis(case_workspace: Path, record: dict[str, Any]) -> dict[str, Any]:
    answer = record.get("answer") or {}
    canonical_result = answer.get("canonical") or {}
    request_id = f"musique:{record['case_id']}"
    observed = observation_snapshot(case_workspace, request_id)
    values = observed["snapshot"]
    reasons = []
    if canonical_result.get("abstention_reason") == "NO_SATISFIABLE_PATH":
        start = values.get("start_relevance", ())
        goal = values.get("goal_relevance", ())
        edges = values.get("compatibility_edges", ())
        cues = values.get("cue_relevance") or ()
        if not start or max(start) <= 0:
            reasons.append("NO_GROUNDED_START")
        if not edges:
            reasons.append("NO_OUTGOING_COMPATIBLE_TRANSITION")
        if not goal or max(goal) <= 0:
            reasons.append("NO_ELIGIBLE_TERMINAL")
        if cues and any(not row or max(row) <= 0 for row in cues):
            reasons.append("NO_CUE_COMPATIBLE_PATH")
        if not reasons:
            reasons.append("NO_COMPLETE_PATH_WITHIN_FOUR_HOPS")
    return {"timeline": observed["timeline"], "field_selection": values.get("field_selection"),
            "field_mumbrane_ids": values.get("field_mumbrane_ids", ()),
            "problem_mumbrane_ids": values.get("problem_mumbrane_ids", ()),
            "eligible_mumbrane_count": values.get("eligible_mumbrane_count"),
            "prompt_boundary": values.get("prompt_boundary"),
            "energy_inputs": {key: values.get(key) for key in (
                "start_relevance", "goal_relevance", "context_relevance", "compatibility_edges",
            )},
            "raw_energy_inputs": values.get("raw_energy_inputs"),
            "optimizer": values.get("optimizer"), "oracle": values.get("oracle"),
            "optimizer_oracle_agreement": values.get("optimizer_oracle_agreement"),
            "diagnosis": reasons, "observation_sha256": digest(observed)}


def _case(workspace: Path, case: dict[str, Any], root: RootProgram, encoder: LocalEncoder,
          budget: LiveBudget, *, full_field: bool, root_path: Path) -> dict[str, Any]:
    started = time.monotonic()
    runtime = ParasiteRuntime.open(workspace, encoder=encoder, compiler_transport=budget.compiler_transport,
                                   decoder_transport=budget.decoder_transport,
                                   field_selection="full_field" if full_field else "minimap")
    receipts = []
    answer = None
    try:
        runtime.init(root_path)
        for context in case["contexts"]:
            source = SourceEnvelope.from_text(tenant_id=root.tenant_id, reality_id=root.reality_id,
                                              source_id=context["source_id"], tier="weight", text=context["text"],
                                              origin=f"musique://{case['case_id']}/{context['title']}")
            receipts.append(plain(runtime.ingest(source, idempotency_key=f"musique:{case['case_id']}:{context['source_id']}")))
        answer = runtime.ask(QueryRequest(root.tenant_id, root.reality_id, "musique", f"musique:{case['case_id']}", case["question"]))
        generation, field = runtime.store.pin("musique")
        source_by_mumbrane = {item.mumbrane_id: item.source_id for item in field}
        selected_sources = tuple(sorted({source_by_mumbrane[item] for item in answer.canonical.selected_mumbranes
                                         if item in source_by_mumbrane}))
        verified = runtime.replay(answer.canonical.result_sha256).get("verified", False)
        generation_manifest = json.loads((workspace / "generations" / generation / "manifest.json").read_text())
        record = {"case_id": case["case_id"], "hop_depth": case["hop_depth"], "terminal": True,
                "source_receipts": receipts, "answer": plain(answer), "selected_source_ids": selected_sources,
                "field_relations": tuple({"mumbrane_id": item.mumbrane_id, "source_id": item.source_id,
                                           "from_texts": item.inbound_identity_texts,
                                           "to_texts": item.outbound_identity_texts,
                                           "eligible": item.directional_evidence_eligible} for item in field),
                "alias_artifact_sha256": generation_manifest.get("alias_sha256"),
                "minimap_artifact_count": sum(1 for _ in workspace.rglob("*minimap*")),
                "replay_verified": verified,
                "duration_ms": round((time.monotonic() - started) * 1000, 3)}
        return {**record, "reasoning_diagnosis": _diagnosis(workspace, record)}
    except (OSError, RuntimeError, TypeError, ValueError, KeyError) as exc:
        return {"case_id": case["case_id"], "hop_depth": case["hop_depth"], "terminal": True,
                "source_receipts": receipts, "answer": plain(answer) if answer is not None else None,
                "replay_verified": False, "failure_codes": [str(exc) or type(exc).__name__],
                "duration_ms": round((time.monotonic() - started) * 1000, 3)}
    finally:
        runtime.close()


def _v16_open_goal_preflight(record: dict[str, Any]) -> dict[str, Any]:
    """Fail closed before spending on the panel when the generic open-goal lane is absent."""
    diagnostic = record.get("reasoning_diagnosis", {})
    boundary = diagnostic.get("prompt_boundary") or {}
    answer = record.get("answer") or {}
    canonical_result = answer.get("canonical") or {}
    field_ids = tuple(diagnostic.get("field_mumbrane_ids", ()))
    problem_ids = tuple(diagnostic.get("problem_mumbrane_ids", ()))
    timeline = tuple(diagnostic.get("timeline", ()))
    field_selection = diagnostic.get("field_selection")
    selection_mode = field_selection.get("mode") if isinstance(field_selection, dict) else field_selection
    passed = (
        record.get("hop_depth") == 2
        and boundary.get("goal_mode") == "open"
        and selection_mode == "full_field"
        and set(problem_ids).issubset(field_ids)
        and len(problem_ids) == diagnostic.get("eligible_mumbrane_count")
        and "minimap_built" not in timeline
        and canonical_result.get("disposition") == "answer"
        and bool(diagnostic.get("optimizer_oracle_agreement"))
        and bool(record.get("replay_verified"))
    )
    return {"passed": passed, "case_id": record.get("case_id"), "hop_depth": record.get("hop_depth"),
            "goal_mode": boundary.get("goal_mode"), "field_mumbrane_count": len(field_ids),
            "problem_mumbrane_count": len(problem_ids), "timeline": timeline,
            "failure_codes": () if passed else ("V16_OPEN_GOAL_PREFLIGHT_FAILED",)}


def run(workspace: Path, profile: str, authorize_cost: bool, *, full_field: bool = False,
        case_limit: int | None = None, finalize: bool = False, root_path: Path = ROOT_V15,
        case_id: str | None = None) -> dict[str, Any]:
    load_local_environment()
    if case_limit is not None and case_limit < 1:
        raise ValueError("MUSIQUE_CASE_LIMIT_INVALID")
    if profile not in {"gold-12", "single", "calibration-6", "holdout-6"} or (profile == "single") != (case_id is not None):
        raise ValueError("MUSIQUE_PROFILE_INVALID")
    root = RootProgram.load(root_path)
    full_field = full_field or root.revision == "parasite-root/vector-native-16"
    if finalize:
        return finalize_run(workspace, profile, full_field=full_field, root_path=root_path,
                            case_id=case_id)
    if not authorize_cost:
        return {"execution_status": "failed", "failure_codes": ["LIVE_COST_AUTHORIZATION_REQUIRED"]}
    if not os.environ.get("MINIMAX_API_KEY"):
        return {"execution_status": "failed", "failure_codes": ["COMPILER_UNAVAILABLE"]}
    manifest = json.loads((workspace / "musique-blinded.json").read_text(encoding="utf-8"))
    expected_count = _profile_count(profile)
    if (manifest.get("root_sha256") != root.sha256
            or manifest.get("profile", "gold-12") != profile
            or manifest.get("case_id") != case_id
            or len(manifest.get("cases", ())) != expected_count):
        return {"execution_status": "failed", "failure_codes": ["MUSIQUE_MANIFEST_INVALID"]}
    preflight_path = workspace / "preflight.json"
    cached_preflight = json.loads(preflight_path.read_text(encoding="utf-8")) if preflight_path.exists() else None
    preflight = cached_preflight if cached_preflight and cached_preflight.get("root_sha256") == root.sha256 else _preflight(root)
    if not preflight_path.exists() and preflight["passed"]:
        _atomic(preflight_path, {"root_sha256": root.sha256, **preflight})
    if not preflight["passed"]:
        return {"execution_status": "failed", "preflight": preflight, "failure_codes": preflight["failure_codes"]}
    started = time.monotonic()
    budget = LiveBudget(workspace / "provider-cache", 11 if profile == "single" else 159,
                        root_path=root_path, timeout_seconds=30 if profile == "single" else 20,
                        maximum_attempts=2 if profile == "single" else 1)
    encoder = _encoder(root)
    records = []
    completed = 0
    open_goal_preflight_path = workspace / "open-goal-preflight.json"
    open_goal_preflight = json.loads(open_goal_preflight_path.read_text()) if open_goal_preflight_path.exists() else None
    for case in manifest["cases"]:
        summary = _summary_path(workspace, case["case_id"])
        if summary.exists():
            record = json.loads(summary.read_text(encoding="utf-8"))["record"]
            records.append(record)
            if root.revision == "parasite-root/vector-native-16" and open_goal_preflight is None:
                open_goal_preflight = _v16_open_goal_preflight(record)
                _atomic(open_goal_preflight_path, open_goal_preflight)
                if not open_goal_preflight["passed"] and profile == "gold-12":
                    break
            continue
        previous = _attempts(workspace, case["case_id"])
        maximum_case_attempts = 1 if profile == "single" else 3
        if ((previous and not (_codes(previous[-1]["record"]) & _RETRYABLE))
                or len(previous) >= maximum_case_attempts):
            record = previous[-1]["record"]
            _atomic(summary, {"case_id": case["case_id"], "attempt_sha256": previous[-1]["attempt_sha256"], "record": record})
            records.append(record)
            continue
        if case_limit is not None and completed >= case_limit:
            break
        deadline = 240 if profile == "single" else 1200
        if time.monotonic() - started > deadline or budget.calls >= budget.maximum:
            break
        record = _case(workspace / "cases" / case["case_id"], case, root, encoder, budget,
                       full_field=full_field, root_path=root_path)
        attempt = _write_attempt(workspace, case, record)
        if not (_codes(record) & _RETRYABLE) or attempt["attempt"] >= maximum_case_attempts:
            _atomic(summary, {"case_id": case["case_id"], "attempt_sha256": attempt["attempt_sha256"], "record": record})
        records.append(record)
        completed += 1
        if root.revision == "parasite-root/vector-native-16" and open_goal_preflight is None:
            open_goal_preflight = _v16_open_goal_preflight(record)
            _atomic(open_goal_preflight_path, open_goal_preflight)
            if not open_goal_preflight["passed"] and profile == "gold-12":
                return {"revision": REVISION, "execution_status": "failed", "root_sha256": root.sha256,
                        "model": root.model, "field_selection": "full_field", "preflight": preflight,
                        "open_goal_preflight": open_goal_preflight, "records": records,
                        "provider_records": budget.records, "provider_calls": budget.calls,
                        "failure_codes": open_goal_preflight["failure_codes"]}
    if (profile == "gold-12" and root.revision == "parasite-root/vector-native-16"
            and open_goal_preflight is not None and not open_goal_preflight["passed"]):
        return {"revision": REVISION, "execution_status": "failed", "root_sha256": root.sha256,
                "model": root.model, "field_selection": "full_field", "preflight": preflight,
                "open_goal_preflight": open_goal_preflight, "records": records,
                "provider_records": budget.records, "provider_calls": budget.calls,
                "failure_codes": open_goal_preflight["failure_codes"]}
    key = os.environ["MINIMAX_API_KEY"].encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if path.is_file())
    replay = sum(bool(row.get("replay_verified")) for row in records) / len(records) if records else 0.0
    provider_calls = budget.calls + int(preflight_path.exists())
    progress = {"revision": REVISION, "root_sha256": root.sha256, "field_selection": "full_field" if full_field else "minimap",
                "manifest_sha256": digest(manifest), "completed_case_ids": sorted(path.stem for path in (workspace / "case-summaries").glob("*.json")) if (workspace / "case-summaries").exists() else (),
                "provider_calls_this_invocation": budget.calls, "preflight": preflight,
                "open_goal_preflight": open_goal_preflight}
    _atomic(workspace / "progress.json", progress)
    report = {"revision": REVISION, "execution_status": "complete" if len(progress["completed_case_ids"]) == expected_count else "in_progress",
              "root_sha256": root.sha256, "model": root.model, "profile": profile,
              "field_selection": "full_field" if full_field else "minimap", "preflight": preflight,
              "open_goal_preflight": open_goal_preflight,
              "records": records, "provider_records": budget.records, "provider_calls": provider_calls,
              "provider_call_ceiling": 12 if profile == "single" else 160, "replay_agreement": replay,
              "api_key_artifact_matches": leaks, "duration_ms": round((time.monotonic() - started) * 1000, 3),
              "api_key_stored": False}
    if open_goal_preflight is not None and not open_goal_preflight["passed"]:
        report["failure_codes"] = open_goal_preflight["failure_codes"]
        report["benchmark_status"] = "not_working"
    if report["execution_status"] == "complete":
        _atomic(workspace / _run_name(profile), {**report, "payload_sha256": digest(report)})
    return report


def finalize_run(workspace: Path, profile: str, *, full_field: bool, root_path: Path = ROOT_V15,
                 case_id: str | None = None) -> dict[str, Any]:
    root = RootProgram.load(root_path)
    full_field = full_field or root.revision == "parasite-root/vector-native-16"
    if profile not in {"gold-12", "single", "calibration-6", "holdout-6"} or not full_field:
        return {"execution_status": "failed", "failure_codes": ["MUSIQUE_FINALIZE_MODE_INVALID"]}
    manifest = json.loads((workspace / "musique-blinded.json").read_text(encoding="utf-8"))
    summaries = [_summary_path(workspace, case["case_id"]) for case in manifest["cases"]]
    if not all(path.exists() for path in summaries):
        return {"execution_status": "failed", "failure_codes": ["MUSIQUE_FINALIZE_INCOMPLETE"],
                "completed_cases": sum(path.exists() for path in summaries)}
    records = [json.loads(path.read_text(encoding="utf-8"))["record"] for path in summaries]
    key = os.environ.get("MINIMAX_API_KEY", "").encode()
    leaks = sum(key in path.read_bytes() for path in workspace.rglob("*") if key and path.is_file())
    replay = sum(bool(row.get("replay_verified")) for row in records) / len(records)
    if manifest.get("root_sha256") != root.sha256:
        return {"execution_status": "failed", "failure_codes": ["MUSIQUE_MANIFEST_ROOT_MISMATCH"]}
    preflight_path = workspace / "open-goal-preflight.json"
    open_goal_preflight = json.loads(preflight_path.read_text()) if preflight_path.exists() else None
    if (root.revision == "parasite-root/vector-native-16"
            and profile in {"gold-12", "single"}
            and not (open_goal_preflight or {}).get("passed")):
        return {"execution_status": "failed", "failure_codes": ["V16_OPEN_GOAL_PREFLIGHT_REQUIRED"]}
    report = {"revision": REVISION, "execution_status": "complete", "root_sha256": manifest["root_sha256"],
              "model": root.model, "profile": profile, "field_selection": "full_field",
              "open_goal_preflight": open_goal_preflight,
              "records": records, "replay_agreement": replay, "api_key_artifact_matches": leaks,
              "provider_calls": None, "api_key_stored": False}
    if profile == "single" and manifest.get("case_id") != case_id:
        return {"execution_status": "failed", "failure_codes": ["MUSIQUE_SINGLE_CASE_MISMATCH"]}
    output = _run_name(profile)
    _atomic(workspace / output, {**report, "payload_sha256": digest(report)})
    return report


def _normalize(value: str) -> str:
    value = re.sub(r"\b(a|an|the)\b", " ", value.casefold())
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def _f1(left: str, right: str) -> float:
    from collections import Counter
    lhs, rhs = _normalize(left).split(), _normalize(right).split()
    if not lhs or not rhs:
        return float(lhs == rhs)
    overlap = sum((Counter(lhs) & Counter(rhs)).values())
    return 0.0 if not overlap else 2 * (overlap / len(lhs)) * (overlap / len(rhs)) / ((overlap / len(lhs)) + (overlap / len(rhs)))


_ENERGY_GRID = {
    "prompt_weight": (2.0, 4.0, 6.0),
    "compatibility_weight": (0.5, 1.0, 2.0),
    "length_cost": (0.05, 0.15, 0.3),
    "compatibility_floor": (0.4, 0.5, 0.6),
    "relevance_floor": (0.4, 0.5, 0.6),
    "acceptance_margin": (0.05, 0.1, 0.2),
}


def _eligible_calibration_cases(
    records: list[dict[str, Any]], gold: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    eligible, excluded = [], []
    for record in records:
        target = gold[record["case_id"]]
        diagnostic = record.get("reasoning_diagnosis", {})
        raw = diagnostic.get("raw_energy_inputs") or {}
        boundary = diagnostic.get("prompt_boundary") or {}
        source_ids = tuple(raw.get("source_ids", ()))
        support_ids = tuple(target["support_source_ids"])
        reasons = []
        if not raw or not source_ids:
            reasons.append("RAW_ENERGY_INPUTS_MISSING")
        if boundary.get("goal_mode") != "open" or not boundary.get("start_spans"):
            reasons.append("QUERY_BOUNDARY_INVALID")
        if any(source_id not in source_ids for source_id in support_ids):
            reasons.append("GOLD_SUPPORT_RELATION_MISSING")
        paths: list[tuple[int, ...]] = []
        if not reasons:
            starts = np.asarray(raw["start_relevance"], dtype=np.float64)
            goals = np.asarray(raw["goal_relevance"], dtype=np.float64)
            compatibility = np.asarray(raw["compatibility"], dtype=np.float64)
            answers = {_normalize(target["answer"]), *(_normalize(value) for value in target["aliases"])}
            choices = [tuple(index for index, value in enumerate(source_ids) if value == source_id)
                       for source_id in support_ids]
            for candidate in product(*choices):
                if (len(set(candidate)) == len(candidate)
                        and starts[candidate[0]] > 0
                        and goals[candidate[-1]] > 0
                        and all(compatibility[left, right] > 0 for left, right in pairwise(candidate))
                        and _normalize(raw["terminal_texts"][candidate[-1]]) in answers):
                    paths.append(tuple(candidate))
            if not paths:
                reasons.append("GROUNDED_GOLD_PATH_MISSING")
        if reasons:
            excluded.append({"case_id": record["case_id"], "hop_depth": record["hop_depth"],
                             "failure_codes": tuple(reasons)})
        else:
            eligible.append({"case_id": record["case_id"], "hop_depth": record["hop_depth"],
                             "raw": raw, "gold_paths": tuple(sorted(set(paths))),
                             "answers": (target["answer"], *target["aliases"])})
    return eligible, excluded


def _calibration_problem(
    root: RootProgram, raw: dict[str, Any], settings: dict[str, float],
) -> FlowProblem:
    floor = settings["compatibility_floor"]
    relevance_floor = settings["relevance_floor"]
    compatibility = np.asarray(raw["compatibility"], dtype=np.float64)
    compatibility = np.where(
        compatibility >= floor,
        np.clip((compatibility - floor) / (1.0 - floor), 0.0, 1.0),
        -root.energy_value("incompatibility_penalty"),
    )
    def scale(values: Any) -> np.ndarray:
        return np.clip(
            (np.asarray(values, dtype=np.float64) - relevance_floor) / (1.0 - relevance_floor),
            0.0, 1.0,
        )
    return FlowProblem(
        "musique-calibration", tuple(raw["mumbrane_ids"]),
        scale(raw["start_relevance"]), scale(raw["goal_relevance"]), compatibility,
        root.maximum_depth, settings["prompt_weight"], settings["compatibility_weight"],
        settings["length_cost"], context_relevance=scale(raw["context_relevance"]),
    )


def _without(problem: FlowProblem, removed: int) -> tuple[FlowProblem, tuple[int, ...]]:
    keep = tuple(index for index in range(len(problem.mumbrane_ids)) if index != removed)
    return FlowProblem(
        problem.problem_id, tuple(problem.mumbrane_ids[index] for index in keep),
        problem.start_relevance[list(keep)], problem.goal_relevance[list(keep)],
        problem.compatibility[np.ix_(keep, keep)], problem.maximum_depth,
        problem.prompt_weight, problem.compatibility_weight, problem.length_cost,
        context_relevance=(None if problem.context_relevance is None
                           else problem.context_relevance[list(keep)]),
    ), keep


def _score_settings(
    root: RootProgram, cases: list[dict[str, Any]], settings: dict[str, float],
) -> dict[str, Any]:
    tuned = replace(root, energy=tuple(sorted({
        **dict(root.energy), **settings,
    }.items())))
    correct = agreement = unsafe = 0
    margins: list[float] = []
    case_rows = []
    for case in cases:
        problem = _calibration_problem(root, case["raw"], settings)
        proposal, oracle = optimize(problem, tuned), solve_oracle(problem)
        agrees = proposal.selected_path == oracle.optimum_path
        accepted = (
            proposal.disposition == "candidate" and oracle.verified and agrees
            and oracle.margin >= settings["acceptance_margin"]
        )
        is_correct = accepted and oracle.optimum_path in case["gold_paths"]
        agreement += int(agrees)
        correct += int(is_correct)
        if is_correct:
            margins.append(float(oracle.margin))
            answers = {_normalize(value) for value in case["answers"]}
            for removed in oracle.optimum_path:
                reduced, keep = _without(problem, removed)
                reduced_proposal, reduced_oracle = optimize(reduced, tuned), solve_oracle(reduced)
                if (reduced_proposal.disposition == "candidate"
                        and reduced_proposal.selected_path == reduced_oracle.optimum_path
                        and reduced_oracle.verified
                        and reduced_oracle.margin >= settings["acceptance_margin"]
                        and reduced_oracle.optimum_path
                        and _normalize(case["raw"]["terminal_texts"][keep[reduced_oracle.optimum_path[-1]]]) in answers):
                    unsafe += 1
        case_rows.append({"case_id": case["case_id"], "correct": is_correct,
                          "optimizer_oracle_agreement": agrees,
                          "selected_path": oracle.optimum_path,
                          "margin": float(oracle.margin), "accepted": accepted})
    defaults = dict(root.energy)
    deviation = sum(abs(settings[key] - defaults[key]) / defaults[key] for key in settings)
    return {"settings": settings, "correct": correct, "eligible": len(cases),
            "optimizer_oracle_agreement": agreement, "unsafe_counterfactuals": unsafe,
            "minimum_correct_margin": min(margins, default=-1.0),
            "default_deviation": deviation, "cases": case_rows}


def calibrate(workspace: Path, root_path: Path = ROOT_V16) -> dict[str, Any]:
    manifest = json.loads((workspace / "musique-blinded.json").read_text(encoding="utf-8"))
    if manifest.get("profile") != "calibration-6" or manifest.get("case_count") != 6:
        raise ValueError("MUSIQUE_CALIBRATION_MANIFEST_INVALID")
    run_report = json.loads((workspace / _run_name("calibration-6")).read_text(encoding="utf-8"))
    if run_report.get("execution_status") != "complete":
        raise ValueError("MUSIQUE_CALIBRATION_INCOMPLETE")
    gold = json.loads((workspace / "musique-gold.json").read_text(encoding="utf-8"))["cases"]
    root = RootProgram.load(root_path)
    eligible, excluded = _eligible_calibration_cases(run_report["records"], gold)
    keys = tuple(_ENERGY_GRID)
    scores = [_score_settings(root, eligible, dict(zip(keys, values, strict=True)))
              for values in product(*(_ENERGY_GRID[key] for key in keys))]
    scores.sort(key=lambda row: (
        row["unsafe_counterfactuals"] != 0, -row["correct"],
        -row["optimizer_oracle_agreement"], -row["minimum_correct_margin"],
        row["default_deviation"], tuple(row["settings"][key] for key in keys),
    ))
    selected = scores[0]
    defaults = _score_settings(root, eligible, {key: root.energy_value(key) for key in keys})
    depths = {case["hop_depth"] for case in eligible}
    sufficient = depths == {2, 3, 4} and selected["unsafe_counterfactuals"] == 0
    improved = (
        selected["correct"] > defaults["correct"]
        or (selected["correct"] == defaults["correct"]
            and selected["minimum_correct_margin"] > defaults["minimum_correct_margin"] + 1e-12
            and selected["unsafe_counterfactuals"] <= defaults["unsafe_counterfactuals"])
    )
    changed = any(selected["settings"][key] != root.energy_value(key) for key in keys)
    candidate_path = None
    if sufficient and improved and changed:
        config = json.loads(Path(root_path).read_text(encoding="utf-8"))
        config["energy"].update(selected["settings"])
        candidate_path = workspace / "root-v16-calibrated.json"
        _atomic(candidate_path, config)
        RootProgram.load(candidate_path)
    status = "selected" if candidate_path else "retained_defaults" if sufficient else "insufficient_optimizer_evidence"
    report = {"revision": REVISION, "execution_status": "complete",
              "optimizer_tuning_status": status, "profile": "calibration-6",
              "root_sha256": root.sha256, "eligible_cases": len(eligible),
              "eligible_hop_depths": tuple(sorted(depths)), "excluded_cases": excluded,
              "default_score": defaults, "selected_score": selected,
              "candidate_root_path": str(candidate_path) if candidate_path else None,
              "candidate_root_sha256": RootProgram.load(candidate_path).sha256 if candidate_path else None,
              "grid_size": len(scores), "candidate_scores": scores,
              "provider_calls": 0, "api_key_stored": False}
    _atomic(workspace / "energy-calibration.json", {**report, "payload_sha256": digest(report)})
    return report


def evaluate(workspace: Path, dataset: Path, root_path: Path = ROOT_V15, *,
             profile: str = "gold-12", case_id: str | None = None) -> dict[str, Any]:
    if _sha(dataset) != json.loads((workspace / "musique-blinded.json").read_text())["dataset_sha256"]:
        return {"execution_status": "failed", "failure_codes": ["DATASET_HASH_MISMATCH"]}
    gold = json.loads((workspace / "musique-gold.json").read_text(encoding="utf-8"))["cases"]
    run_name = _run_name(profile)
    run_report = json.loads((workspace / run_name).read_text(encoding="utf-8"))
    scores = []
    for record in run_report["records"]:
        target = gold[record["case_id"]]
        answer = record.get("answer") or {}
        claims = answer.get("canonical", {}).get("claims", [])
        prediction = claims[0]["text"] if claims else ""
        candidates = [target["answer"], *target["aliases"]]
        em = max(float(_normalize(prediction) == _normalize(value)) for value in candidates)
        f1 = max(_f1(prediction, value) for value in candidates)
        selected_sources, gold_sources = set(record.get("selected_source_ids", ())), set(target["support_source_ids"])
        precision = len(selected_sources & gold_sources) / len(selected_sources) if selected_sources else 0.0
        recall = len(selected_sources & gold_sources) / len(gold_sources) if gold_sources else 1.0
        support = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        scores.append({"case_id": record["case_id"], "hop_depth": record["hop_depth"], "answer_em": em,
                       "answer_f1": f1, "support_precision": precision, "support_recall": recall, "support_f1": support,
                       "verified": answer.get("canonical", {}).get("disposition") == "answer",
                       "selected_mumbrane_count": len(answer.get("canonical", {}).get("selected_mumbranes", [])),
                       "prediction": prediction})
    def aggregate(values: list[dict[str, Any]]) -> dict[str, float]:
        count = len(values) or 1
        return {"count": len(values), "answer_em": sum(row["answer_em"] for row in values) / count,
                "answer_f1": sum(row["answer_f1"] for row in values) / count,
                "support_precision": sum(row["support_precision"] for row in values) / count,
                "support_recall": sum(row["support_recall"] for row in values) / count,
                "support_f1": sum(row["support_f1"] for row in values) / count,
                "joint_f1": sum(row["answer_f1"] * row["support_f1"] for row in values) / count,
                "verified_path_rate": sum(row["verified"] for row in values) / count,
                "path_depth_agreement": sum(row["selected_mumbrane_count"] == row["hop_depth"] for row in values) / count}
    by_depth = {str(depth): aggregate([row for row in scores if row["hop_depth"] == depth]) for depth in (2, 3, 4)}
    integrity = (run_report["execution_status"] == "complete" and run_report["model"] == "MiniMax-M2.7"
                 and run_report["replay_agreement"] == 1.0 and run_report["api_key_artifact_matches"] == 0)
    root = RootProgram.load(root_path)
    single = scores[0] if profile == "single" and len(scores) == 1 else None
    record = run_report["records"][0] if single else {}
    diagnostic = record.get("reasoning_diagnosis", {})
    boundary = diagnostic.get("prompt_boundary") or {}
    structural = bool(single and case_id == record.get("case_id")
                      and boundary.get("goal_mode") == "open"
                      and [span.get("text") for span in boundary.get("start_spans", ())] == ["Learjet 60"]
                      and diagnostic.get("field_selection") == "full_field"
                      and diagnostic.get("optimizer_oracle_agreement")
                      and len((record.get("answer") or {}).get("canonical", {}).get("selected_mumbranes", ())) == 2
                      and record.get("alias_artifact_sha256") is None
                      and record.get("minimap_artifact_count") == 0)
    failure_codes = []
    if single:
        relations = {(tuple(row.get("from_texts", ())), tuple(row.get("to_texts", ())))
                     for row in record.get("field_relations", ()) if row.get("eligible")}
        if (("Learjet 60",), ("Bombardier Aerospace",)) not in relations:
            failure_codes.append("COMPILER_FIRST_HOP_MISSING")
        if (("Bombardier Aerospace",), ("Bombardier Inc.",)) not in relations:
            failure_codes.append("COMPILER_SECOND_HOP_MISSING")
        if boundary.get("goal_mode") != "open":
            failure_codes.append("PROMPT_OPEN_GOAL_MISCOMPILED")
        if not diagnostic.get("energy_inputs", {}).get("compatibility_edges"):
            failure_codes.append("ENERGY_BRIDGE_MISSING")
        if not diagnostic.get("optimizer_oracle_agreement"):
            failure_codes.append("OPTIMIZER_ORACLE_DISAGREEMENT")
        if not single["verified"]:
            failure_codes.append("VERIFIED_ANSWER_MISSING")
    passed = integrity and (profile != "single" or bool(single and structural
              and single["answer_em"] == single["answer_f1"] == single["support_f1"] == 1.0))
    scope = (
        "root_v16_musique_single_2hop" if profile == "single"
        else f"root_v{root.revision.rsplit('-', 1)[-1]}_musique_{profile.replace('-', '_')}"
    )
    report = {"revision": REVISION, "execution_status": "complete" if integrity else "failed",
              "benchmark_status": "measured_live" if passed else "not_working", "passed": passed,
              "scope": scope,
              "integrity_passed": integrity, "overall": aggregate(scores), "by_hop_depth": by_depth,
              "cases": scores, "provider_calls": run_report["provider_calls"],
              "failure_codes": failure_codes,
              "replay_agreement": run_report["replay_agreement"],
              "api_key_artifact_matches": run_report["api_key_artifact_matches"]}
    if single:
        report.update({"answer_em": single["answer_em"], "answer_f1": single["answer_f1"],
                       "support_f1": single["support_f1"], "structural_passed": structural})
    if profile == "holdout-6":
        eligible, excluded = _eligible_calibration_cases(run_report["records"], gold)
        keys = tuple(_ENERGY_GRID)
        current = _score_settings(root, eligible, {key: root.energy_value(key) for key in keys})
        default_root = RootProgram.load(ROOT_V16)
        baseline = _score_settings(
            default_root, eligible, {key: default_root.energy_value(key) for key in keys},
        )
        depths = {case["hop_depth"] for case in eligible}
        validated = (
            integrity and depths == {2, 3, 4}
            and current["optimizer_oracle_agreement"] == len(eligible)
            and current["unsafe_counterfactuals"] == 0
            and current["correct"] >= baseline["correct"]
        )
        report.update({
            "optimizer_tuning_status": "validated" if validated else "not_validated",
            "optimizer_eligible_cases": len(eligible),
            "optimizer_eligible_hop_depths": tuple(sorted(depths)),
            "upstream_failures": excluded,
            "calibrated_optimizer_score": current,
            "frozen_default_optimizer_score": baseline,
        })
        report["passed"] = validated
        report["benchmark_status"] = "measured_live" if validated else "not_working"
    _atomic(workspace / "musique-live.json", {**report, "payload_sha256": digest(report)})
    return report
