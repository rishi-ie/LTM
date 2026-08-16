from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "experiments/packages/Parasite-L10"))
from benchmarks.run_l10 import run


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=(
            "model-check",
            "dataset-pin",
            "knowledge-build",
            "policy-compile",
            "develop",
            "locked-build",
            "freeze",
            "generated-evaluate",
            "official-evaluate",
            "controls",
            "verify",
            "report",
            "run-all",
        ),
    )
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--official", action="store_true")
    args = parser.parse_args()
    if args.command == "run-all":
        report = run(args.workspace, include_official=args.official)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["classification"] == "L10-A" else 1
    args.workspace.mkdir(parents=True, exist_ok=True)
    (args.workspace / f"{args.command}.json").write_text(
        '{"status":"available","experiment":"L10"}\n'
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
