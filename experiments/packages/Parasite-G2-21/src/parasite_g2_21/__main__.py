from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiment import (
    ROOT,
    calibrate,
    compile_locked,
    controls,
    corpus_build,
    field_replay,
    heads_train,
    model_check,
    run_all,
    verify,
)
from .util import read_json


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_g2_21")
    parser.add_argument("command", choices=("model-check", "corpus-build", "heads-train", "calibrate", "compile-locked", "field-replay", "controls", "verify", "report", "run-all"))
    parser.add_argument("--workspace", type=Path, default=ROOT / "experiments/packages/Parasite-G2-21/var/g2-21-r1")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if not args.offline: raise SystemExit("G221_OFFLINE_REQUIRED")
    actions = {"model-check": model_check, "corpus-build": corpus_build, "heads-train": heads_train, "calibrate": calibrate, "compile-locked": compile_locked, "field-replay": field_replay, "controls": controls, "verify": verify, "run-all": run_all}
    result = read_json(args.workspace / "report.json") if args.command == "report" else actions[args.command](args.workspace)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0 if result.get("classification") in {None, "G2.21-A", "G2.21-S"} else 1


if __name__ == "__main__": raise SystemExit(main())
