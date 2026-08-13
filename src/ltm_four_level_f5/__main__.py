from __future__ import annotations

import argparse
import json
from pathlib import Path

from .runner import run_all
from .runtime import ConversationalRuntime
from .templates import primary_source, root_template


def _read(path): return json.loads(Path(path).read_text())


def _turn(runtime, args):
    if args.input: return runtime.turn(_read(args.input))
    turn_id = args.turn_id or "cli-" + __import__("hashlib").sha256(args.text.encode()).hexdigest()[:16]
    return runtime.turn({"turn_revision": "controlled-conversation/1", "turn_id": turn_id, "tenant_id": runtime.f4.data["tenant_id"], "reality_id": runtime.f4.data["reality_id"], "session_id": args.session, "text": args.text})


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ltm_four_level_f5"); parser.add_argument("command", choices=("init", "turn", "say", "confirm", "cancel", "select", "chat", "inspect", "explain", "clear-session", "activate-state", "verify", "demo", "run-all")); parser.add_argument("--workspace", type=Path, default=Path("workspaces/ltm-four-level-f5-r1")); parser.add_argument("--root", type=Path); parser.add_argument("--primary", type=Path); parser.add_argument("--input", type=Path); parser.add_argument("--session", default="session-a"); parser.add_argument("--text"); parser.add_argument("--turn-id"); parser.add_argument("--token"); parser.add_argument("--continuation"); parser.add_argument("--choice"); parser.add_argument("--turn"); parser.add_argument("--generation"); parser.add_argument("--offline", action="store_true"); args = parser.parse_args(argv)
    if args.command == "run-all": result = run_all(args.workspace)
    elif args.command == "demo":
        from .demo import demo
        result = demo(args.workspace)
    else:
        runtime = ConversationalRuntime(args.workspace)
        if args.command == "init": result = runtime.init(_read(args.root) if args.root else root_template(), _read(args.primary) if args.primary else primary_source())
        elif args.command in {"turn", "say"}: result = _turn(runtime, args)
        elif args.command in {"confirm", "cancel"}:
            text = f"{args.command} {args.token}"; args.text = text; args.turn_id = args.turn_id or args.command + "-" + args.token[:12]; result = _turn(runtime, args)
        elif args.command == "select": args.text = f"select {args.continuation} {args.choice}"; args.turn_id = args.turn_id or "select-" + args.continuation[:12]; result = _turn(runtime, args)
        elif args.command == "inspect": result = runtime.inspect(args.session)
        elif args.command == "explain": result = runtime.explain(args.turn)
        elif args.command == "clear-session": args.text = "Clear this session."; args.turn_id = args.turn_id or "clear-" + args.session; result = _turn(runtime, args)
        elif args.command == "activate-state": runtime.activate_state(args.generation); result = runtime.inspect()
        elif args.command == "verify": result = runtime.verify()
        else:
            counter = 0
            while True:
                try: text = input("parasite> ")
                except EOFError: break
                if text.strip() in {"exit", "quit"}: break
                counter += 1; print(json.dumps(runtime.turn({"turn_revision": "controlled-conversation/1", "turn_id": f"chat-{counter}", "tenant_id": runtime.f4.data["tenant_id"], "reality_id": runtime.f4.data["reality_id"], "session_id": args.session, "text": text}), ensure_ascii=False, indent=2))
            result = {"disposition": "chat_closed"}
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False, default=list)); return 0 if result.get("passed", result.get("verified", True)) else 1


if __name__ == "__main__": raise SystemExit(main())
