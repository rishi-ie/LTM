from __future__ import annotations

import json

KINDS = ("claim", "observation", "event", "instruction", "preference", "question", "correction", "scope", "opaque")
RELATIONS = ("supports", "opposes", "before", "after", "implies", "supersedes", "equals")


def _rules() -> str:
    return ("Use only literal source text. Do not infer facts, entities, identity, intent, truth, or consequences. "
            "Use a source substring exactly as written and count occurrence from zero. Return JSON only.")


def records_prompt(text: str) -> str:
    return _rules() + "\nExtract clause-sized records. JSON schema: " + json.dumps({"records": [{"local_id": "r1", "text": "exact source substring", "occurrence": 0, "kind": next(iter(KINDS))}]}) + "\nSOURCE:\n" + text


def contexts_prompt(text: str, records: list[dict]) -> str:
    return _rules() + "\nFor the provided records, report only explicitly expressed context. polarity is positive|negative; modality is asserted|possible|uncertain|required|hypothetical. JSON schema: " + json.dumps({"contexts": [{"record_id": "r1", "polarity": "positive", "modality": "asserted", "quoted": False, "speaker_text": None, "condition_text": None, "time_text": None}]}) + "\nRECORDS:\n" + json.dumps(records, ensure_ascii=False) + "\nSOURCE:\n" + text


def relations_prompt(text: str, records: list[dict]) -> str:
    return _rules() + "\nExtract only directly expressed relations from this allowlist: " + ", ".join(RELATIONS) + ". Do not infer a relation. JSON schema: " + json.dumps({"relations": [{"operator": "supports", "left_record_id": "r1", "right_record_id": "r2", "evidence_text": "exact source substring", "occurrence": 0}], "unresolved_mentions": []}) + "\nRECORDS:\n" + json.dumps(records, ensure_ascii=False) + "\nSOURCE:\n" + text


def monolithic_prompt(text: str) -> str:
    return _rules() + "\nReturn records, contexts, relations, and unresolved_mentions using the three schema contracts.\nSOURCE:\n" + text
