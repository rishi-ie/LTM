from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiment import freeze, preflight, qualify


def _repository() -> Path:
    return Path(__file__).resolve().parents[5]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="moth-grq2")
    sub = parser.add_subparsers(dest="command", required=True)
    first = sub.add_parser("preflight")
    first.add_argument("--fixtures", required=True)
    first.add_argument("--artifact-dir", required=True)
    second = sub.add_parser("freeze")
    second.add_argument("--preflight-dir", required=True)
    second.add_argument("--artifact-dir", required=True)
    third = sub.add_parser("qualify")
    third.add_argument("--model", required=True)
    third.add_argument("--sealed-dir", required=True)
    third.add_argument("--panel", required=True)
    third.add_argument("--artifact-dir", required=True)
    args = parser.parse_args(argv)
    repository = _repository()
    if args.command == "preflight":
        report = preflight(repository, Path(args.fixtures), Path(args.artifact_dir))
    elif args.command == "freeze":
        report = freeze(repository, Path(args.preflight_dir), Path(args.artifact_dir))
    else:
        report = qualify(
            repository,
            Path(args.model).resolve(),
            Path(args.sealed_dir),
            Path(args.panel),
            Path(args.artifact_dir),
        )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("passed", True) else 2
