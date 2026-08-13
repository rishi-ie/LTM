"""Parasite 0.2 public CLI; v0.1 is explicitly namespaced as `legacy`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from parasite import legacy
from parasite.migration import import_v01
from parasite.v02.runtime import LocalParasiteRuntime
from parasite.v02.chat import main as chat_main


def _load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _emit(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or __import__("sys").argv[1:])
    if argv and argv[0] == "legacy":
        return legacy.main(argv[1:])
    parser = argparse.ArgumentParser(prog="python -m parasite")
    parser.add_argument("--workspace", default="var/parasite-v02")
    sub = parser.add_subparsers(dest="command", required=True)
    chat = sub.add_parser("chat"); chat.add_argument("--session", default="main"); chat.add_argument("--model-snapshot")
    init = sub.add_parser("init"); init.add_argument("--root", required=True); init.add_argument("--primary", required=True); init.add_argument("--profile", choices=("local-conversation", "local-agent"), default="local-conversation")
    apply = sub.add_parser("apply"); apply.add_argument("--input", required=True)
    for command in ("turn", "controlled"):
        item = sub.add_parser(command); item.add_argument("--input", required=True)
    inspect = sub.add_parser("inspect"); inspect.add_argument("--session")
    sub.add_parser("verify")
    for command in ("preview-action", "preview-plan"):
        item = sub.add_parser(command); item.add_argument("--input", required=True)
    migrate = sub.add_parser("import-v01"); migrate.add_argument("--input", required=True); migrate.add_argument("--root", required=True); migrate.add_argument("--primary", required=True); migrate.add_argument("--profile", choices=("local-conversation", "local-agent"), default="local-conversation")
    args = parser.parse_args(argv)
    if args.command == "chat":
        return chat_main(args.workspace, args.session, args.model_snapshot)
    if args.command == "import-v01":
        _emit(import_v01(args.input, args.workspace, _load(args.root), _load(args.primary), profile=args.profile)); return 0
    runtime = LocalParasiteRuntime(args.workspace)
    if args.command == "init": result = runtime.init(_load(args.root), _load(args.primary), profile=args.profile)
    elif args.command == "apply": result = runtime.apply(_load(args.input))
    elif args.command in {"turn", "controlled"}: result = runtime.controlled_turn(_load(args.input))
    elif args.command == "inspect": result = runtime.inspect(args.session)
    elif args.command == "verify": result = runtime.verify()
    elif args.command == "preview-action": result = runtime.preview_action(_load(args.input))
    else: result = runtime.preview_plan(_load(args.input))
    _emit(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
