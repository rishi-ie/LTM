from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_g2_22")
    parser.add_argument("command", choices=("model-pin", "corpus-build", "prompt-check", "challenge-build", "freeze", "evaluate", "controls", "verify", "report", "run-all"))
    parser.add_argument("--workspace", type=Path, default=runner.PACKAGE / "var" / "g2-22-r1")
    parser.add_argument("--model", type=Path, default=runner.PACKAGE / "var" / "g2-22-r1" / "model" / "qwen3-4b-4bit")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    actions = {"model-pin": lambda: runner.model_pin(args.workspace, args.model, offline=args.offline), "corpus-build": lambda: runner.corpus_build(args.workspace),
               "prompt-check": lambda: runner.prompt_check(args.workspace), "challenge-build": lambda: runner.challenge_build(args.workspace),
               "freeze": lambda: runner.model_pin(args.workspace, args.model, offline=True), "evaluate": lambda: runner.evaluate(args.workspace, args.model),
               "controls": lambda: runner.controls(args.workspace), "verify": lambda: runner.verify(args.workspace),
               "report": lambda: runner.report(args.workspace), "run-all": lambda: runner.run_all(args.workspace, args.model)}
    print(json.dumps(actions[args.command](), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
