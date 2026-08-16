from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "experiments/packages/Parasite-L10-1"))
from benchmarks.run_l10_1 import run


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("model-check", "dataset-audit", "grammar-check", "knowledge-build", "policy-compile", "solver-check", "develop", "locked-build", "freeze", "generated-evaluate", "official-build", "official-evaluate", "controls", "verify", "report", "run-all"))
    parser.add_argument("--workspace", type=Path, default=ROOT / "experiments/packages/Parasite-L10-1" / "var" / "l10-1-r1")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    result = run(args.workspace)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["classification"] == "L10.1-A" else 1


if __name__ == "__main__":
    raise SystemExit(main())
