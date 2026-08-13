from __future__ import annotations

import argparse
import json
from pathlib import Path

from .runner import run_all
from .runtime import RealityRuntime


def _read(path: Path | None):
    if path is None:
        raise ValueError("INPUT_REQUIRED")
    return json.loads(path.read_text())


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("bootstrap", "compile-primary", "apply", "ask", "inspect", "explain", "clear-session", "activate-state", "verify", "run-all"))
    parser.add_argument("--workspace", type=Path, default=Path("workspaces/ltm-four-level-f4-r1"))
    parser.add_argument("--root", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--session")
    parser.add_argument("--reason")
    parser.add_argument("--query")
    parser.add_argument("--generation")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "run-all":
        result = run_all(args.workspace)
    else:
        runtime = RealityRuntime(args.workspace)
        if args.command == "bootstrap":
            result = runtime.bootstrap(_read(args.root))
        elif args.command == "compile-primary":
            result = runtime.compile_primary(_read(args.input))
        elif args.command == "apply":
            result = runtime.apply(_read(args.input))
        elif args.command == "ask":
            result = runtime.ask(_read(args.input))
        elif args.command == "inspect":
            result = runtime.inspect(args.session)
        elif args.command == "explain":
            result = runtime.explain(str(args.query))
        elif args.command == "clear-session":
            result = runtime.clear_session(str(args.session), str(args.reason))
        elif args.command == "activate-state":
            runtime.activate_state(str(args.generation))
            result = runtime.inspect()
        else:
            result = runtime.verify()
    print(json.dumps(result, sort_keys=True, indent=2, default=list))
    return 0 if result.get("passed", result.get("verified", True)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
