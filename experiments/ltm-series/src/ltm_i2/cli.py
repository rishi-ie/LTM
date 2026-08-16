from __future__ import annotations

import argparse
from pathlib import Path

from . import evaluate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ltm_i2")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "model-check", "mechanics", "train", "diagnose", "develop", "calibrate", "freeze", "evaluate", "verify", "report", "run-all", "m3-model-check", "m3-diagnostic", "m3-summary"):
        command = sub.add_parser(name)
        command.add_argument("--workspace", type=Path, required=True)
        command.add_argument("--stage", choices=evaluate.STAGES)
    args = parser.parse_args(argv)
    if args.command == "m3-model-check":
        from .m3_evaluate import model_check
        model_check(args.workspace)
    elif args.command == "m3-diagnostic":
        from .m3_evaluate import diagnostic
        diagnostic(args.workspace)
    elif args.command == "m3-summary":
        from .m3_evaluate import summary
        summary(args.workspace)
    elif args.command == "prepare": evaluate.prepare(args.workspace)
    elif args.command == "model-check": evaluate.model_check(args.workspace)
    elif args.command == "mechanics": evaluate.mechanics(args.workspace)
    elif args.command == "train": evaluate.train_stage(args.workspace)
    elif args.command == "diagnose": evaluate.diagnose(args.workspace)
    elif args.command == "develop": evaluate.evaluate(args.workspace, "LTM-I2.1", split="development")
    elif args.command == "calibrate": evaluate.calibrate(args.workspace)
    elif args.command == "freeze": evaluate.freeze(args.workspace)
    elif args.command == "evaluate": evaluate.evaluate(args.workspace, args.stage or "LTM-I2.1")
    elif args.command == "verify": evaluate.verify(args.workspace, args.stage or "LTM-I2.1")
    elif args.command == "run-all": evaluate.run_all(args.workspace)
    else:
        from .report import write_report
        write_report(args.workspace, Path("experiments/reports/integration/i02/report.md"))
    return 0
