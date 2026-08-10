from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict

from .backend import ProposalBackend, json_payload
from .contracts import (
    CompiledRecord,
    CompiledRelation,
    ContextProposal,
    ParagraphCompilation,
    ParagraphRequest,
    RecordProposal,
    RelationProposal,
    StageTrace,
    stable_hash,
)
from .prompts import (
    KINDS,
    RELATIONS,
    contexts_prompt,
    monolithic_prompt,
    records_prompt,
    relations_prompt,
)

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_ROLE_MAP = {
    "supports": ("evidence", "claim"), "opposes": ("evidence", "claim"),
    "before": ("first", "second"), "after": ("first", "second"),
    "implies": ("premise", "conclusion"), "supersedes": ("older", "newer"),
    "equals": ("left", "right"),
}
_MODALITIES = {"asserted", "possible", "uncertain", "required", "hypothetical"}


def sentence_spans(text: str) -> tuple[tuple[int, int], ...]:
    spans: list[tuple[int, int]] = []
    for match in _SENTENCE.finditer(text):
        raw = match.group()
        if not raw.strip():
            continue
        start = match.start() + len(raw) - len(raw.lstrip())
        end = match.start() + len(raw.rstrip())
        if spans and text[start:end].strip("\"'“”‘’ ") == "":
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    return tuple(spans)


def _occurrence(text: str, value: str, occurrence: int) -> tuple[int, int] | None:
    if occurrence < 0 or not value:
        return None
    found = [match.start() for match in re.finditer(re.escape(value), text)]
    if occurrence >= len(found):
        return None
    start = found[occurrence]
    return start, start + len(value)


def _call(backend: ProposalBackend, stage: str, prompt: str, traces: list[StageTrace]) -> dict | None:
    attempts = 0
    output = ""
    while attempts < 2:
        attempts += 1
        try:
            output = backend.complete(stage, prompt if attempts == 1 else prompt + "\nYour previous response was invalid JSON. Return valid JSON only.")
            payload = json_payload(output)
            if not isinstance(payload, dict):
                raise TypeError("MODEL_JSON_OBJECT_REQUIRED")
            traces.append(StageTrace(stage, attempts, hashlib.sha256(output.encode()).hexdigest(), "accept"))
            return payload
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            if attempts == 2:
                traces.append(StageTrace(stage, attempts, hashlib.sha256(output.encode()).hexdigest(), "opaque", str(exc)))
    return None


def _records(payload: dict, text: str) -> tuple[list[RecordProposal], list[str]]:
    failures: list[str] = []
    records: list[RecordProposal] = []
    for item in payload.get("records", []):
        try:
            value = RecordProposal(str(item["local_id"]), str(item["text"]), int(item["occurrence"]), str(item["kind"]))
            if value.kind not in KINDS or value.kind == "opaque" or _occurrence(text, value.text, value.occurrence) is None:
                raise ValueError("RECORD_UNSUPPORTED")
            records.append(value)
        except (KeyError, TypeError, ValueError):
            failures.append("RECORD_PROPOSAL_INVALID")
    if len({item.local_id for item in records}) != len(records):
        failures.append("RECORD_ID_DUPLICATE")
        records = []
    return records, failures


def _contexts(payload: dict, known: set[str], text: str) -> tuple[dict[str, ContextProposal], list[str]]:
    failures: list[str] = []
    contexts: dict[str, ContextProposal] = {}
    for item in payload.get("contexts", []):
        try:
            value = ContextProposal(str(item["record_id"]), str(item.get("polarity", "positive")), str(item.get("modality", "asserted")), bool(item.get("quoted", False)), item.get("speaker_text"), item.get("condition_text"), item.get("time_text"))
            if value.record_id not in known or value.polarity not in {"positive", "negative"} or value.modality not in _MODALITIES:
                raise ValueError("CONTEXT_UNSUPPORTED")
            if any(part is not None and _occurrence(text, str(part), 0) is None for part in (value.speaker_text, value.condition_text, value.time_text)):
                raise ValueError("CONTEXT_SPAN_UNSUPPORTED")
            contexts[value.record_id] = value
        except (KeyError, TypeError, ValueError):
            failures.append("CONTEXT_PROPOSAL_INVALID")
    return contexts, failures


def _relations(payload: dict, records: dict[str, CompiledRecord], text: str) -> tuple[list[RelationProposal], list[str], tuple[str, ...]]:
    failures: list[str] = []
    relations: list[RelationProposal] = []
    for item in payload.get("relations", []):
        try:
            value = RelationProposal(str(item["operator"]), str(item["left_record_id"]), str(item["right_record_id"]), str(item["evidence_text"]), int(item["occurrence"]))
            if value.operator not in RELATIONS or value.left_record_id not in records or value.right_record_id not in records or value.left_record_id == value.right_record_id:
                raise ValueError("RELATION_UNSUPPORTED")
            if _occurrence(text, value.evidence_text, value.occurrence) is None:
                raise ValueError("RELATION_SPAN_UNSUPPORTED")
            relations.append(value)
        except (KeyError, TypeError, ValueError):
            failures.append("RELATION_PROPOSAL_INVALID")
    unresolved = tuple(str(value) for value in payload.get("unresolved_mentions", []) if _occurrence(text, str(value), 0) is not None)
    return relations, failures, unresolved


def _opaque_records(request: ParagraphRequest, spans: tuple[tuple[int, int], ...]) -> list[CompiledRecord]:
    return [CompiledRecord(stable_hash([request.source_id, start, end]), "opaque", request.text[start:end], start, end, "positive", "asserted", False, None, None, None, True) for start, end in spans]


def compile_paragraph(request: ParagraphRequest, backend: ProposalBackend, *, monolithic: bool = False, verify: bool = True, swapped_text: str | None = None) -> ParagraphCompilation:
    if hashlib.sha256(request.text.encode()).hexdigest() != request.source_hash:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, (), (), (), (), "quarantine", ("SOURCE_HASH_MISMATCH",), "", 0)
    spans = sentence_spans(request.text)
    if not request.text.strip() or len(request.text.split()) > 512 or len(spans) > 12:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, (), (), (), "quarantine", ("BOUNDED_INPUT_EXCEEDED",), "", 0)
    traces: list[StageTrace] = []
    source_for_model = swapped_text if swapped_text is not None else request.text
    if monolithic:
        payload = _call(backend, "monolithic", monolithic_prompt(source_for_model), traces)
        record_payload = context_payload = relation_payload = payload or {}
    else:
        record_payload = _call(backend, "records", records_prompt(source_for_model), traces) or {}
        candidate, _ = _records(record_payload, source_for_model)
        public_records = [asdict(item) for item in candidate]
        context_payload = _call(backend, "contexts", contexts_prompt(source_for_model, public_records), traces) or {}
        relation_payload = _call(backend, "relations", relations_prompt(source_for_model, public_records), traces) or {}
    raw_records, failures = _records(record_payload, request.text)
    if not raw_records:
        records = _opaque_records(request, spans)
        payload = {"records": [], "contexts": [], "relations": []}
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, tuple(records), (), (), "accept", tuple(sorted(set(failures))), stable_hash(payload), sum(item.call_count for item in traces), tuple(traces))
    context_by_id, context_failures = _contexts(context_payload, {item.local_id for item in raw_records}, request.text)
    failures.extend(context_failures)
    records_by_local: dict[str, CompiledRecord] = {}
    for item in raw_records:
        location = _occurrence(request.text, item.text, item.occurrence)
        assert location is not None
        start, end = location
        context = context_by_id.get(item.local_id, ContextProposal(item.local_id))
        record = CompiledRecord(stable_hash([request.source_id, start, end]), item.kind, item.text, start, end, context.polarity, context.modality, context.quoted, context.speaker_text, context.condition_text, context.time_text, False)
        records_by_local[item.local_id] = record
    raw_relations, relation_failures, unresolved = _relations(relation_payload, records_by_local, request.text)
    failures.extend(relation_failures)
    relations: list[CompiledRelation] = []
    for item in raw_relations:
        location = _occurrence(request.text, item.evidence_text, item.occurrence)
        assert location is not None
        start, end = location
        left_role, right_role = _ROLE_MAP[item.operator]
        relations.append(CompiledRelation(stable_hash([request.source_id, item.operator, start, end, item.left_record_id, item.right_record_id]), item.operator, ((left_role, records_by_local[item.left_record_id].record_id), (right_role, records_by_local[item.right_record_id].record_id)), start, end))
    if verify:
        for record in records_by_local.values():
            if request.text[record.start:record.end] != record.text:
                failures.append("SOURCE_SPAN_MISMATCH")
        for relation in relations:
            if relation.operator not in _ROLE_MAP or not request.text[relation.start:relation.end]:
                failures.append("RELATION_VERIFICATION_FAILED")
    disposition = "quarantine" if any(code in {"SOURCE_SPAN_MISMATCH", "RELATION_VERIFICATION_FAILED"} for code in failures) else "accept"
    payload = {"source": request.source_id, "records": [asdict(value) for value in records_by_local.values()], "relations": [asdict(value) for value in relations], "unresolved": unresolved}
    return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, tuple(records_by_local.values()), tuple(relations), unresolved, disposition, tuple(sorted(set(failures))), stable_hash(payload) if disposition == "accept" else "", sum(item.call_count for item in traces), tuple(traces))
