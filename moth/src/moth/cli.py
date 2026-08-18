"""Terminal interface for Moth."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .chat import run_chat
from .dimensions import load_dimension
from .hashing import canonical_bytes
from .qualification import readiness, run_panel, run_renderer_live
from .runtime import MothRuntime


def _repository() -> Path:
    return Path(__file__).resolve().parents[2]


def _parser() -> argparse.ArgumentParser:
    repository = _repository()
    parser = argparse.ArgumentParser(prog="moth")
    parser.add_argument("--workspace", default=str(repository.parent / "workspaces" / "moth-main"))
    sub = parser.add_subparsers(dest="command")

    init = sub.add_parser("init")
    init.add_argument("--root", default=str(repository / "config" / "moth-root-v1.json"))
    init.add_argument("--model", required=True)
    init.add_argument(
        "--parasite-root", default=str(repository.parent / "runtime" / "config" / "root-v19.json")
    )

    compile_command = sub.add_parser("compile")
    compile_command.add_argument("--source-id", required=True)
    inputs = compile_command.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--file")
    inputs.add_argument("--stdin", action="store_true")
    inputs.add_argument("--text")
    compile_command.add_argument("--tier", choices=("primary", "weight", "secondary"), required=True)
    compile_command.add_argument("--scope", required=True)
    compile_command.add_argument("--independent-source-key")

    compile_dir = sub.add_parser("compile-dir")
    compile_dir.add_argument("--directory", required=True)
    compile_dir.add_argument("--include", action="append", default=["*.md", "*.txt"])
    compile_dir.add_argument("--tier", choices=("primary", "weight", "secondary"), required=True)
    compile_dir.add_argument("--scope", required=True)

    ask = sub.add_parser("ask")
    ask.add_argument("--session", default="main")
    ask.add_argument("--dimension", action="append")
    ask.add_argument("--request-id", required=True)
    ask.add_argument("--text", required=True)
    ask.add_argument("--scope", default="global")
    ask.add_argument("--explain", action="store_true")
    ask.add_argument("--state", action="store_true")
    ask.add_argument("--json", action="store_true")
    ask.add_argument("--no-minimax", action="store_true")

    chat = sub.add_parser("chat")
    chat.add_argument("--session", default="main")
    chat.add_argument("--no-minimax", action="store_true")

    dimensions = sub.add_parser("dimensions")
    dimension_sub = dimensions.add_subparsers(dest="dimension_command", required=True)
    add = dimension_sub.add_parser("add")
    add.add_argument("--file", required=True)
    validate = dimension_sub.add_parser("validate")
    validate.add_argument("dimension")
    dimension_sub.add_parser("list")
    show = dimension_sub.add_parser("show")
    show.add_argument("dimension_id")
    activate = dimension_sub.add_parser("activate")
    activate.add_argument("dimension_id")
    activate.add_argument("--session", default="main")
    deactivate = dimension_sub.add_parser("deactivate")
    deactivate.add_argument("dimension_id")
    deactivate.add_argument("--session", default="main")
    export = dimension_sub.add_parser("export")
    export.add_argument("dimension_id")
    export.add_argument("--output", required=True)
    grounded = dimension_sub.add_parser("grounded")
    grounded.add_argument("--result", required=True)

    field = sub.add_parser("field")
    field.add_argument("--session", default="main")
    field.add_argument("--scope", default="global")

    state = sub.add_parser("state")
    state.add_argument("--result", required=True)
    trace = sub.add_parser("trace")
    trace.add_argument("--result", required=True)
    evidence = sub.add_parser("evidence")
    evidence.add_argument("--result", required=True)
    replay = sub.add_parser("replay")
    replay.add_argument("--result", required=True)
    replay.add_argument("--offline", action="store_true")
    sub.add_parser("verify")

    promote = sub.add_parser("promote")
    promote.add_argument("--session", required=True)
    promote.add_argument("--turn", required=True)
    promote.add_argument("--source-id", required=True)
    promote.add_argument("--tier", choices=("primary", "weight"), required=True)
    promote.add_argument("--scope", default="global")
    retract = sub.add_parser("retract")
    retract.add_argument("source_id")
    forget = sub.add_parser("session")
    session_sub = forget.add_subparsers(dest="session_command", required=True)
    forget_turn = session_sub.add_parser("forget")
    forget_turn.add_argument("--session", required=True)
    forget_turn.add_argument("--turn", required=True)

    qualify = sub.add_parser("qualify")
    qualify.add_argument(
        "lane",
        nargs="?",
        choices=("status", "preflight", "blind", "renderer-live"),
        default="status",
    )
    qualify.add_argument("--panel")
    qualify.add_argument("--authorize-cost", action="store_true")
    qualify.add_argument("--cases", type=int, default=20)
    return parser


def _runtime(workspace: str) -> MothRuntime:
    return MothRuntime(workspace)


def _result(runtime: MothRuntime, result_hash: str) -> dict:
    return runtime.store.read_json(runtime.store.base / "results" / f"{result_hash}.json")


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            repository = _repository()
            dimensions = sorted((repository / "config" / "dimensions").glob("*.json"))
            MothRuntime.initialize(
                args.workspace, args.root, args.model, args.parasite_root, dimensions
            )
            print(f"Initialized Moth workspace: {Path(args.workspace).resolve()}")
            return 0
        runtime = _runtime(args.workspace)
        if not runtime.store.initialized:
            if args.command is None:
                repository = _repository()
                runtime = MothRuntime.initialize(
                    args.workspace,
                    repository / "config" / "moth-root-v1.json",
                    repository.parent / ".models" / "bge-large-en-v1.5",
                    repository.parent / "runtime" / "config" / "root-v19.json",
                    sorted((repository / "config" / "dimensions").glob("*.json")),
                )
            else:
                parser.error("workspace is not initialized; run `moth init` first")
        if args.command is None:
            return run_chat(runtime)
        if args.command == "compile":
            if args.file:
                text = Path(args.file).read_text(encoding="utf-8")
            elif args.stdin:
                text = sys.stdin.read()
            else:
                text = args.text
            artifact, generation = runtime.compile(
                source_id=args.source_id,
                text=text,
                tier=args.tier,
                scope_id=args.scope,
                independent_source_key=args.independent_source_key,
            )
            print(json.dumps({"artifact": artifact, "generation": generation}, indent=2))
        elif args.command == "compile-dir":
            directory = Path(args.directory)
            paths = sorted({path for pattern in args.include for path in directory.glob(pattern) if path.is_file()})
            for path in paths:
                runtime.compile(
                    source_id=path.relative_to(directory).as_posix().replace("/", ":"),
                    text=path.read_text(encoding="utf-8"),
                    tier=args.tier,
                    scope_id=args.scope,
                    independent_source_key=path.relative_to(directory).as_posix(),
                )
            print(f"Compiled {len(paths)} sources.")
        elif args.command == "ask":
            result = runtime.ask(
                session_id=args.session,
                request_id=args.request_id,
                question=args.text,
                scope_id=args.scope,
                dimension_ids=args.dimension,
                use_minimax=not args.no_minimax,
            )
            if args.json:
                print(canonical_bytes(result).decode())
            else:
                print(result.response_text)
                if args.state:
                    print("\nCandidate state:")
                    for row in result.candidates:
                        print(row)
                if args.explain:
                    print("\nLineage:")
                    print("\n".join(result.lineage) or "No decisive factor lineage.")
                print(f"result: {result.result_sha256}")
            return 0 if result.disposition not in {"unknown"} else 2
        elif args.command == "chat":
            return run_chat(runtime, args.session, args.no_minimax)
        elif args.command == "dimensions":
            active = runtime.store.active()
            if args.dimension_command == "add":
                value = load_dimension(args.file)
                runtime.store.store_named("dimensions", value["dimension_sha256"], value)
                active["dimension_ids"][value["dimension_id"]] = value["dimension_sha256"]
                runtime.store.write_json(runtime.store.base / "active.json", active)
                print(value["dimension_sha256"])
            elif args.dimension_command == "validate":
                candidate = Path(args.dimension)
                value = load_dimension(candidate) if candidate.is_file() else runtime._dimension_by_id(args.dimension)
                print(json.dumps({"valid": True, "dimension_sha256": value["dimension_sha256"]}, indent=2))
            elif args.dimension_command == "list":
                print(json.dumps(runtime.dimensions(), indent=2))
            elif args.dimension_command == "show":
                print(json.dumps(runtime._dimension_by_id(args.dimension_id), indent=2))
            elif args.dimension_command == "activate":
                print(runtime.activate_dimension(args.session, args.dimension_id))
            elif args.dimension_command == "deactivate":
                print(runtime.deactivate_dimension(args.session, args.dimension_id))
            elif args.dimension_command == "export":
                Path(args.output).write_bytes(canonical_bytes(runtime._dimension_by_id(args.dimension_id)) + b"\n")
            elif args.dimension_command == "grounded":
                result = _result(runtime, args.result)
                program = runtime.store.read_json(
                    runtime.store.base / "programs" / f"{result['program_sha256']}.json"
                )
                print(json.dumps(program, indent=2))
        elif args.command == "field":
            print(json.dumps(runtime.field(args.session, args.scope), indent=2))
        elif args.command in {"state", "trace", "evidence"}:
            result = _result(runtime, args.result)
            key = {"state": "candidates", "trace": "lineage", "evidence": "evidence"}[args.command]
            print(json.dumps(result[key], indent=2))
        elif args.command == "replay":
            print(runtime.replay(args.result).response_text)
        elif args.command == "verify":
            okay, failures = runtime.store.verify()
            print(json.dumps({"verified": okay, "failures": failures}, indent=2))
            return 0 if okay else 65
        elif args.command == "promote":
            turn = runtime.store.read_json(
                runtime.store.base / "sessions" / args.session / "turns" / f"{args.turn}.json"
            )
            artifact, generation = runtime.compile(
                source_id=args.source_id,
                text=turn["text"],
                tier=args.tier,
                scope_id=args.scope,
                independent_source_key=args.source_id,
            )
            print(json.dumps({"artifact": artifact, "generation": generation}, indent=2))
        elif args.command == "retract":
            print(runtime.store.retract_source(args.source_id))
        elif args.command == "session" and args.session_command == "forget":
            print(runtime.store.forget_turn(args.session, args.turn))
        elif args.command == "qualify":
            if args.lane == "status":
                print(json.dumps(readiness(runtime), indent=2))
            elif args.lane == "renderer-live":
                try:
                    report = run_renderer_live(runtime, args.cases, args.authorize_cost)
                except (OSError, RuntimeError) as exc:
                    print(f"moth: {exc}", file=sys.stderr)
                    return 69
                print(json.dumps(report, indent=2))
            else:
                if not args.panel:
                    raise ValueError("MOTH_Q1_PANEL_REQUIRED")
                report = run_panel(runtime, args.panel, args.lane)
                print(json.dumps(report, indent=2))
                return 0 if report["passed"] else 2
        return 0
    except ValueError as exc:
        message = str(exc)
        print(f"moth: {message}", file=sys.stderr)
        if "SCOPE_TOO_LARGE" in message or "RESOURCE_LIMIT" in message:
            return 70
        if "QUARANTINE" in message or "MISMATCH" in message or "CORRUPT" in message:
            return 65
        if "UNSUPPORTED" in message or "AMBIGUOUS" in message or "NO_ACTIVE" in message:
            return 2
        return 64
