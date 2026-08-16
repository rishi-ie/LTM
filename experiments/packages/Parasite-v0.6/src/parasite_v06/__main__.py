from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from .runtime import ParasiteRuntime


def _load(path: str) -> dict: return json.loads(Path(path).read_text())
def _emit(value: object) -> None: print(json.dumps(value, indent=2, sort_keys=True))


def _demo(state: Path) -> dict:
    root = {"tenant_id":"demo","reality_id":"demo","source_id":"root","source_text":"root","units":[
        {"tier":"root","kind":"config","payload":{"opcode":"primary_weight","value":1.0}},
        {"tier":"root","kind":"config","payload":{"opcode":"weight_weight","value":0.4}},
    ]}
    knowledge = {"tenant_id":"demo","reality_id":"demo","source_id":"knowledge","source_text":"knowledge","units":[
        {"tier":"primary","kind":"identity","payload":{"name":"Root Parasite"}},
        {"tier":"primary","kind":"fact","payload":{"key":"trusted"}},
        {"tier":"weight","kind":"fact","payload":{"key":"trusted"},"polarity":-1},
        {"tier":"secondary","kind":"context","session_id":"s1","payload":{"topic":"demo"}},
    ]}
    runtime=ParasiteRuntime(state); runtime.init(root); runtime.compile(knowledge); answer=runtime.ask({"tenant_id":"demo","reality_id":"demo","query_id":"demo-q","target":"trusted","session_id":"s1"})
    return {"answer":answer,"inspection":runtime.inspect(),"verification":runtime.verify()}


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(prog="python -m parasite_v06"); parser.add_argument("--state", default="parasite-v06-state.json")
    sub=parser.add_subparsers(dest="command", required=True)
    for name, flag in (("init","root"),("compile","input"),("ask","input")):
        item=sub.add_parser(name); item.add_argument(f"--{flag}", required=True)
    sub.add_parser("inspect"); item=sub.add_parser("explain"); item.add_argument("--query", required=True)
    item=sub.add_parser("clear-session"); item.add_argument("--session", required=True)
    item=sub.add_parser("activate-generation"); item.add_argument("--generation", required=True)
    sub.add_parser("verify"); sub.add_parser("demo"); args=parser.parse_args(argv); state=Path(args.state)
    if args.command == "demo": _emit(_demo(state)); return 0
    runtime=ParasiteRuntime(state)
    if args.command == "init": result=runtime.init(_load(args.root))
    elif args.command == "compile": result=runtime.compile(_load(args.input))
    elif args.command == "ask": result=runtime.ask(_load(args.input))
    elif args.command == "inspect": result=runtime.inspect()
    elif args.command == "explain": result=runtime.explain(args.query)
    elif args.command == "clear-session": result={"cleared":runtime.clear_session(args.session)}
    elif args.command == "activate-generation": runtime.activate_generation(args.generation); result={"activated":args.generation}
    else: result=runtime.verify()
    _emit(result); return 0


if __name__ == "__main__": raise SystemExit(main())
