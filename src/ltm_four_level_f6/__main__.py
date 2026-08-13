from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .model import default_snapshot
from .runtime import NaturalRuntime
from .templates import root_template, primary_source


def _read(path): return json.loads(Path(path).read_text())
def _request(runtime, args, text, mode="natural"):
    return runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": args.turn_id or "cli-" + hashlib.sha256(text.encode()).hexdigest()[:16], "tenant_id": runtime.data["tenant_id"], "reality_id": runtime.data["reality_id"], "session_id": args.session, "text": text, "mode": mode})


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ltm_four_level_f6"); parser.add_argument("command", choices=("init", "turn", "say", "controlled", "confirm", "cancel", "select", "chat", "inspect", "explain", "clear-session", "activate-generation", "verify", "demo", "run-all")); parser.add_argument("--workspace", type=Path, default=Path("workspaces/ltm-four-level-f6-r1")); parser.add_argument("--root", type=Path); parser.add_argument("--primary", type=Path); parser.add_argument("--model-snapshot", type=Path, default=default_snapshot()); parser.add_argument("--input", type=Path); parser.add_argument("--session", default="session-a"); parser.add_argument("--text"); parser.add_argument("--turn-id"); parser.add_argument("--token"); parser.add_argument("--continuation"); parser.add_argument("--choice"); parser.add_argument("--turn"); parser.add_argument("--generation"); parser.add_argument("--offline", action="store_true"); args = parser.parse_args(argv)
    if args.command == "demo":
        from .demo import demo
        result = demo(args.workspace)
    elif args.command == "run-all":
        from .runner import run_all
        result = run_all(args.workspace)
    else:
        runtime = NaturalRuntime(args.workspace, snapshot=args.model_snapshot)
        if args.command == "init": result = runtime.init(_read(args.root) if args.root else root_template(), _read(args.primary) if args.primary else primary_source())
        elif args.command == "turn": result = runtime.turn(_read(args.input))
        elif args.command in {"say", "controlled"}: result = _request(runtime, args, args.text, "controlled" if args.command == "controlled" else "natural")
        elif args.command in {"confirm", "cancel"}: result = _request(runtime, args, args.command.capitalize() + " it.")
        elif args.command == "select": result = _request(runtime, args, f"select {args.continuation} {args.choice}", "controlled")
        elif args.command == "inspect": result = runtime.inspect(args.session)
        elif args.command == "explain": result = runtime.explain(args.turn)
        elif args.command == "clear-session": result = _request(runtime, args, "Clear this session.")
        elif args.command == "activate-generation": runtime.activate_generation(args.generation); result = runtime.inspect(args.session)
        elif args.command == "verify": result = runtime.verify()
        else:
            counter = 0
            while True:
                try: value = input("parasite> ")
                except EOFError: break
                if value.strip() in {"exit", "quit"}: break
                counter += 1; args.turn_id = f"chat-{counter}"; print(json.dumps(_request(runtime, args, value), ensure_ascii=False, indent=2))
            result = {"disposition": "chat_closed"}
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False, default=list)); return 0 if result.get("passed", result.get("verified", True)) else 1


if __name__ == "__main__": raise SystemExit(main())
