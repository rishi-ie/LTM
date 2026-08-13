from __future__ import annotations

import argparse
import json

from .runner import run_capacity, run_long_chains


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=("capacity", "long-chain", "run-all")); args = parser.parse_args()
    output = run_capacity() if args.command == "capacity" else run_long_chains() if args.command == "long-chain" else {"capacity": run_capacity(), "long_chain": run_long_chains()}
    print(json.dumps(output, sort_keys=True))

if __name__ == "__main__": main()
