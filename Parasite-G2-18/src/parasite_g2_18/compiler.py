from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from pathlib import Path

from parasite.contracts import CandidateTransaction, stable_id
from parasite.field import FieldStore

from topology_g1.registry import validate_relation
from topology_g1.schemas import (
    NodeKind,
    Provenance,
    RelationInstance,
    RoleBinding,
    TopologyNode,
    ValidityInterval,
)

from .attention import SharedAttention
from .contracts import DirectRelation, ParagraphCompilation, ParagraphRequest, Record
from .util import digest

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_RELATION = re.compile(
    r"^(?:claim\s+)?([A-Za-z][\w-]*)\s+(supports|opposes|before|after|equals|implies|supersedes)\s+(?:claim\s+)?([A-Za-z][\w-]*)[.!?]*$",
    re.IGNORECASE,
)
_ALLOWED = {"supports", "opposes", "before", "after", "equals", "implies", "supersedes"}


def _spans(text: str) -> tuple[tuple[int, int], ...]:
    return tuple((match.start(), match.end()) for match in _SENTENCE.finditer(text) if text[match.start():match.end()].strip())


def _kind(sentence: str) -> tuple[str, bool]:
    stripped = sentence.strip()
    low = stripped.lower()
    if not stripped or len(stripped.split()) > 128:
        return "opaque", True
    if stripped.endswith("?"):
        return "question", False
    if low.startswith(("please ", "instruction:", "do ", "prefer ")):
        return ("preference" if low.startswith("prefer ") else "instruction"), False
    if low.startswith(("correct ", "retract ", "supersede ")):
        return "correction", False
    if low.startswith(("if ", "when ", "unless ")):
        return "scope", False
    if "event " in low or " happened " in low:
        return "event", False
    return "claim", False


def _context(sentence: str) -> tuple[str, str, bool, str | None]:
    low = sentence.lower()
    polarity = "negative" if re.search(r"\b(not|never|no)\b", low) else "positive"
    # FieldIR's registered modality vocabulary is asserted/conditional/
    # hypothetical/uncertain/observed; keep raw possibility lossless.
    modality = "hypothetical" if re.search(r"\b(may|might|possibly|could)\b", low) else "asserted"
    quoted = ('"' in sentence or "'" in sentence) and any(word in low for word in ("said", "reported", "quoted"))
    speaker = "reported" if quoted else None
    return polarity, modality, quoted, speaker


def _record(request: ParagraphRequest, text: str, start: int, end: int, kind: str, opaque: bool) -> Record:
    polarity, modality, quoted, speaker = _context(text)
    return Record(
        stable_id("g2.18-record", request.tenant_id, request.reality_id, request.source_id, str(start), str(end)),
        "observation" if opaque else kind, text, start, end, polarity, modality, quoted, speaker, opaque,
    )


def compile_paragraph(request: ParagraphRequest, *, attention: SharedAttention | None = None, repository_root: Path | None = None) -> ParagraphCompilation:
    if hashlib.sha256(request.text.encode()).hexdigest() != request.source_hash:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, (), (), (), (), (), "quarantine", ("SOURCE_HASH_MISMATCH",), "", 0)
    spans = _spans(request.text)
    if not request.text.strip() or len(spans) > 8 or len(request.text.split()) > 128:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, (), (), (), (), "quarantine", ("BOUNDED_INPUT_EXCEEDED",), "", 0)
    forwards = 0
    if attention is None and repository_root is not None:
        attention = SharedAttention(repository_root)
    if attention is not None:
        _, forwards = attention.encode(request.source_id, request.text)
    records: list[Record] = []
    relations: list[DirectRelation] = []
    opaque: list[tuple[int, int]] = []
    for start, end in spans:
        raw = request.text[start:end]
        sentence = raw.strip()
        left_trim = len(raw) - len(raw.lstrip())
        s, e = start + left_trim, start + left_trim + len(sentence)
        match = _RELATION.fullmatch(sentence)
        if match and match.group(2).lower() in _ALLOWED:
            first, operator, second = match.groups()
            first_offset = sentence.lower().find(first.lower())
            second_offset = sentence.lower().rfind(second.lower())
            endpoint_kind = "event" if operator.lower() in {"before", "after"} else "value" if operator.lower() == "equals" else "claim"
            first_record = _record(request, sentence[first_offset:first_offset + len(first)], s + first_offset, s + first_offset + len(first), endpoint_kind, False)
            second_record = _record(request, sentence[second_offset:second_offset + len(second)], s + second_offset, s + second_offset + len(second), endpoint_kind, False)
            records.extend((first_record, second_record))
            roles = ("first", "second") if operator.lower() in {"before", "after"} else (("older", "newer") if operator.lower() == "supersedes" else ("evidence", "claim"))
            relations.append(DirectRelation(stable_id("g2.18-relation", request.source_id, str(s), operator), operator.lower(), ((roles[0], first_record.record_id), (roles[1], second_record.record_id)), s, e))
            continue
        kind, is_opaque = _kind(sentence)
        item = _record(request, sentence, s, e, kind, is_opaque)
        records.append(item)
        if is_opaque:
            opaque.append((s, e))
    payload = {"source_id": request.source_id, "source_hash": request.source_hash, "text": request.text, "spans": spans, "records": records, "relations": relations, "opaque": opaque}
    return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, tuple(records), tuple(relations), (), tuple(opaque), "accept", (), digest(payload), forwards)


def to_candidate(request: ParagraphRequest, compilation: ParagraphCompilation) -> CandidateTransaction:
    provenance = lambda record: (Provenance(request.source_id, record.start, record.end, request.source_hash),)
    validity = ValidityInterval(request.valid_from, request.valid_to)
    nodes = tuple(
        TopologyNode(
            record.record_id, 2, NodeKind.OBSERVATION if record.opaque else NodeKind(record.kind),
            tuple(sorted({"text": record.text, "polarity": record.polarity, "modality": record.modality, "quoted": record.quoted, "opaque": record.opaque}.items())),
            request.scope_key, validity, provenance(record),
        ) for record in compilation.records
    )
    node_map = {node.node_id: node for node in nodes}
    relations = []
    for relation in compilation.direct_relations:
        args = tuple(RoleBinding(role, node_id) for role, node_id in relation.ports)
        candidate = RelationInstance(relation.relation_id, 2, relation.operator, args, request.scope_key, validity, 1.0, 1.0, (Provenance(request.source_id, relation.start, relation.end, request.source_hash),))
        validate_relation(candidate, node_map)
        relations.append(candidate)
    return CandidateTransaction(stable_id("g2.18-transaction", request.tenant_id, request.reality_id, request.source_id, request.source_hash), request.tenant_id, request.reality_id, request.source_id, request.text, nodes, tuple(relations))


def commit_paragraph(state_path: Path, request: ParagraphRequest, *, repository_root: Path, attention: SharedAttention | None = None) -> tuple[ParagraphCompilation, object | None]:
    compilation = compile_paragraph(request, attention=attention, repository_root=repository_root)
    if compilation.disposition != "accept":
        return compilation, None
    try:
        candidate = to_candidate(request, compilation)
        field = FieldStore(state_path)
        try:
            receipt = field.commit(candidate)
        finally:
            field.close()
        return compilation, receipt
    except (OSError, RuntimeError, ValueError) as exc:
        failed = replace(compilation, disposition="quarantine", failures=(str(exc),), transaction_hash="")
        return failed, None
