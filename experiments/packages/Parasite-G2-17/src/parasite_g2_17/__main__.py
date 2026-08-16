from __future__ import annotations

import argparse
import json
from pathlib import Path

from .runner import run


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("model-check", "corpus-build", "train", "calibrate", "challenge-build", "freeze", "evaluate", "controls", "verify", "report", "run-all"))
    parser.add_argument("--workspace", type=Path, default=Path("experiments/packages/Parasite-G2-17/var/g2-17-r1"))
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(args.command, args.workspace), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
