from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parasite_g2_22")
    parser.add_argument("command", choices=("model-pin", "schema-check", "corpus-build", "prompt-check", "challenge-build", "document-build", "freeze", "evaluate", "controls", "verify", "report", "run-all", "pilot-run"))
    parser.add_argument("--workspace", type=Path, default=runner.PACKAGE / "var" / "g2-22-r2")
    parser.add_argument("--profile", choices=("4b", "8b"), default="4b")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--pilot-panel", type=Path, default=Path("/private/tmp/g222-r3-adjudicated.jsonl"))
    args = parser.parse_args(argv)
    model = args.model or args.workspace / "model" / f"qwen3-{args.profile}-4bit"
    actions = {"model-pin": lambda: runner.model_pin(args.workspace, model, profile=args.profile, revision=args.revision, offline=args.offline),
               "schema-check": lambda: runner.schema_check(args.workspace), "corpus-build": lambda: runner.corpus_build(args.workspace),
               "prompt-check": lambda: runner.prompt_check(args.workspace), "challenge-build": lambda: runner.challenge_build(args.workspace),
               "document-build": lambda: runner.document_build(args.workspace),
               "freeze": lambda: runner.freeze(args.workspace, model, profile=args.profile),
               "evaluate": lambda: runner.evaluate(args.workspace, model, profile=args.profile),
               "controls": lambda: runner.controls(args.workspace, model, profile=args.profile), "verify": lambda: runner.verify(args.workspace),
               "report": lambda: runner.report(args.workspace), "run-all": lambda: runner.run_all(args.workspace, model, profile=args.profile),
               "pilot-run": lambda: runner.pilot_run(args.workspace, model, args.pilot_panel, revision=args.revision or "cdbee75f17c01a7cc42f958dc650907174af0554")}
    print(json.dumps(actions[args.command](), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
