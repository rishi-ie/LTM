"""Explicit v0.1 compatibility and export boundary.

This module deliberately keeps the pre-0.2 API out of the default command
surface. It is not a migration shortcut: consumers must export and explicitly
import a portable artifact.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from parasite.contracts import IngestRequest, QueryRequest
from parasite.integrity import plain
from parasite.runtime import ParasiteRuntime


def _emit(value) -> None:
    print(json.dumps(plain(value), indent=2, sort_keys=True))


def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def export_v01(state: str, config: str, output: str) -> dict:
    """Create a read-only, JSON portable v0.1 export artifact."""
    with ParasiteRuntime.open(state, config) as runtime:
        catalog = {
            "active_generations": list(runtime.store.connection.execute("SELECT tenant_id, reality_id, generation_id FROM active_generations ORDER BY tenant_id, reality_id")),
            "commits": list(runtime.store.connection.execute("SELECT transaction_id, tenant_id, reality_id, generation_id, receipt_json FROM commits ORDER BY transaction_id")),
            "session_objects": list(runtime.store.connection.execute("SELECT tenant_id, session_id, reality_id, object_id, object_kind, payload_json, active, authority FROM session_objects ORDER BY tenant_id, session_id, object_id")),
        }
        artifact = {
            "migration_revision": "parasite-v01-export/1",
            "runtime_revision": runtime.config["runtime_revision"],
            "state_path": str(runtime.state_path),
            "catalog": plain(catalog),
        }
    artifact["export_hash"] = __import__("hashlib").sha256(json.dumps(artifact, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    return {"exported": True, "output": str(output), "export_hash": artifact["export_hash"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m parasite legacy")
    parser.add_argument("--state", required=True)
    parser.add_argument("--config", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    for command in ("ingest", "ask"):
        item = sub.add_parser(command); item.add_argument("--input", required=True)
    export = sub.add_parser("export-v01"); export.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    if args.command == "export-v01":
        _emit(export_v01(args.state, args.config, args.output)); return 0
    with ParasiteRuntime.open(args.state, args.config) as runtime:
        if args.command == "init": _emit({"initialized": True, "runtime_revision": runtime.config["runtime_revision"]})
        elif args.command == "ingest": _emit(runtime.ingest(IngestRequest(**_load(args.input))))
        elif args.command == "ask": _emit(runtime.ask(QueryRequest(**_load(args.input))))
    return 0
