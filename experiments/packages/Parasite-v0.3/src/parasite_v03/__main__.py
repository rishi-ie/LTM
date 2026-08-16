"""Command line entry point for the separate Parasite 0.3 runtime."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .chat import run as chat_run
from .migration import import_v02
from .runtime import ParasiteRuntime


def _emit(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m parasite_v03")
    parser.add_argument("--workspace", default="var/parasite-v03")
    parser.add_argument("--encoder-model", default=".models/all-MiniLM-L6-v2")
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--compiler", choices=("local", "m3", "vector"))
    parser.add_argument("--m3-enrichment", choices=("disabled", "best_effort"))
    parser.add_argument("--m3-model", default="MiniMax-M3")
    parser.add_argument("--m3-api-key-env", default="MINIMAX_API_KEY")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--root", required=True)
    init.add_argument("--primary", required=True)
    ingest = sub.add_parser("ingest")
    ingest.add_argument("--file", required=True)
    ingest.add_argument("--source-id", required=True)
    ingest.add_argument("--tier", choices=("weight", "secondary"), required=True)
    ingest.add_argument("--session")
    confirm = sub.add_parser("confirm")
    confirm.add_argument("--token", required=True)
    turn = sub.add_parser("turn")
    turn.add_argument("--text", required=True)
    turn.add_argument("--session", default="main")
    turn.add_argument("--turn-id", required=True)
    chat = sub.add_parser("chat")
    chat.add_argument("--session", default="main")
    inspect = sub.add_parser("inspect")
    inspect.add_argument("--session")
    topology = sub.add_parser("topology")
    topology.add_argument("--session")
    source = sub.add_parser("source")
    source.add_argument("--source-id", required=True)
    update = sub.add_parser("root-update")
    update.add_argument("--root", required=True)
    update.add_argument("--new-checkpoint")
    migrate = sub.add_parser("import-v02")
    migrate.add_argument("--state", required=True)
    migrate.add_argument("--root", required=True)
    migrate.add_argument("--primary", required=True)
    args = parser.parse_args(argv)
    runtime = ParasiteRuntime(args.workspace, encoder_model=args.encoder_model,
                              checkpoint=args.checkpoint, device=args.device,
                              compiler_mode=args.compiler, m3_model=args.m3_model,
                              m3_api_key_env=args.m3_api_key_env,
                              m3_enrichment=args.m3_enrichment)
    if args.command == "init":
        result = runtime.init(args.root, args.primary)
    elif args.command == "ingest":
        result = runtime.ingest(text=Path(args.file).read_text(encoding="utf-8"), source_id=args.source_id, tier=args.tier, session_id=args.session)
    elif args.command == "confirm":
        result = runtime.confirm(args.token)
    elif args.command == "turn":
        result = runtime.turn(text=args.text, session_id=args.session, turn_id=args.turn_id)
    elif args.command == "chat":
        return chat_run(runtime, args.session)
    elif args.command == "inspect":
        result = runtime.inspect(args.session)
    elif args.command == "topology":
        result = runtime.topology(args.session)
    elif args.command == "source":
        print(runtime.store.envelope(args.source_id).text)
        return 0
    elif args.command == "root-update":
        result = runtime.recompile_root(args.root, args.new_checkpoint)
    else:
        result = import_v02(runtime, args.state, root=args.root, primary=args.primary)
    _emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
