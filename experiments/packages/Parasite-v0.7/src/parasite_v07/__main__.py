"""CLI for the isolated Parasite v0.7 vector instance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .chat import run as run_chat
from .runtime import ParasiteRuntime

REPO = Path(__file__).resolve().parents[5]


def _emit(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m parasite_v07")
    parser.add_argument("--workspace", default=str(REPO / "var/parasite-v07"))
    parser.add_argument("--encoder-model", default=str(REPO / ".models/all-MiniLM-L6-v2"))
    parser.add_argument("--checkpoint", default=str(REPO / "workspaces/ltm-i2-r1/checkpoint-v3"))
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--m3-enrichment", choices=("disabled", "best_effort"))
    parser.add_argument("--m3-model", default="MiniMax-M3")
    parser.add_argument("--m3-api-key-env", default="MINIMAX_API_KEY")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--root", default=str(REPO / "experiments/packages/Parasite-v0.7/config/root-vector-v1.json"))
    init.add_argument("--primary", default=str(REPO / "experiments/packages/Parasite-v0.7/config/primary-v07.json"))
    chat = commands.add_parser("chat")
    chat.add_argument("--session", default="main")
    ingest = commands.add_parser("ingest")
    ingest.add_argument("--file", required=True)
    ingest.add_argument("--source-id", required=True)
    ingest.add_argument("--tier", choices=("weight", "secondary"), required=True)
    ingest.add_argument("--session")
    confirm = commands.add_parser("confirm")
    confirm.add_argument("--token", required=True)
    turn = commands.add_parser("turn")
    turn.add_argument("--text", required=True)
    turn.add_argument("--session", default="main")
    turn.add_argument("--turn-id", required=True)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("--session")
    clear = commands.add_parser("clear-session")
    clear.add_argument("--session", required=True)
    args = parser.parse_args(argv)
    runtime = ParasiteRuntime(
        args.workspace, encoder_model=args.encoder_model, checkpoint=args.checkpoint,
        device=args.device, m3_enrichment=args.m3_enrichment, m3_model=args.m3_model,
        m3_api_key_env=args.m3_api_key_env)
    if args.command == "chat":
        if runtime.store.data["root"] is None:
            runtime.init(REPO / "experiments/packages/Parasite-v0.7/config/root-vector-v1.json",
                         REPO / "experiments/packages/Parasite-v0.7/config/primary-v07.json")
        return run_chat(runtime, args.session)
    if args.command == "init":
        result = runtime.init(args.root, args.primary)
    elif args.command == "ingest":
        result = runtime.ingest(text=Path(args.file).read_text(encoding="utf-8"),
                                source_id=args.source_id, tier=args.tier,
                                session_id=args.session)
    elif args.command == "confirm":
        result = runtime.confirm(args.token)
    elif args.command == "turn":
        result = runtime.turn(text=args.text, session_id=args.session,
                              turn_id=args.turn_id)
    elif args.command == "clear-session":
        runtime.clear_session(args.session)
        result = {"disposition": "cleared", "session_id": args.session}
    else:
        result = runtime.inspect(args.session)
    _emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
