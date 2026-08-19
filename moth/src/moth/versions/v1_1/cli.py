"""Terminal interface for the version-pinned Moth 1.1 runtime."""

from __future__ import annotations

import argparse
import dataclasses
import json
import shlex
import sys
from pathlib import Path

from moth.hashing import canonical_bytes

from ..registry import get_runtime_manifest, list_runtime_versions
from .qualification import run_panel
from .runtime import MothRuntimeV11


def _moth_root() -> Path:
    return Path(__file__).resolve().parents[4]


def _parser() -> argparse.ArgumentParser:
    root = _moth_root()
    parser = argparse.ArgumentParser(prog="moth-1.1")
    parser.add_argument(
        "--workspace", default=str(root.parent / "workspaces" / "moth-1.1-main")
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("version")
    runtimes = sub.add_parser("runtimes")
    runtimes.add_argument("action", choices=("list", "show"), default="list", nargs="?")
    runtimes.add_argument("runtime", nargs="?", default="1.1")
    init = sub.add_parser("init")
    init.add_argument("--root", default=str(root / "config" / "moth-root-v1.json"))
    init.add_argument("--model", required=True)
    init.add_argument(
        "--parasite-root", default=str(root.parent / "runtime" / "config" / "root-v19.json")
    )
    compile_command = sub.add_parser("compile")
    compile_command.add_argument("--source-id", required=True)
    inputs = compile_command.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--file")
    inputs.add_argument("--stdin", action="store_true")
    inputs.add_argument("--text")
    compile_command.add_argument(
        "--tier", choices=("primary", "weight", "secondary"), required=True
    )
    compile_command.add_argument("--scope", default="global")
    compile_command.add_argument("--independent-source-key")
    ask = sub.add_parser("ask")
    ask.add_argument("--session", default="main")
    ask.add_argument("--dimension", choices=("general-reasoning-v1", "software-review-v1"))
    ask.add_argument("--request-id", required=True)
    ask.add_argument("--text", required=True)
    ask.add_argument("--scope", default="global")
    ask.add_argument("--json", action="store_true")
    ask.add_argument("--state", action="store_true")
    ask.add_argument("--explain", action="store_true")
    ask.add_argument("--no-minimax", action="store_true")
    chat = sub.add_parser("chat")
    chat.add_argument("--session", default="main")
    chat.add_argument("--no-minimax", action="store_true")
    dimensions = sub.add_parser("dimensions")
    dimensions.add_argument("action", choices=("list", "show", "use"), default="list", nargs="?")
    dimensions.add_argument("dimension", nargs="?")
    dimensions.add_argument("--session", default="main")
    field = sub.add_parser("field")
    field.add_argument("--session", default="main")
    field.add_argument("--scope", default="global")
    for command in ("state", "trace", "evidence", "replay"):
        item = sub.add_parser(command)
        item.add_argument("--result", required=True)
    sub.add_parser("verify")
    importer = sub.add_parser("import-sources")
    importer.add_argument("--from-workspace", required=True)
    session = sub.add_parser("session")
    session.add_argument("action", choices=("forget",))
    session.add_argument("--session", required=True)
    session.add_argument("--turn", required=True)
    qualify = sub.add_parser("qualify")
    qualify.add_argument("--panel", required=True)
    return parser


def _initialize(args) -> MothRuntimeV11:
    root = _moth_root()
    dimensions = sorted((root / "config" / "dimensions").glob("*.json"))
    return MothRuntimeV11.initialize(
        args.workspace,
        args.root,
        args.model,
        args.parasite_root,
        dimensions,
    )


def _chat(runtime: MothRuntimeV11, session: str, no_minimax: bool) -> int:
    print(f"runtime: {runtime.runtime_id}")
    print(f"workspace: {runtime.workspace}")
    print(f"session: {session}")
    print(f"dimension: {runtime.active_dimension(session)}")
    last = None
    while True:
        try:
            text = input("moth-1.1> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not text:
            continue
        if text.startswith("/"):
            parts = shlex.split(text)
            try:
                if parts[0] == "/exit":
                    return 0
                if parts[0] == "/help":
                    print("/dimension use ID /state /why /evidence /turns /forget HASH /verify /exit")
                elif parts[:2] == ["/dimension", "use"] and len(parts) == 3:
                    print(runtime.use_dimension(session, parts[2]))
                elif parts[0] == "/state":
                    print(
                        json.dumps(dataclasses.asdict(last.result), default=str, indent=2)
                        if last
                        else "No result yet."
                    )
                elif parts[0] == "/why":
                    print("\n".join(last.result.lineage) if last else "No result yet.")
                elif parts[0] == "/evidence":
                    print(last.result.evidence_ids if last else "No result yet.")
                elif parts[0] == "/turns":
                    overlay = runtime.store.overlay(session)
                    print(overlay["active_turns"] if overlay else [])
                elif parts[0] == "/forget" and len(parts) == 2:
                    print(runtime.store.forget_turn(session, parts[1]))
                elif parts[0] == "/verify":
                    print(runtime.verify())
                else:
                    print("Unsupported command. Use /help.")
            except Exception as exc:  # noqa: BLE001 - terminal boundary stays alive
                print(f"error: {exc}")
            continue
        try:
            turn, answer = runtime.chat_turn(
                session, text, use_minimax=not no_minimax
            )
            if turn and answer is None:
                print(f"Compiled live evidence: {turn}")
            if answer:
                last = answer
                print(answer.response_text)
                print(f"result: {answer.result_sha256}")
        except Exception as exc:  # noqa: BLE001 - terminal boundary stays alive
            print(f"error: {exc}")


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "version":
            print(json.dumps(get_runtime_manifest("1.1"), indent=2))
            return 0
        if args.command == "runtimes":
            if args.action == "list":
                print("\n".join(list_runtime_versions()))
            else:
                print(json.dumps(get_runtime_manifest(args.runtime), indent=2))
            return 0
        if args.command == "init":
            _initialize(args)
            print(f"Initialized Moth 1.1 workspace: {Path(args.workspace).resolve()}")
            return 0
        runtime = MothRuntimeV11(args.workspace)
        if args.command is None:
            return _chat(runtime, "main", False)
        if args.command == "compile":
            text = (
                Path(args.file).read_text("utf-8")
                if args.file
                else sys.stdin.read() if args.stdin else args.text
            )
            artifact, generation = runtime.compile(
                source_id=args.source_id,
                text=text,
                tier=args.tier,
                scope_id=args.scope,
                independent_source_key=args.independent_source_key,
            )
            print(json.dumps({"artifact": artifact, "generation": generation}, indent=2))
        elif args.command == "ask":
            answer = runtime.ask(
                session_id=args.session,
                request_id=args.request_id,
                question=args.text,
                scope_id=args.scope,
                dimension_id=args.dimension,
                use_minimax=not args.no_minimax,
            )
            if args.json:
                print(canonical_bytes(answer.result).decode())
            else:
                print(answer.response_text)
                if args.state:
                    print(json.dumps(runtime.result_payload(answer.result_sha256), indent=2))
                if args.explain:
                    print("\n".join(getattr(answer.result, "lineage", ())))
                print(f"result: {answer.result_sha256}")
            return 2 if answer.disposition == "unknown" else 0
        elif args.command == "chat":
            return _chat(runtime, args.session, args.no_minimax)
        elif args.command == "dimensions":
            if args.action == "list":
                print(json.dumps(runtime.dimensions(), indent=2))
            elif args.action == "show":
                values = {item["dimension_id"]: item for item in runtime.dimensions()}
                if args.dimension not in values:
                    raise ValueError("DIMENSION_NOT_FOUND")
                print(json.dumps(values[args.dimension], indent=2))
            else:
                if args.dimension is None:
                    raise ValueError("DIMENSION_REQUIRED")
                print(runtime.use_dimension(args.session, args.dimension))
        elif args.command == "field":
            print(json.dumps(runtime.field(args.session, args.scope), indent=2))
        elif args.command in {"state", "trace", "evidence"}:
            value = runtime.result_payload(args.result)
            key = {
                "state": None,
                "trace": "lineage",
                "evidence": "evidence_ids",
            }[args.command]
            print(json.dumps(value if key is None else value.get(key, []), indent=2))
        elif args.command == "replay":
            print(runtime.replay(args.result).response_text)
        elif args.command == "verify":
            okay, failures = runtime.verify()
            print(json.dumps({"verified": okay, "failures": failures}, indent=2))
            return 0 if okay else 65
        elif args.command == "import-sources":
            print(json.dumps(runtime.import_sources(args.from_workspace), indent=2))
        elif args.command == "session":
            print(runtime.store.forget_turn(args.session, args.turn))
        elif args.command == "qualify":
            report = run_panel(runtime, args.panel)
            print(json.dumps(report, indent=2))
            return 0 if report["passed"] else 2
        return 0
    except ValueError as exc:
        message = str(exc)
        print(f"moth-1.1: {message}", file=sys.stderr)
        if "RESOURCE_LIMIT" in message:
            return 70
        if "QUARANTINE" in message or "MISMATCH" in message or "CORRUPT" in message:
            return 65
        if "UNSUPPORTED" in message or "AMBIGUOUS" in message:
            return 2
        return 64
