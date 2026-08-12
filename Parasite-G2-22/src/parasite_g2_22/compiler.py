from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, replace

from .backend import ProposalBackend, json_payload
from .contracts import (
    ClauseOccurrence,
    CompiledRecord,
    CompiledRelation,
    ContextProposal,
    DirectRelationDecision,
    DocumentCompilation,
    DocumentWindow,
    ParagraphCompilation,
    ParagraphRequest,
    RecordDecision,
    RecordProposal,
    RelationProposal,
    RequestCompilation,
    SourceEnvelope,
    StageTrace,
    VerifierDecision,
    stable_hash,
)
from .prompts import (
    DOCUMENT_KINDS,
    DOCUMENT_RELATIONS,
    KINDS,
    RELATIONS,
    contexts_prompt,
    document_records_prompt,
    document_relations_prompt,
    monolithic_prompt,
    records_prompt,
    relations_prompt,
    request_prompt,
)

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_ROLE_MAP = {
    "supports": ("evidence", "claim"), "opposes": ("evidence", "claim"),
    "before": ("first", "second"), "after": ("first", "second"),
    "implies": ("premise", "conclusion"), "supersedes": ("older", "newer"),
    "equals": ("left", "right"),
    "requires": ("dependent", "prerequisite"),
    "excludes": ("left", "right"),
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


_CLAUSE_BREAK = re.compile(r"(?<=[;])|\n+")
_WORDPIECE_APPROX = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_RELATION_CUES = {
    "supports": ("support", "evidence", "confirm", "demonstrat", "show"),
    "opposes": ("oppose", "contradict", "refut", "against"),
    "before": ("before", "earlier", "preced"),
    "after": ("after", "later", "follow"),
    "implies": ("imply", "therefore", "if", "then"),
    "conjoins": ("both", "together", " and "),
    "requires": ("require", "must", "depend"),
    "excludes": ("exclude", "cannot", "not both", "incompatible"),
    "equals": ("equal", "same as", "identical"),
    "supersedes": ("supersed", "replace", "correct", "updated"),
}
_NEGATION_CUES = re.compile(r"\b(no|not|never|neither|nor|without|cannot|can't|didn't|doesn't|isn't|wasn't|weren't)\b", re.IGNORECASE)
_MODALITY_CUES = {
    "possible": re.compile(r"\b(may|might|can|could|possible|possibly)\b", re.IGNORECASE),
    "uncertain": re.compile(r"\b(uncertain|unclear|unknown|perhaps|probably|likely|unlikely)\b", re.IGNORECASE),
    "required": re.compile(r"\b(must|required|shall|need(?:s|ed)? to|have to)\b", re.IGNORECASE),
    "hypothetical": re.compile(r"\b(if|unless|suppose|assuming|hypothetical)\b", re.IGNORECASE),
}
_CONDITION_CUE = re.compile(r"\b(if|unless|when|provided|assuming|subject to)\b", re.IGNORECASE)
_TIME_CUE = re.compile(r"\b(before|after|during|until|since|today|tomorrow|yesterday|currently|previously|later|earlier|\d{4}|\d{1,2}:\d{2})\b", re.IGNORECASE)
_CLAIMLIKE = {"fact", "claim", "observation"}
_SPEAKER_CUE = re.compile(r"\b(said|reported|stated|wrote|according)\b", re.IGNORECASE)
_AMBIGUOUS_CORRECTION = re.compile(r"\b(earlier|previous|prior|it|that|this)\b", re.IGNORECASE)
_ANCHOR_STOP = {"the", "and", "that", "this", "was", "were", "are", "has", "had", "claim", "report", "event", "record"}


def _verifier_decision(element_type: str, element_id: str, reason: str, proposal: object) -> VerifierDecision:
    value = asdict(proposal) if hasattr(proposal, "__dataclass_fields__") else proposal
    return VerifierDecision(element_type, element_id, "removed", reason, stable_hash(value))


def _sanitize_context(
    row: RecordDecision,
    decisions: dict[str, RecordDecision],
    clause_by_id: dict[str, ClauseOccurrence],
    audit: list[VerifierDecision],
) -> RecordDecision:
    source = clause_by_id[row.clause_id].exact_text
    if row.polarity == "negative" and _NEGATION_CUES.search(source) is None:
        audit.append(_verifier_decision("polarity", row.clause_id, "NEGATION_CUE_MISSING", row))
        row = replace(row, polarity="positive")
    if row.modality != "asserted" and _MODALITY_CUES[row.modality].search(source) is None:
        audit.append(_verifier_decision("modality", row.clause_id, "MODALITY_CUE_MISSING", row))
        row = replace(row, modality="asserted")
    if row.quoted and not any(mark in source for mark in ('"', "'", "“", "”", "‘", "’")):
        audit.append(_verifier_decision("quotation", row.clause_id, "QUOTATION_MARK_MISSING", row))
        row = replace(row, quoted=False)
    if row.speaker_clause_id is not None:
        speaker = clause_by_id[row.speaker_clause_id]
        target = clause_by_id[row.clause_id]
        supported = speaker.sentence_index == target.sentence_index and _SPEAKER_CUE.search(speaker.exact_text) is not None
        if not supported:
            audit.append(_verifier_decision("speaker", row.clause_id, "SPEAKER_ATTRIBUTION_UNSUPPORTED", row))
            row = replace(row, speaker_clause_id=None)

    def valid_scope(value: str, cue: re.Pattern[str]) -> bool:
        target = clause_by_id[row.clause_id]
        context = clause_by_id[value]
        if value == row.clause_id:
            return cue.search(target.exact_text) is not None
        return (
            decisions.get(value, RecordDecision(value, "opaque")).kind == "scope"
            and target.sentence_index == context.sentence_index
            and cue.search(context.exact_text) is not None
        )

    conditions = tuple(value for value in row.condition_clause_ids if valid_scope(value, _CONDITION_CUE))
    if conditions != row.condition_clause_ids:
        audit.append(_verifier_decision("condition", row.clause_id, "CONDITION_ATTACHMENT_UNSUPPORTED", row))
        row = replace(row, condition_clause_ids=conditions)
    times = tuple(value for value in row.time_clause_ids if valid_scope(value, _TIME_CUE))
    if times != row.time_clause_ids:
        audit.append(_verifier_decision("time", row.clause_id, "TIME_ATTACHMENT_UNSUPPORTED", row))
        row = replace(row, time_clause_ids=times)
    return row


def _context_supported(row: RecordDecision, clause_by_id: dict[str, ClauseOccurrence]) -> bool:
    return _sanitize_context(row, {row.clause_id: row}, clause_by_id, []) == row


def _relation_kinds_supported(row: DirectRelationDecision, decisions: dict[str, RecordDecision]) -> bool:
    left = decisions.get(row.left_clause_id, RecordDecision(row.left_clause_id, "opaque")).kind
    right = decisions.get(row.right_clause_id, RecordDecision(row.right_clause_id, "opaque")).kind
    if row.operator in {"before", "after"}:
        return left == right == "event"
    if row.operator == "equals":
        return left in _CLAIMLIKE and right in _CLAIMLIKE
    if row.operator == "conjoins":
        return right in _CLAIMLIKE and all(decisions.get(value, RecordDecision(value, "opaque")).kind in _CLAIMLIKE for value in row.evidence_clause_ids if value != row.right_clause_id)
    return left in _CLAIMLIKE and right in _CLAIMLIKE


def _relation_direction_supported(row: DirectRelationDecision, clause_by_id: dict[str, ClauseOccurrence]) -> bool:
    if row.operator not in {"before", "after", "supports", "opposes", "implies", "supersedes"}:
        return True
    evidence = " ".join(clause_by_id[value].exact_text.casefold() for value in row.evidence_clause_ids)
    left_words = set(re.findall(r"[a-z0-9]+", clause_by_id[row.left_clause_id].exact_text.casefold())) - _ANCHOR_STOP
    right_words = set(re.findall(r"[a-z0-9]+", clause_by_id[row.right_clause_id].exact_text.casefold())) - _ANCHOR_STOP
    left_only, right_only = left_words - right_words, right_words - left_words
    cue_positions = [evidence.find(cue) for cue in _RELATION_CUES[row.operator] if evidence.find(cue) >= 0]
    left_positions = [evidence.find(word) for word in left_only if evidence.find(word) >= 0]
    right_positions = [evidence.find(word) for word in right_only if evidence.find(word) >= 0]
    return bool(cue_positions and left_positions and right_positions and min(left_positions) < min(cue_positions) < min(right_positions))


def clause_occurrences(envelope: SourceEnvelope) -> tuple[ClauseOccurrence, ...]:
    """Create stable source-owned clauses; model output can only label these IDs."""
    text = envelope.text
    paragraphs: list[tuple[int, int, int]] = []
    start = 0
    paragraph_index = 0
    for match in re.finditer(r"\n\s*\n", text):
        if text[start:match.start()].strip():
            paragraphs.append((paragraph_index, start, match.start()))
            paragraph_index += 1
        start = match.end()
    if text[start:].strip():
        paragraphs.append((paragraph_index, start, len(text)))

    rows: list[ClauseOccurrence] = []
    sentence_index = 0
    for paragraph, paragraph_start, paragraph_end in paragraphs:
        part = text[paragraph_start:paragraph_end]
        for sentence in sentence_spans(part):
            sentence_start = paragraph_start + sentence[0]
            sentence_end = paragraph_start + sentence[1]
            value = text[sentence_start:sentence_end]
            local_start = 0
            pieces = list(_CLAUSE_BREAK.finditer(value))
            boundaries = [item.end() for item in pieces] + [len(value)]
            for local_end in boundaries:
                raw = value[local_start:local_end]
                left = len(raw) - len(raw.lstrip())
                right = len(raw.rstrip())
                char_start = sentence_start + local_start + left
                char_end = sentence_start + local_start + right
                local_start = local_end
                if char_start >= char_end:
                    continue
                exact = text[char_start:char_end]
                byte_start = len(text[:char_start].encode("utf-8"))
                byte_end = byte_start + len(exact.encode("utf-8"))
                clause_id = stable_hash([envelope.source_sha256, byte_start, byte_end])
                rows.append(ClauseOccurrence(
                    clause_id, envelope.source_id, paragraph, sentence_index,
                    byte_start, byte_end, char_start, char_end, exact,
                ))
            sentence_index += 1
    return tuple(rows)


def _token_count(backend: ProposalBackend, text: str) -> int:
    counter = getattr(backend, "count_tokens", None)
    if callable(counter):
        return int(counter(text))
    # ponytail: conservative test-backend estimate; authoritative MLX uses its tokenizer.
    return len(_WORDPIECE_APPROX.findall(text))


def document_windows(
    envelope: SourceEnvelope,
    clauses: tuple[ClauseOccurrence, ...],
    backend: ProposalBackend,
    *,
    maximum_wordpieces: int = 2048,
    maximum_clauses: int = 48,
    overlap: int = 2,
) -> tuple[DocumentWindow, ...]:
    if maximum_wordpieces < 1 or maximum_clauses < 1 or not 0 <= overlap < maximum_clauses:
        raise ValueError("DOCUMENT_WINDOW_CONFIG_INVALID")
    windows: list[DocumentWindow] = []
    position = 0
    while position < len(clauses):
        stop = position
        count = 0
        while stop < len(clauses) and stop - position < maximum_clauses:
            candidate = "\n".join(row.exact_text for row in clauses[position:stop + 1])
            next_count = _token_count(backend, candidate)
            if next_count > maximum_wordpieces:
                if stop == position:
                    raise ValueError("CLAUSE_WINDOW_EXCEEDED")
                break
            count = next_count
            stop += 1
        selected = clauses[position:stop]
        ids = tuple(row.clause_id for row in selected)
        digest = stable_hash([envelope.source_sha256, ids, count])
        windows.append(DocumentWindow(stable_hash(["window", digest]), ids, count, digest))
        if stop >= len(clauses):
            break
        position = max(position + 1, stop - overlap)
    return tuple(windows)


def _document_call(backend: ProposalBackend, stage: str, prompt: str, traces: list[StageTrace]) -> dict | None:
    output = ""
    for attempt in (1, 2):
        try:
            # The retry is byte-identical and covers only infrastructure/syntax failure.
            output = backend.complete(stage, prompt)
            payload = json_payload(output)
            if not isinstance(payload, dict):
                raise TypeError("MODEL_JSON_OBJECT_REQUIRED")
            traces.append(StageTrace(stage, attempt, hashlib.sha256(output.encode()).hexdigest(), "accept", raw_output=output))
            return payload
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            if attempt == 2:
                traces.append(StageTrace(stage, attempt, hashlib.sha256(output.encode()).hexdigest(), "opaque", str(exc), output))
    return None


def _window_public(clauses: tuple[ClauseOccurrence, ...]) -> list[dict]:
    return [{"clause_id": row.clause_id, "text": row.exact_text} for row in clauses]


def _record_decisions(payload: dict, known: set[str]) -> tuple[dict[str, RecordDecision], list[str], tuple[str, ...]]:
    rows: dict[str, RecordDecision] = {}
    duplicates: set[str] = set()
    failures: list[str] = []
    for item in payload.get("records", []):
        try:
            row = RecordDecision(
                str(item["clause_id"]), str(item["kind"]), str(item.get("polarity", "positive")),
                str(item.get("modality", "asserted")), bool(item.get("quoted", False)),
                None if item.get("speaker_clause_id") is None else str(item["speaker_clause_id"]),
                tuple(str(value) for value in item.get("condition_clause_ids", [])),
                tuple(str(value) for value in item.get("time_clause_ids", [])), float(item.get("confidence", 0.0)),
            )
            dependencies = ({row.speaker_clause_id} if row.speaker_clause_id else set()) | set(row.condition_clause_ids) | set(row.time_clause_ids)
            if row.clause_id not in known or not dependencies <= known or row.kind not in DOCUMENT_KINDS:
                raise ValueError("DOCUMENT_RECORD_UNSUPPORTED")
            if row.polarity not in {"positive", "negative"} or row.modality not in _MODALITIES or not 0 <= row.confidence <= 1:
                raise ValueError("DOCUMENT_CONTEXT_UNSUPPORTED")
            if row.clause_id in rows:
                duplicates.add(row.clause_id)
                failures.append("DOCUMENT_RECORD_DUPLICATE")
            else:
                rows[row.clause_id] = row
        except (KeyError, TypeError, ValueError):
            failures.append("DOCUMENT_RECORD_INVALID")
    for clause_id in duplicates:
        rows.pop(clause_id, None)
    unresolved = tuple(sorted({str(value) for value in payload.get("unresolved_mentions", []) if str(value)}))
    return rows, failures, unresolved


def _relation_decisions(payload: dict, known: set[str], clause_by_id: dict[str, ClauseOccurrence], *, verify_cues: bool = True) -> tuple[list[DirectRelationDecision], list[str]]:
    rows: list[DirectRelationDecision] = []
    failures: list[str] = []
    for item in payload.get("relations", []):
        try:
            row = DirectRelationDecision(
                str(item["operator"]), str(item["left_clause_id"]), str(item["right_clause_id"]),
                tuple(str(value) for value in item.get("evidence_clause_ids", [])), float(item.get("confidence", 0.0)),
            )
            ids = {row.left_clause_id, row.right_clause_id, *row.evidence_clause_ids}
            if row.operator not in DOCUMENT_RELATIONS or not ids <= known or row.left_clause_id == row.right_clause_id or not row.evidence_clause_ids:
                raise ValueError("DOCUMENT_RELATION_UNSUPPORTED")
            if row.operator == "conjoins" and len(set(row.evidence_clause_ids) - {row.right_clause_id}) < 2:
                raise ValueError("DOCUMENT_CONJUNCTION_ARITY_UNSUPPORTED")
            evidence = " ".join(clause_by_id[value].exact_text.lower() for value in row.evidence_clause_ids)
            if verify_cues and not any(cue in evidence for cue in _RELATION_CUES[row.operator]):
                raise ValueError("DOCUMENT_RELATION_CUE_UNSUPPORTED")
            if verify_cues and not _relation_direction_supported(row, clause_by_id):
                raise ValueError("DOCUMENT_RELATION_DIRECTION_UNSUPPORTED")
            if not 0 <= row.confidence <= 1:
                raise ValueError("DOCUMENT_RELATION_CONFIDENCE_INVALID")
            rows.append(row)
        except (KeyError, TypeError, ValueError):
            failures.append("DOCUMENT_RELATION_INVALID")
    return rows, failures


def compile_document(
    envelope: SourceEnvelope,
    backend: ProposalBackend,
    *,
    model_profile: str = "4b",
    maximum_wordpieces: int = 2048,
    maximum_clauses: int = 48,
    minimum_record_confidence: float = 0.90,
    minimum_relation_confidence: float = 0.90,
    verify: bool = True,
) -> DocumentCompilation:
    text = envelope.text
    clauses = clause_occurrences(envelope)
    if not text.strip() or not clauses:
        return DocumentCompilation(envelope.source_id, envelope.source_sha256, text, clauses, (), (), (), (), (), "quarantine", ("SOURCE_EMPTY",), "", model_profile, 0)
    try:
        windows = document_windows(envelope, clauses, backend, maximum_wordpieces=maximum_wordpieces, maximum_clauses=maximum_clauses)
    except ValueError as exc:
        return DocumentCompilation(envelope.source_id, envelope.source_sha256, text, clauses, (), (), (), tuple(row.clause_id for row in clauses), (), "quarantine", (str(exc),), "", model_profile, 0)

    clause_by_id = {row.clause_id: row for row in clauses}
    decisions: dict[str, RecordDecision] = {}
    relation_rows: dict[tuple[str, str, str], DirectRelationDecision] = {}
    opaque: set[str] = set()
    unresolved: set[str] = set()
    failures: list[str] = []
    traces: list[StageTrace] = []
    verifier_decisions: list[VerifierDecision] = []
    for window in windows:
        selected = tuple(clause_by_id[value] for value in window.clause_ids)
        public = _window_public(selected)
        record_payload = _document_call(backend, "document-records", document_records_prompt(public), traces) or {}
        proposed, record_failures, mentions = _record_decisions(record_payload, set(window.clause_ids))
        failures.extend(record_failures)
        unresolved.update(mentions)
        for clause_id in window.clause_ids:
            row = proposed.get(clause_id)
            if row is None:
                row = RecordDecision(clause_id, "opaque")
                verifier_decisions.append(_verifier_decision("record", clause_id, "RECORD_DECISION_MISSING", row))
            elif row.confidence < minimum_record_confidence:
                if row.kind != "opaque":
                    failures.append("DOCUMENT_RECORD_DOWNGRADED")
                    verifier_decisions.append(_verifier_decision("record", clause_id, "RECORD_CONFIDENCE_LOW", row))
                row = RecordDecision(clause_id, "opaque")
            elif verify:
                sanitized = _sanitize_context(row, proposed, clause_by_id, verifier_decisions)
                if sanitized != row:
                    failures.append("DOCUMENT_CONTEXT_REMOVED")
                row = sanitized
            previous = decisions.get(clause_id)
            if previous is not None and previous != row:
                verifier_decisions.append(_verifier_decision("record", clause_id, "OVERLAP_RECORD_DISAGREEMENT", row))
                row = RecordDecision(clause_id, "opaque")
                failures.append("OVERLAP_RECORD_DISAGREEMENT")
            decisions[clause_id] = row
            if row.kind == "opaque":
                opaque.add(clause_id)
        public_records = [{"clause_id": row.clause_id, "kind": row.kind} for row in proposed.values()]
        relation_payload = _document_call(backend, "document-relations", document_relations_prompt(public, public_records), traces) or {}
        proposed_relations, relation_failures = _relation_decisions(relation_payload, set(window.clause_ids), clause_by_id, verify_cues=verify)
        failures.extend(relation_failures)
        for row in proposed_relations:
            if row.confidence < minimum_relation_confidence or not _relation_kinds_supported(row, decisions):
                failures.append("DOCUMENT_RELATION_DOWNGRADED")
                reason = "RELATION_CONFIDENCE_LOW" if row.confidence < minimum_relation_confidence else "RELATION_ENDPOINT_KIND_UNSUPPORTED"
                verifier_decisions.append(_verifier_decision("relation", stable_hash(asdict(row)), reason, row))
                continue
            relation_rows[(row.operator, row.left_clause_id, row.right_clause_id)] = row

    records: list[CompiledRecord] = []
    for clause in clauses:
        row = decisions.get(clause.clause_id, RecordDecision(clause.clause_id, "opaque"))
        speaker = None if row.speaker_clause_id is None else clause_by_id[row.speaker_clause_id].exact_text
        condition = None if not row.condition_clause_ids else "\n".join(clause_by_id[value].exact_text for value in row.condition_clause_ids)
        time_text = None if not row.time_clause_ids else "\n".join(clause_by_id[value].exact_text for value in row.time_clause_ids)
        records.append(CompiledRecord(
            clause.clause_id, row.kind, clause.exact_text, clause.character_start, clause.character_end,
            row.polarity, row.modality, row.quoted, speaker, condition, time_text, row.kind == "opaque",
        ))
    relations: list[CompiledRelation] = []
    for row in sorted(relation_rows.values(), key=lambda item: (item.operator, item.left_clause_id, item.right_clause_id)):
        evidence = [clause_by_id[value] for value in row.evidence_clause_ids]
        start = min(item.character_start for item in evidence)
        end = max(item.character_end for item in evidence)
        if row.operator == "conjoins":
            ports = tuple(("premise", value) for value in dict.fromkeys(row.evidence_clause_ids) if value != row.right_clause_id) + (("conclusion", row.right_clause_id),)
        else:
            left_role, right_role = _ROLE_MAP[row.operator]
            ports = ((left_role, row.left_clause_id), (right_role, row.right_clause_id))
        relations.append(CompiledRelation(
            stable_hash([envelope.source_sha256, row.operator, row.left_clause_id, row.right_clause_id, row.evidence_clause_ids]),
            row.operator, ports, start, end,
        ))
    ambiguous_corrections = {
        row.clause_id for row in decisions.values()
        if row.kind == "correction" and _AMBIGUOUS_CORRECTION.search(clause_by_id[row.clause_id].exact_text)
    }
    resolved_corrections = {
        value for row in relation_rows.values() if row.operator == "supersedes"
        for value in (row.left_clause_id, row.right_clause_id)
    }
    requires_clarification = bool(unresolved or (ambiguous_corrections - resolved_corrections))
    if requires_clarification:
        failures.append("DOCUMENT_CLARIFICATION_REQUIRED")

    payload = {
        "source": envelope.source_sha256, "clauses": [row.clause_id for row in clauses],
        "records": [asdict(row) for row in records], "relations": [asdict(row) for row in relations],
        "windows": [row.semantic_hash for row in windows],
    }
    return DocumentCompilation(
        envelope.source_id, envelope.source_sha256, text, clauses, windows, tuple(records), tuple(relations),
        tuple(sorted(opaque)), tuple(sorted(unresolved)), "clarification_required" if requires_clarification else "accept",
        tuple(sorted(set(failures))), "" if requires_clarification else stable_hash(payload), model_profile,
        sum(item.call_count for item in traces), tuple(traces), tuple(verifier_decisions),
    )


def compile_request(text: str, backend: ProposalBackend, *, source_id: str = "request") -> RequestCompilation:
    source_hash = hashlib.sha256(text.encode()).hexdigest()
    envelope = SourceEnvelope(source_id, "request", "request", text.encode(), source_hash, scope_key="request")
    clauses = clause_occurrences(envelope)
    request_hash = stable_hash([source_hash, tuple(row.clause_id for row in clauses)])
    if not clauses:
        return RequestCompilation(request_hash, text, (), (), (), (), None, "clarification_required", ("REQUEST_EMPTY",))
    traces: list[StageTrace] = []
    payload = _document_call(backend, "request", request_prompt(_window_public(clauses)), traces) or {}
    known = {row.clause_id for row in clauses}
    questions = tuple(dict.fromkeys(str(value) for value in payload.get("question_clause_ids", []) if str(value) in known))
    assumptions = tuple(dict.fromkeys(str(value) for value in payload.get("request_assumption_clause_ids", []) if str(value) in known))
    terms = tuple(dict.fromkeys(str(value) for value in payload.get("route_terms", []) if str(value) and str(value).casefold() in text.casefold()))
    raw_context = payload.get("explicit_scope_and_time", {})
    context = tuple(sorted((str(key), str(value)) for key, value in raw_context.items() if str(value).casefold() in text.casefold())) if isinstance(raw_context, dict) else ()
    policy = payload.get("policy_source")
    policy = str(policy) if isinstance(policy, str) and policy in text else None
    policy_failure = None
    if policy is not None:
        try:
            from parasite_l9 import compile_policy

            compiled_policy = compile_policy(policy, policy_id=f"request-{request_hash[:16]}")
            if getattr(compiled_policy, "factual_operations", ()):
                raise ValueError("REQUEST_POLICY_FACTUAL_OPERATION")
        except (ImportError, ValueError):
            policy = None
            policy_failure = "REQUEST_POLICY_REJECTED"
    failures = tuple(value for value in ((None if questions else "REQUEST_QUESTION_UNRESOLVED"), policy_failure) if value)
    return RequestCompilation(
        request_hash, text, questions, assumptions, context, terms, policy,
        "accept" if questions else "clarification_required", failures, (),
    )
