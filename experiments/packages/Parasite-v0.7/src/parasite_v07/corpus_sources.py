"""Acquire review candidates without silently creating RH1 benchmark cases."""

from __future__ import annotations

import argparse
import json
import re
import urllib.request
from pathlib import Path
from typing import Any

from ltm.compiler.contracts import canonical

from .qualification import CHECKPOINT, ENCODER, PRIMARY, ROOT, _offline_transport
from .runtime import ParasiteRuntime

HOTPOT_DEV_DISTRACTOR = "https://curtis.ml.cmu.edu/datasets/hotpot/hotpot_dev_distractor_v1.json"
HOTPOT_ROWS_API = "https://datasets-server.huggingface.co/rows?dataset=hotpotqa%2Fhotpot_qa&config=distractor&split=validation&offset=0&length=100"
CANDIDATE_SCHEMA = "parasite-v07-rh1-candidate/1"
MUSIQUE_SCHEMA = "parasite-v07-musique-hop-limit/1"


def _hotpot_candidates(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    candidates = []
    for row in rows:
        if isinstance(row.get("supporting_facts"), dict):
            facts = row["supporting_facts"]
            supporting = [[title, sentence_id] for title, sentence_id in zip(facts.get("title", ()), facts.get("sent_id", ()))]
        else:
            supporting = row.get("supporting_facts", ())
        titles = {item[0] for item in supporting if isinstance(item, list) and len(item) == 2}
        if row.get("type") != "bridge" or len(titles) < 2 or not row.get("question") or not row.get("answer"):
            continue
        documents = []
        context = row.get("context", ())
        pairs = zip(context.get("title", ()), context.get("sentences", ())) if isinstance(context, dict) else context
        for title, sentences in pairs:
            if title in titles and isinstance(sentences, list):
                documents.append({"title": title, "text": " ".join(sentences)})
        if len(documents) < 2:
            continue
        candidates.append({
            "schema": CANDIDATE_SCHEMA, "dataset": "HotpotQA-dev-distractor-v1", "dataset_license": "CC-BY-SA-4.0",
            "headline_eligible": False, "review_status": "NEEDS_TWO_REVIEWERS",
            "reason": "Natural question candidate; shortest necessary path and shortcut resistance are unverified.",
            "source_id": row.get("_id", row.get("id")), "question": row["question"], "answer": row["answer"],
            "supporting_facts": supporting, "documents": documents,
        })
        if len(candidates) == limit:
            break
    return candidates


def fetch_hotpot(*, output: Path, limit: int, source_url: str = HOTPOT_DEV_DISTRACTOR) -> dict[str, Any]:
    if limit < 1:
        raise ValueError("RH1_CANDIDATE_LIMIT_INVALID")
    with urllib.request.urlopen(source_url, timeout=60) as response:
        rows = json.loads(response.read().decode("utf-8"))
    if not isinstance(rows, list):
        raise TypeError("RH1_HOTPOT_SOURCE_INVALID")
    candidates = _hotpot_candidates(rows, limit)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(canonical(row) for row in candidates) + "\n", encoding="utf-8")
    return {"schema": CANDIDATE_SCHEMA, "source_url": source_url, "downloaded_rows": len(rows),
            "review_candidates": len(candidates), "output": str(output), "headline_eligible": False}


def fetch_hotpot_api(*, output: Path, limit: int, source_url: str = HOTPOT_ROWS_API) -> dict[str, Any]:
    if not 1 <= limit <= 100:
        raise ValueError("RH1_API_CANDIDATE_LIMIT_INVALID")
    url = source_url.rsplit("length=", 1)[0] + f"length={limit}"
    with urllib.request.urlopen(url, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("rows"), list):
        raise TypeError("RH1_HOTPOT_API_SOURCE_INVALID")
    rows = [item["row"] for item in payload["rows"] if isinstance(item, dict) and isinstance(item.get("row"), dict)]
    candidates = _hotpot_candidates(rows, limit)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(canonical(row) for row in candidates) + "\n", encoding="utf-8")
    return {"schema": CANDIDATE_SCHEMA, "source_url": url, "downloaded_rows": len(rows),
            "review_candidates": len(candidates), "output": str(output), "headline_eligible": False}


def diagnostic_hotpot(*, input_path: Path, workspace: Path, limit: int | None = None) -> dict[str, Any]:
    """Compile authentic benchmark passages without treating them as RH1 proof cases."""
    candidates = [json.loads(line) for line in input_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if limit is not None:
        candidates = candidates[:limit]
    for candidate in candidates:
        if candidate.get("schema") != CANDIDATE_SCHEMA or candidate.get("headline_eligible") is not False:
            raise ValueError("RH1_CANDIDATE_CONTRACT_INVALID")
    result_path = workspace / "diagnostic-hotpot-results.json"
    existing = json.loads(result_path.read_text(encoding="utf-8")).get("records", []) if result_path.exists() else []
    completed = {row["source_id"] for row in existing}
    runtime = ParasiteRuntime(workspace / "runtime", encoder_model=ENCODER, checkpoint=CHECKPOINT,
                              m3_enrichment="disabled", response_transport=_offline_transport)
    if runtime.store.data["root"] is None:
        runtime.init(ROOT, PRIMARY)
    records = list(existing)
    for candidate in candidates:
        if candidate["source_id"] in completed:
            continue
        session = f"hotpot:{candidate['source_id']}"
        source_ids = []
        committed = 0
        for index, document in enumerate(candidate["documents"]):
            source_id = f"hotpot:{candidate['source_id']}:{index}"
            source_ids.append(source_id)
            receipt = runtime.ingest(text=document["text"], source_id=source_id, tier="secondary",
                                     session_id=session, address_text=document["title"])
            committed += int(bool(receipt.get("receipt")))
        response = runtime.turn(text=candidate["question"], session_id=session,
                                turn_id=f"hotpot-question:{candidate['source_id']}")
        authorized = set(response.get("authorized_evidence", ()))
        selected = {row["source_id"] for row in response["evidence_packet"]["evidence"]
                    if row["evidence_id"] in authorized}
        all_field = runtime._field_engine().build_all_field(session_id=session,
                                                            query_source_id=f"hotpot-question:{candidate['source_id']}")
        all_optimized = runtime._field_engine().optimize(all_field)
        all_selected = {row["source_id"] for row in all_optimized["packet"]["evidence"]}
        records.append({"source_id": candidate["source_id"], "documents": len(source_ids),
                        "documents_committed": committed, "support_source_ids": source_ids,
                        "selected_source_ids": sorted(selected), "all_support_selected": set(source_ids) <= selected,
                        "all_field_selected_source_ids": sorted(all_selected),
                        "all_field_support_selected": set(source_ids) <= all_selected,
                        "working_relation_count": len(all_field["relations"]),
                        "disposition": response["disposition"],
                        "packet_fingerprint": response["evidence_packet"]["fingerprint"],
                        "equilibrium_sha256": response["optimization"]["equilibrium_sha256"]})
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps({"schema": CANDIDATE_SCHEMA, "development_only": True,
                                           "records": records, "progress": [len(records), len(candidates)]}, indent=2, sort_keys=True), encoding="utf-8")
    result = {"schema": CANDIDATE_SCHEMA, "development_only": True, "records": records,
              "metrics": {"cases": len(records),
                          "document_commit_rate": sum(row["documents_committed"] == row["documents"] for row in records) / max(1, len(records)),
                          "support_selection_rate": sum(row["all_support_selected"] for row in records) / max(1, len(records)),
                          "all_field_support_selection_rate": sum(row["all_field_support_selected"] for row in records) / max(1, len(records))}}
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def diagnostic_hotpot_all_field(*, input_path: Path, workspace: Path, limit: int | None = None) -> dict[str, Any]:
    """Re-score an existing Hotpot diagnostic with retrieval inclusion removed.

    The prior diagnostic must have populated ``workspace/runtime``.  This
    deliberately avoids recompiling or mutating evidence: it exposes every
    session-visible Mumbrane to the unchanged G7 optimizer.
    """
    candidates = [json.loads(line) for line in input_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if limit is not None:
        candidates = candidates[:limit]
    result_path = workspace / "diagnostic-hotpot-g7-address-v1-results.json"
    existing = json.loads(result_path.read_text(encoding="utf-8")).get("records", []) if result_path.exists() else []
    completed = {row["source_id"] for row in existing}
    runtime = ParasiteRuntime(workspace / "runtime", encoder_model=ENCODER, checkpoint=CHECKPOINT,
                              m3_enrichment="disabled", response_transport=_offline_transport)
    if runtime.store.data["root"] is None:
        raise ValueError("RH1_DIAGNOSTIC_RUNTIME_MISSING")
    records = list(existing)
    for candidate in candidates:
        if candidate["source_id"] in completed:
            continue
        session = f"hotpot:{candidate['source_id']}"
        source_ids = [f"hotpot:{candidate['source_id']}:{index}" for index, _ in enumerate(candidate["documents"])]
        query_source_id = f"hotpot-question:{candidate['source_id']}"
        retrieved_field = runtime._field_engine().build_stored_source(
            session_id=session, query_source_id=query_source_id)
        retrieved_optimized = runtime._field_engine().optimize(retrieved_field)
        retrieved_selected = {row["source_id"] for row in retrieved_optimized["packet"]["evidence"]}
        field = runtime._field_engine().build_all_field(
            session_id=session, query_source_id=query_source_id)
        optimized = runtime._field_engine().optimize(field)
        selected = {row["source_id"] for row in optimized["packet"]["evidence"]}
        records.append({"source_id": candidate["source_id"], "support_source_ids": source_ids,
                        "retrieved_selected_source_ids": sorted(retrieved_selected),
                        "retrieved_support_selected": set(source_ids) <= retrieved_selected,
                        "selected_source_ids": sorted(selected),
                        "all_field_support_selected": set(source_ids) <= selected,
                        "field_fingerprint": field["fingerprint"],
                        "equilibrium_sha256": optimized["equilibrium_sha256"]})
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps({"schema": CANDIDATE_SCHEMA, "development_only": True,
                                           "records": records, "progress": [len(records), len(candidates)]},
                                          indent=2, sort_keys=True), encoding="utf-8")
    result = {"schema": CANDIDATE_SCHEMA, "development_only": True, "records": records,
              "metrics": {"cases": len(records),
                          "retrieved_g7_support_selection_rate":
                          sum(row["retrieved_support_selected"] for row in records) / max(1, len(records)),
                          "all_field_g7_support_selection_rate":
                          sum(row["all_field_support_selected"] for row in records) / max(1, len(records))}}
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def _musique_cases(input_path: Path, per_hop: int) -> list[dict[str, Any]]:
    if per_hop < 1:
        raise ValueError("MUSIQUE_PER_HOP_INVALID")
    selected: dict[int, list[dict[str, Any]]] = {2: [], 3: [], 4: []}
    for line in input_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        match = re.match(r"^([234])hop", str(row.get("id", "")))
        if match is None:
            continue
        hop = int(match.group(1))
        supporting = [item for item in row.get("paragraphs", ()) if item.get("is_supporting") is True]
        if hop in selected and len(supporting) == hop and len(selected[hop]) < per_hop:
            selected[hop].append(row)
        if all(len(rows) == per_hop for rows in selected.values()):
            break
    if any(len(rows) != per_hop for rows in selected.values()):
        raise ValueError("MUSIQUE_BALANCED_SAMPLE_UNAVAILABLE")
    return [row for hop in sorted(selected) for row in selected[hop]]


def diagnostic_musique(*, input_path: Path, workspace: Path, per_hop: int = 20,
                       root_path: Path = ROOT) -> dict[str, Any]:
    """Measure complete required-support activation on real 2/3/4-hop MuSiQue."""
    cases = _musique_cases(input_path, per_hop)
    result_path = workspace / "diagnostic-musique-hop-limit-results.json"
    existing = json.loads(result_path.read_text(encoding="utf-8")).get("records", []) if result_path.exists() else []
    completed = {row["case_id"] for row in existing}
    runtime = ParasiteRuntime(workspace / "runtime", encoder_model=ENCODER, checkpoint=CHECKPOINT,
                              m3_enrichment="disabled", response_transport=_offline_transport)
    if runtime.store.data["root"] is None:
        runtime.init(root_path, PRIMARY)
    records = list(existing)
    for case in cases:
        if case["id"] in completed:
            continue
        hop = int(re.match(r"^([234])hop", case["id"]).group(1))
        session = f"musique:{case['id']}"
        support_ids = []
        for paragraph in case["paragraphs"]:
            source_id = f"musique:{case['id']}:{paragraph['idx']}"
            runtime.ingest(text=paragraph["paragraph_text"], source_id=source_id, tier="secondary",
                           session_id=session, address_text=paragraph["title"])
            if paragraph["is_supporting"]:
                support_ids.append(source_id)
        query_source_id = f"musique-question:{case['id']}"
        response = runtime.turn(text=case["question"], session_id=session, turn_id=query_source_id)
        retrieved = {row["source_id"] for row in response["evidence_packet"]["evidence"]}
        retrieved_path = response["evidence_packet"].get("path_trace")
        engine = runtime._field_engine()
        all_field = engine.build_all_field(session_id=session, query_source_id=query_source_id)
        all_optimized = engine.optimize(all_field)
        all_selected = {row["source_id"] for row in all_optimized["packet"]["evidence"]}
        records.append({"case_id": case["id"], "hop": hop, "paragraphs": len(case["paragraphs"]),
                        "support_source_ids": support_ids,
                        "retrieved_selected_source_ids": sorted(retrieved),
                        "all_field_selected_source_ids": sorted(all_selected),
                        "retrieved_complete": set(support_ids) <= retrieved,
                        "all_field_complete": set(support_ids) <= all_selected,
                        "retrieved_support_recall": len(set(support_ids) & retrieved) / hop,
                        "all_field_support_recall": len(set(support_ids) & all_selected) / hop,
                        "retrieved_relations": len(response["working_field"]["relations"]),
                        "all_field_relations": len(all_field["relations"]),
                        "retrieved_path": retrieved_path,
                        "all_field_path": all_optimized.get("path_trace"),
                        "retrieved_distractor_sources": len(retrieved - set(support_ids) - {query_source_id}),
                        "all_field_distractor_sources": len(all_selected - set(support_ids) - {query_source_id})})
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps({"schema": MUSIQUE_SCHEMA, "development_only": True,
                                           "records": records, "progress": [len(records), len(cases)]},
                                          indent=2, sort_keys=True), encoding="utf-8")
    by_hop = {}
    for hop in (2, 3, 4):
        rows = [row for row in records if row["hop"] == hop]
        by_hop[str(hop)] = {
            "cases": len(rows),
            "retrieved_complete_rate": sum(row["retrieved_complete"] for row in rows) / len(rows),
            "all_field_complete_rate": sum(row["all_field_complete"] for row in rows) / len(rows),
            "retrieved_support_recall": sum(row["retrieved_support_recall"] for row in rows) / len(rows),
            "all_field_support_recall": sum(row["all_field_support_recall"] for row in rows) / len(rows),
            "retrieved_mean_distractor_sources": sum(row.get("retrieved_distractor_sources", 0) for row in rows) / len(rows),
            "all_field_mean_distractor_sources": sum(row.get("all_field_distractor_sources", 0) for row in rows) / len(rows),
        }
    result = {"schema": MUSIQUE_SCHEMA, "development_only": True, "records": records,
              "metrics_by_hop": by_hop}
    result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return {"schema": MUSIQUE_SCHEMA, "development_only": True,
            "metrics_by_hop": by_hop, "output": str(result_path)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parasite-v07-corpus")
    commands = parser.add_subparsers(dest="command", required=True)
    hotpot = commands.add_parser("fetch-hotpot")
    hotpot.add_argument("--output", type=Path, required=True)
    hotpot.add_argument("--limit", type=int, default=100)
    hotpot.add_argument("--source-url", default=HOTPOT_DEV_DISTRACTOR)
    api = commands.add_parser("fetch-hotpot-api")
    api.add_argument("--output", type=Path, required=True)
    api.add_argument("--limit", type=int, default=100)
    api.add_argument("--source-url", default=HOTPOT_ROWS_API)
    diagnostic = commands.add_parser("diagnostic-hotpot")
    diagnostic.add_argument("--input", type=Path, required=True)
    diagnostic.add_argument("--workspace", type=Path, required=True)
    diagnostic.add_argument("--limit", type=int)
    all_field = commands.add_parser("diagnostic-hotpot-all-field")
    all_field.add_argument("--input", type=Path, required=True)
    all_field.add_argument("--workspace", type=Path, required=True)
    all_field.add_argument("--limit", type=int)
    musique = commands.add_parser("diagnostic-musique")
    musique.add_argument("--input", type=Path, required=True)
    musique.add_argument("--workspace", type=Path, required=True)
    musique.add_argument("--per-hop", type=int, default=20)
    musique.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if args.command == "fetch-hotpot":
        value = fetch_hotpot(output=args.output, limit=args.limit, source_url=args.source_url)
    elif args.command == "fetch-hotpot-api":
        value = fetch_hotpot_api(output=args.output, limit=args.limit, source_url=args.source_url)
    elif args.command == "diagnostic-hotpot":
        value = diagnostic_hotpot(input_path=args.input, workspace=args.workspace, limit=args.limit)
    elif args.command == "diagnostic-hotpot-all-field":
        value = diagnostic_hotpot_all_field(input_path=args.input, workspace=args.workspace, limit=args.limit)
    else:
        value = diagnostic_musique(input_path=args.input, workspace=args.workspace, per_hop=args.per_hop,
                                   root_path=args.root)
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
