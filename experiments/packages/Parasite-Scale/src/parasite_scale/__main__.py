"""CLI for isolated S-series local scaling measurements."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .axes import get_axis
from .runner import build_all, build_axis, freeze_all, report_all, run_all, run_axis, verify_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_scale")
    parser.add_argument("command", choices=("build", "build-all", "freeze-all", "run", "run-all", "verify-all", "report-all"))
    parser.add_argument("--instance")
    parser.add_argument("--workspace", type=Path, default=Path("experiments/packages/Parasite-Scale/var"))
    parser.add_argument("--repetitions", type=int, default=7)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--parallel", type=int, default=1)
    parser.add_argument("--maximum-rss-gib", type=float, default=6.0)
    parser.add_argument("--maximum-seconds", type=int, default=3600)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if args.command in {"build", "run"} and not args.instance:
        parser.error("--instance is required")
    if args.command == "build":
        axis = get_axis(args.instance); build_axis(axis, args.workspace); output = {"built": axis.experiment_id}
    elif args.command == "build-all": output = {"built": build_all(args.workspace)}
    elif args.command == "freeze-all": output = {"frozen": freeze_all(args.workspace)}
    elif args.command == "run":
        axis = get_axis(args.instance); output = run_axis(axis, args.workspace, repetitions=args.repetitions, warmups=args.warmups)
    elif args.command == "run-all":
        output = run_all(args.workspace, repetitions=args.repetitions, warmups=args.warmups, parallel=args.parallel)
    elif args.command == "report-all": output = report_all(args.workspace)
    else: output = {"verified": verify_all(args.workspace)}
    print(json.dumps(output, indent=2, sort_keys=True)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
