from __future__ import annotations

import argparse
import json
from pathlib import Path

from .demo import demo
from .runtime import PlanningRuntime
from .templates import primary_source, root_template


def _read(path): return json.loads(Path(path).read_text())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ltm_four_level_f8")
    parser.add_argument("command", choices=("init", "preview-plan", "confirm-plan", "confirm-plan-write", "cancel-plan", "turn", "say", "chat", "inspect", "explain", "activate-generation", "verify", "demo", "run-all"))
    parser.add_argument("--workspace", type=Path, default=Path("workspaces/ltm-four-level-f8-r1")); parser.add_argument("--action-root", type=Path); parser.add_argument("--root", type=Path); parser.add_argument("--primary", type=Path); parser.add_argument("--model-snapshot", type=Path); parser.add_argument("--input", type=Path); parser.add_argument("--session", default="session-a"); parser.add_argument("--text"); parser.add_argument("--turn-id"); parser.add_argument("--token"); parser.add_argument("--plan"); parser.add_argument("--generation"); parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "demo": result = demo(args.workspace, args.action_root)
    elif args.command == "run-all":
        from .runner import run_all
        result = run_all(args.workspace)
    else:
        runtime = PlanningRuntime(args.workspace, snapshot=args.model_snapshot)
        if args.command == "init": result = runtime.init(args.action_root, _read(args.root) if args.root else root_template(), _read(args.primary) if args.primary else primary_source(), verify_weights=True)
        elif args.command == "preview-plan": result = runtime.preview_plan(_read(args.input))
        elif args.command == "confirm-plan": result = runtime.confirm_plan(args.token, tenant_id=runtime.data["tenant_id"], reality_id=runtime.data["reality_id"], session_id=args.session)
        elif args.command == "confirm-plan-write": result = runtime.confirm_plan_write(args.token, tenant_id=runtime.data["tenant_id"], reality_id=runtime.data["reality_id"], session_id=args.session)
        elif args.command == "cancel-plan": result = runtime.cancel_plan(args.token, tenant_id=runtime.data["tenant_id"], reality_id=runtime.data["reality_id"], session_id=args.session)
        elif args.command == "turn": result = runtime.turn(_read(args.input))
        elif args.command == "say": result = runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": args.turn_id or "cli-turn", "tenant_id": runtime.data["tenant_id"], "reality_id": runtime.data["reality_id"], "session_id": args.session, "text": args.text})
        elif args.command == "chat":
            count = 0
            while True:
                try: text = input("parasite-f8> ")
                except EOFError: break
                if text.strip() in {"exit", "quit"}: break
                count += 1; print(json.dumps(runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": f"chat-{count}", "tenant_id": runtime.data["tenant_id"], "reality_id": runtime.data["reality_id"], "session_id": args.session, "text": text}), ensure_ascii=False, indent=2))
            result = {"disposition": "chat_closed"}
        elif args.command == "inspect": result = runtime.inspect(args.session)
        elif args.command == "explain": result = runtime.explain(args.plan)
        elif args.command == "activate-generation": runtime.activate_generation(args.generation); result = runtime.inspect(args.session)
        else: result = runtime.verify()
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2)); return 0 if result.get("passed", result.get("verified", True)) else 1


if __name__ == "__main__": raise SystemExit(main())
