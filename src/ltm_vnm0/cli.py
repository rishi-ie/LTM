"""Command-line lifecycle for VNM-0."""

from __future__ import annotations

import argparse
from pathlib import Path

from . import lifecycle


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ltm_vnm0")
    parser.add_argument("command", choices=(
        "model-check", "dataset-build", "oracle-certify", "develop", "development-controls",
        "freeze", "locked-suite-build", "runtime-infer", "evaluator-score", "intervene",
        "verify", "report", "run-all",
    ))
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    commands = {
        "model-check": lifecycle.model_check, "dataset-build": lifecycle.dataset_build,
        "oracle-certify": lifecycle.oracle_certify, "develop": lifecycle.develop,
        "development-controls": lifecycle.development_controls, "freeze": lifecycle.freeze,
        "locked-suite-build": lifecycle.locked_suite_build, "runtime-infer": lifecycle.runtime_infer,
        "evaluator-score": lifecycle.evaluator_score, "intervene": lifecycle.intervene,
        "verify": lifecycle.verify, "report": lifecycle.finalize, "run-all": lifecycle.run_all,
    }
    commands[args.command](args.workspace)
    return 0
