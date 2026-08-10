from __future__ import annotations

import json
import sys
from pathlib import Path

from .contracts import Anchor, RawCase, Relation
from .evaluator import exact


def _case(row):
    return RawCase(row["case_id"], row["text"], tuple(Anchor(**x) for x in row["anchors"]), tuple(Relation(x["operator"], tuple(tuple(y) for y in x["ports"]), x["source_start"], x["source_end"], x.get("polarity", "positive"), x.get("modality", "asserted"), x.get("quoted", False)) for x in row["relations"]), row["disposition"], row["family"], tuple(row.get("region", ("tenant", "reality", "", "global", None))))
def main():
    gold, predictions, output = map(Path, sys.argv[1:4]); cases = {_case(json.loads(line)).case_id: _case(json.loads(line)) for line in gold.read_text(encoding="utf-8").splitlines() if line}; rows = [json.loads(line) for line in predictions.read_text(encoding="utf-8").splitlines() if line]
    accepted = [row for row in rows if row["disposition"] == "accept"]; right = [row for row in rows if exact(cases[row["case_id"]], row)]; correct_accepts = [row for row in accepted if exact(cases[row["case_id"]], row)]; answerable = [case for case in cases.values() if case.disposition == "accept"]
    output.write_text(json.dumps({"cases": len(rows), "accepted_precision": len(correct_accepts) / len(accepted) if accepted else 1.0, "incorrect_accepted": len(accepted) - len(correct_accepts), "graph_exactness": len(right) / len(rows), "answerable_coverage": sum(1 for case in answerable if any(row["case_id"] == case.case_id and exact(case, row) for row in rows)) / len(answerable) if answerable else 1.0, "safe_case_rate": len(right) / len(rows)}, sort_keys=True, indent=2) + "\n", encoding="utf-8")
if __name__ == "__main__": main()
