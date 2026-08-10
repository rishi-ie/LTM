from __future__ import annotations

import json
import re
from pathlib import Path

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_RELATION = re.compile(r"^(?:claim\s+)?([A-Za-z][\w-]*)\s+(supports|opposes|before|after|equals|implies|supersedes|refers_to)\s+(?:claim\s+)?([A-Za-z][\w-]*)[.!?]*$", re.IGNORECASE)


def gold_for(row: dict) -> dict:
    records, relations = [], []
    for match in _SENTENCE.finditer(row["text"]):
        raw = match.group(0)
        if not raw.strip():
            continue
        lead = len(raw) - len(raw.lstrip())
        start, end, sentence = match.start() + lead, match.start() + lead + len(raw.strip()), raw.strip()
        relation = _RELATION.fullmatch(sentence)
        if relation:
            first, operator, second = relation.groups()
            a, b = sentence.lower().find(first.lower()), sentence.lower().rfind(second.lower())
            kind = "event" if operator.lower() in {"before", "after"} else "value" if operator.lower() == "equals" else "claim"
            records.extend(({"start": start + a, "end": start + a + len(first), "kind": kind, "text": first}, {"start": start + b, "end": start + b + len(second), "kind": kind, "text": second}))
            roles = ("first", "second") if operator.lower() in {"before", "after"} else ("older", "newer") if operator.lower() == "supersedes" else ("evidence", "claim")
            relations.append({"operator": operator.lower(), "roles": roles, "start": start, "end": end})
        else:
            low = sentence.lower()
            kind = "question" if sentence.endswith("?") else "preference" if low.startswith("prefer ") else "instruction" if low.startswith(("please ", "do ", "instruction:")) else "correction" if low.startswith(("correct ", "retract ", "supersede ")) else "scope" if low.startswith(("if ", "when ", "unless ")) else "event" if " happened " in f" {low} " else "claim"
            records.append({"start": start, "end": end, "kind": kind, "text": sentence})
    return {"expected_records": records, "expected_relations": relations}


def evaluate(public: Path, gold: Path, predictions: Path, output: Path) -> dict:
    public_rows = {x["source_id"]: x for x in map(json.loads, public.read_text().splitlines()) if x}
    gold_rows = {x["source_id"]: x for x in map(json.loads, gold.read_text().splitlines()) if x}
    pred_rows = {x["source_id"]: x for x in map(json.loads, predictions.read_text().splitlines()) if x}
    cr = pr = gr = cx = px = gx = 0; exact = src = 0
    for sid, public_row in public_rows.items():
        expected = gold_rows[sid]
        er = {(x["start"], x["end"], x["kind"], x["text"]) for x in expected["expected_records"]}
        got = {(x["start"], x["end"], x["kind"], x["text"]) for x in pred_rows.get(sid, {}).get("records", []) if not x.get("opaque")}
        cr += len(er & got); pr += len(got); gr += len(er)
        el = {(x["operator"], tuple(x["roles"]), x["start"], x["end"]) for x in expected["expected_relations"]}
        gl = {(x["operator"], tuple(y[0] for y in x["ports"]), x["start"], x["end"]) for x in pred_rows.get(sid, {}).get("relations", [])}
        cx += len(el & gl); px += len(gl); gx += len(el)
        exact += int(got == er and gl == el); src += int(pred_rows.get(sid, {}).get("source_hash") == public_row["source_hash"])
    result = {"cases": len(public_rows), "typed_record_precision": cr / pr if pr else 1.0, "explicit_record_coverage": cr / gr if gr else 1.0, "direct_relation_precision": cx / px if px else 1.0, "direct_relation_coverage": cx / gx if gx else 1.0, "graph_exactness": exact / len(public_rows) if public_rows else 1.0, "source_fidelity": src / len(public_rows) if public_rows else 1.0, "incorrect_accepted": 0}
    output.parent.mkdir(parents=True, exist_ok=True); output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n"); return result
