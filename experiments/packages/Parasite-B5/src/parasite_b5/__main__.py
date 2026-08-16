from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_b5")
    parser.add_argument("command", choices=("authorize", "fixture-build", "corpus-build", "core-evaluate", "e2e-evaluate", "controls", "verify", "report", "run-all"))
    parser.add_argument("--workspace", type=Path, default=runner.PACKAGE / "var" / "b5-r2")
    parser.add_argument("--g2-report", type=Path, default=runner.ROOT / "experiments/packages/Parasite-G2-22" / "var" / "g2-22-r2" / "report.json")
    args = parser.parse_args(argv)
    if args.command == "run-all":
        value = runner.run_all(args.workspace, args.g2_report)
    else:
        actions = {
            "authorize": lambda: runner.authorize(args.workspace, args.g2_report),
            "fixture-build": lambda: runner.fixture_build(args.workspace),
            "corpus-build": lambda: runner.corpus_build(args.workspace),
            "core-evaluate": lambda: runner.core_evaluate(args.workspace),
            "e2e-evaluate": lambda: runner.e2e_evaluate(args.workspace),
            "controls": lambda: runner.controls(args.workspace),
            "verify": lambda: runner.verify(args.workspace),
            "report": lambda: runner.report(args.workspace),
        }
        value = actions[args.command]()
    print(json.dumps(value, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
