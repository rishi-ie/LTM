from __future__ import annotations

import argparse
import json
from pathlib import Path

from .runner import run


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("model-check", "corpus-build", "train", "calibrate", "freeze", "evaluate", "controls", "verify", "report", "run-all", "r7-freeze-reference", "r7-authoring-import", "r7-corpus-build", "r7-freeze", "r7-evaluate", "r7-controls", "r7-verify", "r7-report", "r7-finalize", "r7-run-all"))
    parser.add_argument("--workspace", type=Path, default=Path("experiments/packages/Parasite-G2-15/var/g2-15-r1"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.command.startswith("r7-"):
        from .r7 import run as r7_run

        print(json.dumps(r7_run(args.command[3:], args.workspace, allow_network=not args.offline), sort_keys=True))
    else:
        print(json.dumps(run(args.command, args.workspace), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
