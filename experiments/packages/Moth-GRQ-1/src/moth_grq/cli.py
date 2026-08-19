"""Command line entry point."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiment import freeze, preflight, qualify
from .fixtures import write_public_panel
from .runtime import GRQRuntime


def _repository() -> Path:
    return Path(__file__).resolve().parents[5]


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="moth-grq")
    sub = result.add_subparsers(dest="command", required=True)
    data = sub.add_parser("write-preflight")
    data.add_argument("--output", required=True)
    pre = sub.add_parser("preflight")
    pre.add_argument("--base-moth", default="moth")
    pre.add_argument("--model", required=True)
    pre.add_argument("--fixtures", required=True)
    pre.add_argument("--artifact-dir", required=True)
    frz = sub.add_parser("freeze")
    frz.add_argument("--model", required=True)
    frz.add_argument("--preflight-dir", required=True)
    frz.add_argument("--artifact-dir", required=True)
    blind = sub.add_parser("qualify")
    blind.add_argument("--model", required=True)
    blind.add_argument("--sealed-dir", required=True)
    blind.add_argument("--panel", required=True)
    blind.add_argument("--artifact-dir", required=True)
    replay = sub.add_parser("replay")
    replay.add_argument("--workspace", required=True)
    replay.add_argument("--result", required=True)
    replay.add_argument("--offline", action="store_true", required=True)
    chat = sub.add_parser("chat")
    chat.add_argument("--workspace", required=True)
    chat.add_argument("--model", required=True)
    return result


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    repo = _repository()
    if args.command == "write-preflight":
        write_public_panel(args.output)
        return 0
    if args.command == "preflight":
        report = preflight(repo, args.model, args.fixtures, args.artifact_dir)
    elif args.command == "freeze":
        report = freeze(repo, args.model, args.preflight_dir, args.artifact_dir)
    elif args.command == "qualify":
        report = qualify(repo, args.model, args.sealed_dir, args.panel, args.artifact_dir)
    elif args.command == "replay":
        dimension = repo / "experiments/packages/Moth-GRQ-1/config/general-reasoning-v1.json"
        result = GRQRuntime(args.workspace, dimension).replay(args.result)
        print(json.dumps(__import__("moth.hashing", fromlist=["plain"]).plain(result), indent=2))
        return 0
    else:
        dimension = repo / "experiments/packages/Moth-GRQ-1/config/general-reasoning-v1.json"
        workspace = Path(args.workspace)
        runtime = (
            GRQRuntime.initialize(
                workspace,
                repo / "moth/config/moth-root-v1.json",
                args.model,
                repo / "runtime/config/root-v19.json",
                dimension,
            )
            if not workspace.exists()
            else GRQRuntime(workspace, dimension)
        )
        turn = 0
        while True:
            try:
                text = input("moth-grq> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if text in {"/exit", "/quit"}:
                return 0
            if not text:
                continue
            _turn_hash, result = runtime.chat_turn(
                case_id="manual",
                session_id="main",
                text=text,
                turn_index=turn,
            )
            turn += 1
            if result:
                print(result.response_text)
        return 0
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("passed", True) else 2
