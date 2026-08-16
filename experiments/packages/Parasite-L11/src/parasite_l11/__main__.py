from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiment import (
    ROOT,
    build_fixtures,
    calibrate,
    controls,
    evaluate,
    run_all,
    runtime_replay,
    verify,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_l11"); parser.add_argument("command", choices=("fixtures-build", "calibrate", "runtime-replay", "evaluate", "controls", "verify", "report", "run-all")); parser.add_argument("--workspace", type=Path, default=ROOT / "experiments/packages/Parasite-L11/var/l11-r1"); parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv); config = json.loads((ROOT / "experiments/packages/Parasite-L11/config/runtime-l11.json").read_text()); model_path = ROOT / config["model_path"]
    if not args.offline: raise SystemExit("L11_OFFLINE_REQUIRED")
    if args.command == "fixtures-build": result = build_fixtures(args.workspace)
    elif args.command == "calibrate": result = calibrate(args.workspace, model_path)
    elif args.command == "runtime-replay": result = runtime_replay(args.workspace, model_path)
    elif args.command == "evaluate": result = evaluate(args.workspace)
    elif args.command == "controls": result = controls(args.workspace, model_path)
    elif args.command == "verify": result = verify(args.workspace)
    elif args.command == "report": result = json.loads((args.workspace / "report.json").read_text())
    else: result = run_all(args.workspace, model_path)
    print(json.dumps(result, sort_keys=True, indent=2, default=str)); return 0 if result.get("classification") in {None, "L11-A", "L11-S"} else 1


if __name__ == "__main__": raise SystemExit(main())
