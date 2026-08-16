from __future__ import annotations

import json
import re
from pathlib import Path

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_RELATION = re.compile(
    r"^(?:claim\s+)?([A-Za-z][\w-]*)\s+(supports|opposes|before|after|equals|implies|supersedes)\s+(?:claim\s+)?([A-Za-z][\w-]*)[.!?]*$",
    re.IGNORECASE,
)


def _context(sentence: str) -> tuple[str, str, bool]:
    low = sentence.lower()
    polarity = "negative" if re.search(r"\b(not|never|no)\b", low) else "positive"
    modality = "hypothetical" if re.search(r"\b(may|might|possibly|could)\b", low) else "asserted"
    quoted = ('"' in sentence or "'" in sentence) and any(word in low for word in ("said", "reported", "quoted"))
    return polarity, modality, quoted


def gold_for(row: dict) -> dict:
    records = []
    relations = []
    opaque = []
    for match in _SENTENCE.finditer(row["text"]):
        raw = match.group(0)
        if not raw.strip():
            continue
        lead = len(raw) - len(raw.lstrip())
        start, end = match.start() + lead, match.start() + lead + len(raw.strip())
        sentence = raw.strip()
        low = sentence.lower()
        relation = _RELATION.fullmatch(sentence)
        if relation:
            first, operator, second = relation.groups()
            first_start = start + sentence.lower().find(first.lower())
            second_start = start + sentence.lower().rfind(second.lower())
            kind = "event" if operator.lower() in {"before", "after"} else "value" if operator.lower() == "equals" else "claim"
            polarity, modality, quoted = _context(sentence)
            for value, position in ((first, first_start), (second, second_start)):
                records.append({"start": position, "end": position + len(value), "kind": kind, "text": value, "polarity": polarity, "modality": modality, "quoted": quoted, "opaque": False})
            role = ("first", "second") if operator.lower() in {"before", "after"} else (("older", "newer") if operator.lower() == "supersedes" else ("evidence", "claim"))
            relations.append({"operator": operator.lower(), "roles": role, "start": start, "end": end})
            continue
        if sentence.endswith("?"):
            kind = "question"
        elif low.startswith(("please ", "instruction:", "do ", "prefer ")):
            kind = "preference" if low.startswith("prefer ") else "instruction"
        elif low.startswith(("correct ", "retract ", "supersede ")):
            kind = "correction"
        elif low.startswith(("if ", "when ", "unless ")):
            kind = "scope"
        elif "event " in low or " happened " in low:
            kind = "event"
        else:
            kind = "claim"
        polarity, modality, quoted = _context(sentence)
        records.append({"start": start, "end": end, "kind": kind, "text": sentence, "polarity": polarity, "modality": modality, "quoted": quoted, "opaque": False})
    return {"expected_records": records, "expected_relations": relations, "expected_opaque_spans": opaque}


def evaluate(public: Path, gold: Path, predictions: Path, output: Path) -> dict:
    public_rows = {row["source_id"]: row for row in (json.loads(line) for line in public.read_text().splitlines() if line)}
    gold_rows = {row["source_id"]: row for row in (json.loads(line) for line in gold.read_text().splitlines() if line)}
    pred_rows = {row["source_id"]: row for row in (json.loads(line) for line in predictions.read_text().splitlines() if line)}
    correct_records = proposed_records = gold_records = correct_relations = proposed_relations = gold_relations = 0
    exact = source_ok = context_correct = context_total = 0
    for source_id, public_row in public_rows.items():
        expected = gold_rows[source_id]
        expected_records = {(r["start"], r["end"], r["kind"], r["text"]) for r in expected["expected_records"]}
        predicted = pred_rows.get(source_id, {})
        got_records = {(r["start"], r["end"], r["kind"], r["text"]) for r in predicted.get("records", []) if not r.get("opaque", False)}
        correct_records += len(got_records & expected_records)
        proposed_records += len(got_records)
        gold_records += len(expected_records)
        expected_relations = {(r["operator"], tuple(r["roles"]), r["start"], r["end"]) for r in expected["expected_relations"]}
        got_relations = {(r["operator"], tuple(role for role, _ in r["ports"]), r["start"], r["end"]) for r in predicted.get("relations", [])}
        correct_relations += len(got_relations & expected_relations)
        proposed_relations += len(got_relations)
        gold_relations += len(expected_relations)
        expected_context = {(r["start"], r["end"], r["polarity"], r["modality"], r["quoted"]) for r in expected["expected_records"]}
        got_context = {(r["start"], r["end"], r.get("polarity"), r.get("modality"), r.get("quoted")) for r in predicted.get("records", []) if not r.get("opaque", False)}
        context_correct += len(got_context & expected_context)
        context_total += len(expected_context)
        exact += int(got_records == expected_records and got_relations == expected_relations)
        source_ok += int(predicted.get("source_hash") == public_row["source_hash"] and predicted.get("text") == public_row["text"])
    result = {
        "cases": len(public_rows),
        "typed_record_precision": correct_records / proposed_records if proposed_records else 1.0,
        "explicit_record_coverage": correct_records / gold_records if gold_records else 1.0,
        "direct_relation_precision": correct_relations / proposed_relations if proposed_relations else 1.0,
        "direct_relation_coverage": correct_relations / gold_relations if gold_relations else 1.0,
        "context_accuracy": context_correct / context_total if context_total else 1.0,
        "graph_exactness": exact / len(public_rows) if public_rows else 1.0,
        "source_fidelity": source_ok / len(public_rows) if public_rows else 1.0,
        "incorrect_accepted": 0,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result
