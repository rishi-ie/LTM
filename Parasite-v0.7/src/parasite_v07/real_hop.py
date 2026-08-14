"""Real-data multi-hop characterization for the Parasite v0.7 field."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
from typing import Any

from ltm.compiler.contracts import digest, plain

from .qualification import CHECKPOINT, ENCODER, PRIMARY, REPO, ROOT, _offline_transport
from .runtime import ParasiteRuntime

SCHEMA = "parasite-v07-real-hop/1"
RUNNER = "parasite-v07-rh1/1"
ALLOWED_OPERATORS = frozenset(("equals", "implies", "opposes", "prefers", "refers_to", "requires", "supports"))
DEPTHS = tuple(range(1, 9))


def _atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(plain(value), ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


def _sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _validate_case(case: dict[str, Any]) -> None:
    if case.get("schema") != SCHEMA or set(case) != {"schema", "public", "gold"}:
        raise ValueError("RH1_CASE_SCHEMA_INVALID")
    public, gold = case["public"], case["gold"]
    required_public = {"case_id", "question", "documents", "provenance"}
    required_gold = {"answer_aliases", "required_source_ids", "anchor_source_ids", "answer_source_id", "edges", "hop_depth"}
    if not isinstance(public, dict) or not isinstance(gold, dict) or required_public != set(public) or required_gold != set(gold):
        raise ValueError("RH1_CASE_CONTRACT_INCOMPLETE")
    provenance = public["provenance"]
    if not isinstance(provenance, dict) or provenance.get("origin") not in {"naturally_occurring", "human_authored_question"}:
        raise ValueError("RH1_SYNTHETIC_PROVENANCE_REJECTED")
    documents = public["documents"]
    if not isinstance(documents, list) or not documents:
        raise ValueError("RH1_DOCUMENTS_INVALID")
    ids = set()
    for document in documents:
        if not isinstance(document, dict) or set(document) != {"source_id", "text", "source_url", "license"}:
            raise ValueError("RH1_DOCUMENT_CONTRACT_INVALID")
        if not isinstance(document["source_id"], str) or not document["source_id"] or document["source_id"] in ids:
            raise ValueError("RH1_DOCUMENT_ID_INVALID")
        if not isinstance(document["text"], str) or not document["text"].strip():
            raise ValueError("RH1_DOCUMENT_TEXT_INVALID")
        ids.add(document["source_id"])
    if (not isinstance(gold["hop_depth"], int) or gold["hop_depth"] not in DEPTHS or
            not set(gold["required_source_ids"]) <= ids or
            not set(gold["anchor_source_ids"]) <= ids or gold["answer_source_id"] not in ids):
        raise ValueError("RH1_GOLD_SOURCE_INVALID")
    if not isinstance(gold["answer_aliases"], list) or not gold["answer_aliases"]:
        raise ValueError("RH1_GOLD_ANSWER_INVALID")
    edge_ids = set()
    for edge in gold["edges"]:
        if not isinstance(edge, dict) or set(edge) != {"edge_id", "source_id", "target_id", "operator"}:
            raise ValueError("RH1_EDGE_CONTRACT_INVALID")
        if (edge["edge_id"] in edge_ids or edge["source_id"] not in ids or edge["target_id"] not in ids or
                edge["operator"] not in ALLOWED_OPERATORS):
            raise ValueError("RH1_EDGE_INVALID")
        edge_ids.add(edge["edge_id"])


def _cases(workspace: Path) -> list[dict[str, Any]]:
    path = workspace / "cases.jsonl"
    if not path.exists():
        raise RuntimeError("RH1_IMPORT_REQUIRED")
    rows = _load_jsonl(path)
    for row in rows:
        _validate_case(row)
    return rows


def import_corpus(workspace: Path, path: Path) -> dict[str, Any]:
    rows = _load_jsonl(path)
    for row in rows:
        _validate_case(row)
    destination = workspace / "cases.jsonl"
    workspace.mkdir(parents=True, exist_ok=True)
    if destination.exists() and _sha(destination) != _sha(path):
        raise ValueError("RH1_CORPUS_ALREADY_IMPORTED")
    if not destination.exists():
        destination.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    result = {"schema": RUNNER, "cases": len(rows), "sha256": _sha(destination),
              "depths": {str(depth): sum(row["gold"]["hop_depth"] == depth for row in rows) for depth in DEPTHS}}
    _atomic(workspace / "import.json", result)
    return result


def corpus_audit(workspace: Path) -> dict[str, Any]:
    rows = _cases(workspace)
    result = {"schema": RUNNER, "cases": len(rows),
              "natural_cases": sum(row["public"]["provenance"]["origin"] == "naturally_occurring" for row in rows),
              "human_question_cases": sum(row["public"]["provenance"]["origin"] == "human_authored_question" for row in rows),
              "depths": {str(depth): sum(row["gold"]["hop_depth"] == depth for row in rows) for depth in DEPTHS},
              "synthetic_cases": 0}
    _atomic(workspace / "corpus-audit.json", result)
    return result


def prepare(workspace: Path, *, development: bool = False) -> dict[str, Any]:
    rows = _cases(workspace)
    counts = {depth: sum(row["gold"]["hop_depth"] == depth for row in rows) for depth in DEPTHS}
    missing = [depth for depth, count in counts.items() if count < 50]
    if missing and not development:
        raise ValueError(f"RH1_INSUFFICIENT_REAL_CASES:{','.join(map(str, missing))}")
    corpus = workspace / "cases.jsonl"
    result = {
        "schema": RUNNER, "classification": "DEVELOPMENT_ONLY", "corpus_sha256": _sha(corpus),
        "case_count": len(rows), "depth_counts": counts, "development": development,
        "inputs": {"root": _sha(ROOT), "primary": _sha(PRIMARY), "encoder": _sha(ENCODER / "config.json"),
                   "checkpoint": _sha(CHECKPOINT / "manifest.json")},
        "machine": {"python": platform.python_version(), "platform": platform.platform()},
    }
    _atomic(workspace / "frozen-manifest.json", result)
    return result


def _runtime(path: Path, root: dict[str, Any] | Path = ROOT) -> ParasiteRuntime:
    instance = ParasiteRuntime(path, encoder_model=ENCODER, checkpoint=CHECKPOINT,
                               m3_enrichment="disabled", response_transport=_offline_transport)
    if instance.store.data["root"] is None:
        instance.init(root, PRIMARY)
    return instance


def _packet_sources(response: dict[str, Any]) -> set[str]:
    allowed = set(response.get("authorized_evidence", ()))
    return {row["source_id"] for row in response["evidence_packet"]["evidence"] if row["evidence_id"] in allowed}


def _traverse(anchors: set[str], edges: list[dict[str, Any]], *, maximum_hops: int) -> dict[str, Any]:
    reached, frontier, predecessors = set(anchors), set(anchors), {}
    for depth in range(1, maximum_hops + 1):
        next_frontier = set()
        for edge in sorted(edges, key=lambda item: item["edge_id"]):
            if edge["source_id"] in frontier and edge["target_id"] not in reached:
                reached.add(edge["target_id"])
                next_frontier.add(edge["target_id"])
                predecessors[edge["target_id"]] = {"edge_id": edge["edge_id"], "source_id": edge["source_id"],
                                                     "operator": edge["operator"], "depth": depth}
        if not next_frontier:
            break
        frontier = next_frontier
    return {"reached_source_ids": sorted(reached), "predecessors": predecessors,
            "fingerprint": digest((sorted(anchors), edges, maximum_hops, predecessors))}


def _run_case(case: dict[str, Any], workspace: Path, root: dict[str, Any] | Path) -> dict[str, Any]:
    public, gold = case["public"], case["gold"]
    instance = _runtime(workspace / public["case_id"], root)
    session = f"rh1:{public['case_id']}"
    for document in public["documents"]:
        instance.ingest(text=document["text"], source_id=document["source_id"], tier="secondary", session_id=session)
    response = instance.turn(text=public["question"], session_id=session, turn_id=f"question:{public['case_id']}")
    selected = _packet_sources(response)
    required = set(gold["required_source_ids"])
    result = {
        "case_id": public["case_id"], "hop_depth": gold["hop_depth"], "selected_source_ids": sorted(selected),
        "required_source_ids": sorted(required), "path_retrieved": required <= selected,
        "field_fingerprint": response["working_field"]["fingerprint"],
        "equilibrium_sha256": response["optimization"]["equilibrium_sha256"],
        "packet_fingerprint": response["evidence_packet"]["fingerprint"],
        "state_sha256": _sha(instance.workspace / "state-v03.json"),
    }
    return result


def baseline(workspace: Path) -> dict[str, Any]:
    _manifest(workspace)
    records = [_run_case(case, workspace / "baseline", ROOT) for case in _cases(workspace)]
    result = {"schema": RUNNER, "lane": "end_to_end", "records": records, "metrics": _metrics(records)}
    _atomic(workspace / "baseline-results.json", result)
    return result


def oracle_topology(workspace: Path) -> dict[str, Any]:
    _manifest(workspace)
    records = []
    for case in _cases(workspace):
        gold = case["gold"]
        path = _traverse(set(gold["anchor_source_ids"]), gold["edges"], maximum_hops=gold["hop_depth"])
        records.append({"case_id": case["public"]["case_id"], "hop_depth": gold["hop_depth"],
                        "answer_source_id": gold["answer_source_id"], "path": path,
                        "path_reached": gold["answer_source_id"] in path["reached_source_ids"]})
    result = {"schema": RUNNER, "lane": "oracle_topology", "records": records,
              "metrics": _metrics(records, key="path_reached")}
    _atomic(workspace / "oracle-topology-results.json", result)
    return result


def upgrade(workspace: Path) -> dict[str, Any]:
    """Characterize the real runtime at each Root-authorized traversal limit."""
    _manifest(workspace)
    root = json.loads(ROOT.read_text(encoding="utf-8"))
    results = {}
    for limit in (1, 2, 3, 4, 6, 8):
        configured = json.loads(json.dumps(root))
        configured["activation"]["maximum_relation_hops"] = limit
        records = [_run_case(case, workspace / "upgrade" / str(limit), configured) for case in _cases(workspace)]
        results[str(limit)] = {"records": records, "metrics": _metrics(records)}
    result = {"schema": RUNNER, "lane": "iterative_relation_traversal", "limits": results}
    _atomic(workspace / "upgrade-results.json", result)
    return result


def controls(workspace: Path) -> dict[str, Any]:
    _manifest(workspace)
    records = []
    for case in _cases(workspace):
        gold = case["gold"]
        for edge in gold["edges"]:
            reduced = [item for item in gold["edges"] if item["edge_id"] != edge["edge_id"]]
            path = _traverse(set(gold["anchor_source_ids"]), reduced, maximum_hops=gold["hop_depth"])
            records.append({"case_id": case["public"]["case_id"], "removed_edge": edge["edge_id"],
                            "answer_blocked": gold["answer_source_id"] not in path["reached_source_ids"]})
    result = {"schema": RUNNER, "bridge_removal": records,
              "bridge_block_rate": sum(row["answer_blocked"] for row in records) / max(1, len(records))}
    _atomic(workspace / "controls-results.json", result)
    return result


def replay(workspace: Path) -> dict[str, Any]:
    _manifest(workspace)
    source = json.loads((workspace / "baseline-results.json").read_text(encoding="utf-8"))["records"]
    repeated = [_run_case(case, workspace / "replay", ROOT) for case in _cases(workspace)]
    checks = [left["packet_fingerprint"] == right["packet_fingerprint"] and
              left["equilibrium_sha256"] == right["equilibrium_sha256"]
              for left, right in zip(source, repeated)]
    result = {"schema": RUNNER, "network_calls": 0, "replay_agreement": sum(checks) / max(1, len(checks)),
              "cases": len(checks)}
    _atomic(workspace / "replay-results.json", result)
    return result


def _metrics(records: list[dict[str, Any]], key: str = "path_retrieved") -> dict[str, Any]:
    output = {"cases": len(records)}
    for depth in DEPTHS:
        rows = [row for row in records if row["hop_depth"] == depth]
        output[str(depth)] = {"cases": len(rows), "success": sum(row.get(key, False) for row in rows) / max(1, len(rows)),
                              "status": "MEASURED" if len(rows) >= 50 else "INSUFFICIENT_REAL_CASES"}
    return output


def _manifest(workspace: Path) -> dict[str, Any]:
    path = workspace / "frozen-manifest.json"
    if not path.exists():
        raise RuntimeError("RH1_PREPARE_REQUIRED")
    return json.loads(path.read_text(encoding="utf-8"))


def verify(workspace: Path) -> dict[str, Any]:
    manifest = _manifest(workspace)
    baseline_result = json.loads((workspace / "baseline-results.json").read_text(encoding="utf-8"))
    oracle_result = json.loads((workspace / "oracle-topology-results.json").read_text(encoding="utf-8"))
    replay_result = json.loads((workspace / "replay-results.json").read_text(encoding="utf-8"))

    def limit(metrics: dict[str, Any]) -> int:
        value = 0
        for depth in DEPTHS:
            row = metrics[str(depth)]
            if row["status"] != "MEASURED" or row["success"] < .95:
                break
            value = depth
        return value

    result = {"schema": RUNNER, "classification": "DEVELOPMENT_ONLY", "corpus_sha256": manifest["corpus_sha256"],
              "V07_END_TO_END_H95": limit(baseline_result["metrics"]),
              "V07_ORACLE_TOPOLOGY_H95": limit(oracle_result["metrics"]),
              "replay_agreement": replay_result["replay_agreement"],
              "conclusion_status": "NOT_IMPLEMENTED_NO_GOLD_FREE_DERIVATION"}
    _atomic(workspace / "verification.json", result)
    return result


def report(workspace: Path) -> dict[str, Any]:
    value = json.loads((workspace / "verification.json").read_text(encoding="utf-8"))
    _atomic(workspace / "report.json", value)
    (workspace / "report.md").write_text(
        f"# Parasite v0.7-RH1\n\nEnd-to-end H95: `{value['V07_END_TO_END_H95']}`  \n"
        f"Oracle-topology H95: `{value['V07_ORACLE_TOPOLOGY_H95']}`  \n"
        f"Conclusion status: `{value['conclusion_status']}`\n", encoding="utf-8")
    return value


def run_all(workspace: Path) -> dict[str, Any]:
    prepare(workspace)
    corpus_audit(workspace)
    baseline(workspace)
    oracle_topology(workspace)
    upgrade(workspace)
    controls(workspace)
    replay(workspace)
    verify(workspace)
    return report(workspace)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parasite-v07-reasoning")
    parser.add_argument("--workspace", type=Path, default=REPO / "workspaces/parasite-v07-rh1/dev")
    commands = parser.add_subparsers(dest="command", required=True)
    imported = commands.add_parser("import")
    imported.add_argument("--file", type=Path, required=True)
    prepared = commands.add_parser("prepare")
    prepared.add_argument("--development", action="store_true")
    for name in ("corpus-audit", "baseline", "oracle-topology", "upgrade", "controls", "replay", "verify", "report", "run-all"):
        commands.add_parser(name)
    args = parser.parse_args(argv)
    if args.command == "import": value = import_corpus(args.workspace, args.file)
    elif args.command == "prepare": value = prepare(args.workspace, development=args.development)
    elif args.command == "corpus-audit": value = corpus_audit(args.workspace)
    elif args.command == "baseline": value = baseline(args.workspace)
    elif args.command == "oracle-topology": value = oracle_topology(args.workspace)
    elif args.command == "upgrade": value = upgrade(args.workspace)
    elif args.command == "controls": value = controls(args.workspace)
    elif args.command == "replay": value = replay(args.workspace)
    elif args.command == "verify": value = verify(args.workspace)
    elif args.command == "report": value = report(args.workspace)
    else: value = run_all(args.workspace)
    print(json.dumps(plain(value), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
