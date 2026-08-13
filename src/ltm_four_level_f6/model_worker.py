"""One-shot offline model worker so CPU model memory cannot accumulate."""

from __future__ import annotations

import argparse
import json

from .model import QwenBridge, default_snapshot


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--request", required=True); args = parser.parse_args(); request = json.loads(args.request); bridge = QwenBridge(default_snapshot())
    if request["operation"] == "classify": values, certificate = bridge.classify_many(tuple(request["clauses"])); result = {"values": values, "certificate": certificate}
    else: value, certificate = bridge.choose_template(tuple(request["permitted"]), request["summary"]); result = {"value": value, "certificate": certificate}
    print(json.dumps(result, sort_keys=True)); return 0


if __name__ == "__main__": raise SystemExit(main())
