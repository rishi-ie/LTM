from __future__ import annotations

import json

KINDS = ("claim", "observation", "event", "instruction", "preference", "question", "correction", "scope", "opaque")
RELATIONS = ("supports", "opposes", "before", "after", "implies", "supersedes", "equals")

DOCUMENT_KINDS = (
    "fact", "claim", "observation", "event", "rule", "instruction",
    "preference", "question", "correction", "scope", "opaque",
)
DOCUMENT_RELATIONS = (
    "supports", "opposes", "before", "after", "implies", "conjoins",
    "requires", "excludes", "equals", "supersedes",
)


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


def document_records_prompt(clauses: list[dict]) -> str:
    schema = {
        "records": [{
            "clause_id": "provided clause id",
            "kind": "claim",
            "polarity": "positive",
            "modality": "asserted",
            "quoted": False,
            "speaker_clause_id": None,
            "condition_clause_ids": [],
            "time_clause_ids": [],
            "confidence": 1.0,
        }],
        "unresolved_mentions": [],
    }
    example = {
        "clauses": [
            {"clause_id": "c-alpha", "text": "The beacon may flash tonight;"},
            {"clause_id": "c-beta", "text": "the operator records the result."},
        ],
        "records": [
            {"clause_id": "c-alpha", "kind": "event", "polarity": "positive", "modality": "possible", "quoted": False, "speaker_clause_id": None, "condition_clause_ids": [], "time_clause_ids": ["c-alpha"], "confidence": 1.0},
            {"clause_id": "c-beta", "kind": "event", "polarity": "positive", "modality": "asserted", "quoted": False, "speaker_clause_id": None, "condition_clause_ids": [], "time_clause_ids": [], "confidence": 1.0},
        ],
    }
    return (
        "Return exactly one record for every supplied clause ID, in supplied order; never omit or repeat an ID. "
        "Never copy, rewrite, merge, or invent text. Use kind from " + ", ".join(DOCUMENT_KINDS) + ". "
        "Use opaque only when no supported kind applies. Attach context only to the clause it explicitly modifies. "
        "Use the record's own ID when its own text contains the time or condition. A different clause may be a "
        "time/condition attachment only when it is a pure scope phrase, never an independent fact, claim, or event. "
        "Speaker attachment requires explicit said/reported/stated wording. Do not borrow context from a nearby clause. "
        "Generic example: " + json.dumps(example) + ". Return JSON only matching: " + json.dumps(schema) +
        "\nCLAUSES:\n" + json.dumps(clauses, ensure_ascii=False)
    )


def document_relations_prompt(clauses: list[dict], records: list[dict]) -> str:
    schema = {
        "relations": [{
            "operator": "supports",
            "left_clause_id": "provided clause id",
            "right_clause_id": "provided clause id",
            "evidence_clause_ids": ["provided clause id"],
            "confidence": 1.0,
        }]
    }
    roles = (
        "Role order is strict: before=earlier->later; after=later->earlier; "
        "supports=evidence->claim; opposes=evidence->claim; implies=premise->conclusion; "
        "supersedes=older->newer."
    )
    return (
        "Select only directly stated relations whose two endpoint records and evidence clause are supplied. "
        "Do not infer temporal, causal, identity, or support relations. " + roles + " Use operator from " +
        ", ".join(DOCUMENT_RELATIONS) + ". Return an empty relations list when either endpoint is not explicit. "
        "Return JSON only matching: " +
        json.dumps(schema) + "\nCLAUSES:\n" + json.dumps(clauses, ensure_ascii=False) +
        "\nACCEPTED RECORDS:\n" + json.dumps(records, ensure_ascii=False)
    )


def request_prompt(clauses: list[dict]) -> str:
    schema = {
        "question_clause_ids": [],
        "request_assumption_clause_ids": [],
        "explicit_scope_and_time": {},
        "route_terms": [],
        "policy_source": None,
    }
    return (
        "Compile a request, not a fact. Select only supplied clause IDs and literal source terms. "
        "Do not answer, invent assumptions, create field operations, or rewrite policy text. "
        "Return JSON only matching: " + json.dumps(schema) + "\nCLAUSES:\n" +
        json.dumps(clauses, ensure_ascii=False)
    )
