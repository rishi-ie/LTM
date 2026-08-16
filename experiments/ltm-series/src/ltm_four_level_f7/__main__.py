from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .demo import demo
from .model_support import natural_turn
from .runtime import ToolAgencyRuntime
from .templates import primary_source, root_template


def _read(path): return json.loads(Path(path).read_text())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ltm_four_level_f7"); parser.add_argument("command", choices=("init", "preview", "turn", "say", "confirm-action", "cancel-action", "chat", "inspect", "explain", "activate-generation", "verify", "demo", "run-all")); parser.add_argument("--workspace", type=Path, default=Path("workspaces/ltm-four-level-f7-r1")); parser.add_argument("--action-root", type=Path); parser.add_argument("--root", type=Path); parser.add_argument("--primary", type=Path); parser.add_argument("--model-snapshot", type=Path); parser.add_argument("--input", type=Path); parser.add_argument("--session", default="session-a"); parser.add_argument("--text"); parser.add_argument("--turn-id"); parser.add_argument("--token"); parser.add_argument("--action"); parser.add_argument("--generation"); parser.add_argument("--offline", action="store_true"); args = parser.parse_args(argv)
    if args.command == "demo": result = demo(args.workspace, args.action_root)
    elif args.command == "run-all":
        from .runner import run_all
        result = run_all(args.workspace)
    else:
        runtime = ToolAgencyRuntime(args.workspace, snapshot=args.model_snapshot)
        if args.command == "init": result = runtime.init(args.action_root, _read(args.root) if args.root else root_template(), _read(args.primary) if args.primary else primary_source(), verify_weights=True)
        elif args.command == "preview": result = runtime.preview(_read(args.input))
        elif args.command == "turn": result = runtime.turn(_read(args.input))
        elif args.command == "say": result = runtime.turn(natural_turn(args.turn_id or "cli-" + hashlib.sha256(args.text.encode()).hexdigest()[:16], args.text, args.session))
        elif args.command == "confirm-action": result = runtime.confirm(args.token, tenant_id=runtime.data["tenant_id"], reality_id=runtime.data["reality_id"], session_id=args.session)
        elif args.command == "cancel-action": result = runtime.cancel(args.token, tenant_id=runtime.data["tenant_id"], reality_id=runtime.data["reality_id"], session_id=args.session)
        elif args.command == "inspect": result = runtime.inspect(args.session)
        elif args.command == "explain": result = runtime.explain(args.action)
        elif args.command == "activate-generation": runtime.activate_generation(args.generation); result = runtime.inspect(args.session)
        elif args.command == "verify": result = runtime.verify()
        else:
            counter = 0
            while True:
                try: text = input("parasite-f7> ")
                except EOFError: break
                if text.strip() in {"exit", "quit"}: break
                counter += 1; print(json.dumps(runtime.turn(natural_turn(f"chat-{counter}", text, args.session)), ensure_ascii=False, indent=2))
            result = {"disposition": "chat_closed"}
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2)); return 0 if result.get("passed", result.get("verified", True)) else 1


if __name__ == "__main__": raise SystemExit(main())
