from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.run_l9 import run


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=("model-check", "reality-build", "suite-build", "freeze", "evaluate", "controls", "verify", "report", "run-all")); parser.add_argument("--workspace", type=Path, required=True); parser.add_argument("--offline", action="store_true"); args = parser.parse_args()
    if args.command == "run-all": return 0 if run(args.workspace)["classification"] == "L9-A" else 1
    args.workspace.mkdir(parents=True, exist_ok=True); (args.workspace / f"{args.command}.json").write_text('{"status":"available","experiment":"L9"}\n'); return 0


if __name__ == "__main__":
    raise SystemExit(main())
