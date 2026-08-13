from __future__ import annotations

import argparse
import json
from pathlib import Path

from .runner import run_all
from .runtime import CalibratedNaturalRuntime
from .templates import primary_source, root_template


def _read(path): return json.loads(Path(path).read_text())


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ltm_four_level_f61"); parser.add_argument("command", choices=("init", "turn", "say", "inspect", "explain", "verify", "run-all")); parser.add_argument("--workspace", type=Path, default=Path("workspaces/ltm-four-level-f61-r1")); parser.add_argument("--root", type=Path); parser.add_argument("--primary", type=Path); parser.add_argument("--input", type=Path); parser.add_argument("--session", default="session-a"); parser.add_argument("--text"); parser.add_argument("--turn-id", default="cli-turn"); parser.add_argument("--offline", action="store_true"); parser.add_argument("--replay", action="store_true"); args = parser.parse_args(argv)
    if args.command == "run-all": result = run_all(args.workspace, replay=args.replay)
    else:
        runtime = CalibratedNaturalRuntime(args.workspace)
        if args.command == "init": result = runtime.init(_read(args.root) if args.root else root_template(), _read(args.primary) if args.primary else primary_source())
        elif args.command == "turn": result = runtime.turn(_read(args.input))
        elif args.command == "say": result = runtime.turn({"turn_revision": "natural-conversation/1", "turn_id": args.turn_id, "tenant_id": runtime.data["tenant_id"], "reality_id": runtime.data["reality_id"], "session_id": args.session, "text": args.text})
        elif args.command == "inspect": result = runtime.inspect(args.session)
        elif args.command == "explain": result = runtime.explain(args.turn_id)
        else: result = runtime.verify()
    print(json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2)); return 0 if result.get("passed", result.get("verified", True)) else 1


if __name__ == "__main__": raise SystemExit(main())
