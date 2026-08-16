from __future__ import annotations

import argparse,json
from pathlib import Path

from .runtime import BootstrapRuntime


def _read(path): return json.loads(Path(path).read_text())


def main(argv=None):
    parser=argparse.ArgumentParser(); parser.add_argument("command",choices=("bootstrap","compile-primary","ask","inspect","activate-generation","verify","run-all","preflight")); parser.add_argument("--workspace",type=Path,default=Path("workspaces/ltm-four-level-f3-r1")); parser.add_argument("--root",type=Path); parser.add_argument("--input",type=Path); parser.add_argument("--generation"); parser.add_argument("--offline",action="store_true"); args=parser.parse_args(argv)
    if args.command in {"run-all","preflight"}:
        from .runner import run_all,run_scope
        from .cases import preflight
        result=run_all(args.workspace) if args.command=="run-all" else run_scope(args.workspace,"preflight",preflight())
    else:
        runtime=BootstrapRuntime(args.workspace)
        if args.command=="bootstrap": result=runtime.bootstrap(_read(args.root))
        elif args.command=="compile-primary": result=runtime.compile_primary(_read(args.input))
        elif args.command=="ask": result=runtime.ask(_read(args.input))
        elif args.command=="inspect": result=runtime.inspect()
        elif args.command=="verify": result=runtime.verify()
        else: runtime.activate_generation(args.generation); result=runtime.inspect()
    print(json.dumps(result,indent=2,sort_keys=True)); return 0 if result.get("passed",result.get("verified",True)) else 1


raise SystemExit(main())
