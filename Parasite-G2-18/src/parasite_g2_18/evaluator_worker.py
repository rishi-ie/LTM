from __future__ import annotations

import argparse
from pathlib import Path

from .evaluator import evaluate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("public", type=Path)
    parser.add_argument("gold", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evaluate(args.public, args.gold, args.predictions, args.output)


if __name__ == "__main__":
    main()
