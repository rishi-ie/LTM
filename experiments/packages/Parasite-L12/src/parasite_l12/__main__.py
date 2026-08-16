from __future__ import annotations

import argparse
import json
from pathlib import Path

from parasite_g2_21.util import read_json

from .experiment import (
    ROOT,
    compiler_replay,
    controls,
    evaluate,
    fixtures_build,
    math_bridge,
    policy_replay,
    reference_replay,
    run_all,
    verify,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_l12")
    parser.add_argument("command", choices=("fixtures-build", "compiler-replay", "policy-replay", "reference-replay", "math-bridge", "controls", "evaluate", "verify", "report", "run-all"))
    parser.add_argument("--workspace", type=Path, default=ROOT / "experiments/packages/Parasite-L12/var/l12-r1")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if not args.offline: raise SystemExit("L12_OFFLINE_REQUIRED")
    actions = {"fixtures-build": fixtures_build, "compiler-replay": compiler_replay, "policy-replay": policy_replay, "reference-replay": reference_replay, "math-bridge": math_bridge, "controls": controls, "evaluate": evaluate, "verify": verify, "run-all": run_all}
    value = read_json(args.workspace / "report.json") if args.command == "report" else actions[args.command](args.workspace)
    print(json.dumps(value, indent=2, sort_keys=True, default=str))
    return 0 if value.get("classification") in {None, "L12-A", "L12-S"} else 1


if __name__ == "__main__": raise SystemExit(main())
