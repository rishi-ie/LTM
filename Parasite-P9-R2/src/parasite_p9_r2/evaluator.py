from __future__ import annotations

import json
import sys

from .corpus import build_capacity_cases
from .runner import evaluate_case


def main():
    payload = json.load(sys.stdin)
    rows = {case.case_id: case for case in build_capacity_cases()}
    out = [evaluate_case(rows[item["case_id"]]) for item in payload]
    json.dump(out, sys.stdout, sort_keys=True)

if __name__ == "__main__": main()
