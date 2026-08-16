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
from .heads import context_head, record_head, relation_head

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_RELATION = re.compile(r"^(?:claim\s+)?([A-Za-z][\w-]*)\s+(supports|opposes|before|after|equals|implies|supersedes|refers_to)\s+(?:claim\s+)?([A-Za-z][\w-]*)[.!?]*$", re.IGNORECASE)


def _spans(text: str) -> tuple[tuple[int, int], ...]:
    return tuple((m.start(), m.end()) for m in _SENTENCE.finditer(text) if text[m.start():m.end()].strip())


def _context(text: str) -> tuple[str, str, bool, str | None]:
    low = text.lower()
    polarity = "negative" if re.search(r"\b(not|never|no)\b", low) else "positive"
    modality = "hypothetical" if re.search(r"\b(may|might|possibly|could)\b", low) else "asserted"
    quoted = bool(re.search(r"[\"'].*[\"']", text)) and any(x in low for x in ("said", "reported", "quoted"))
    return polarity, modality, quoted, "reported" if quoted else None


def _record(request: ParagraphRequest, text: str, start: int, end: int, kind: str, opaque: bool) -> Record:
    polarity, modality, quoted, speaker = _context(text)
    return Record(stable_id("g2.19-record", request.tenant_id, request.reality_id, request.source_id, str(start), str(end)), "observation" if opaque else kind, text, start, end, polarity, modality, quoted, speaker, opaque)


def compile_paragraph(request: ParagraphRequest, *, attention: SharedAttention | None = None, repository_root: Path | None = None, shuffled_states: bool = False) -> ParagraphCompilation:
    if hashlib.sha256(request.text.encode()).hexdigest() != request.source_hash:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, (), (), (), (), (), "quarantine", ("SOURCE_HASH_MISMATCH",), "", 0)
    spans = _spans(request.text)
    if not request.text.strip() or len(spans) > 8 or len(request.text.split()) > 128:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, (), (), (), (), "quarantine", ("BOUNDED_INPUT_EXCEEDED",), "", 0)
    if attention is None and repository_root is not None:
        attention = SharedAttention(repository_root)
    state = attention.encode(request.source_id, request.text) if attention is not None else None
    if state is None:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, (), (), (), (), "quarantine", ("ATTENTION_REQUIRED",), "", 0)
    if shuffled_states:
        from .attention import shuffled
        state = shuffled(state)
    records: list[Record] = []
    relations: list[DirectRelation] = []
    opaque: list[tuple[int, int]] = []
    trace = []
    for start, end in spans:
        raw = request.text[start:end]
        lead = len(raw) - len(raw.lstrip())
        sentence, s, e = raw.strip(), start + lead, start + lead + len(raw.strip())
        rp = record_head(state, sentence, s, e)
        trace.append(rp)
        cp = context_head(state, sentence, s, e)
        trace.extend(cp)
        relp = relation_head(state, sentence, s, e)
        trace.extend(relp)
        match = _RELATION.fullmatch(sentence)
        if match and relp:
            first, operator, second = match.groups()
            first_offset = sentence.lower().find(first.lower())
            second_offset = sentence.lower().rfind(second.lower())
            kind = "event" if operator.lower() in {"before", "after"} else "value" if operator.lower() == "equals" else "claim"
            left = _record(request, first, s + first_offset, s + first_offset + len(first), kind, False)
            right = _record(request, second, s + second_offset, s + second_offset + len(second), kind, False)
            records.extend((left, right))
            roles = ("first", "second") if operator.lower() in {"before", "after"} else ("older", "newer") if operator.lower() == "supersedes" else ("evidence", "claim")
            relations.append(DirectRelation(stable_id("g2.19-relation", request.source_id, str(s), operator), operator.lower(), ((roles[0], left.record_id), (roles[1], right.record_id)), s, e))
        else:
            # Head confidence controls whether a clause is typed; low/unsupported
            # proposals are preserved as opaque source data.
            opaque_flag = rp.confidence < 0.90 or rp.label == "opaque"
            item = _record(request, sentence, s, e, rp.label, opaque_flag)
            records.append(item)
            if opaque_flag:
                opaque.append((s, e))
    payload = {"source_id": request.source_id, "source_hash": request.source_hash, "text": request.text, "spans": spans, "records": records, "relations": relations, "opaque": opaque, "hidden_state": state.state_hash}
    tx = hashlib.sha256(repr(payload).encode()).hexdigest()
    return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, tuple(records), tuple(relations), (), tuple(opaque), "accept", (), tx, state.forwards, state.state_hash, tuple(trace))


def to_candidate(request: ParagraphRequest, compilation: ParagraphCompilation) -> CandidateTransaction:
    validity = ValidityInterval(request.valid_from, request.valid_to)
    nodes = tuple(TopologyNode(r.record_id, 2, NodeKind.OBSERVATION if r.opaque else NodeKind(r.kind), tuple(sorted({"text": r.text, "polarity": r.polarity, "modality": r.modality, "quoted": r.quoted, "opaque": r.opaque}.items())), request.scope_key, validity, (Provenance(request.source_id, r.start, r.end, request.source_hash),)) for r in compilation.records)
    node_map = {node.node_id: node for node in nodes}
    relations = []
    for r in compilation.direct_relations:
        candidate = RelationInstance(r.relation_id, 2, r.operator, tuple(RoleBinding(role, node_id) for role, node_id in r.ports), request.scope_key, validity, 1.0, 1.0, (Provenance(request.source_id, r.start, r.end, request.source_hash),))
        validate_relation(candidate, node_map)
        relations.append(candidate)
    return CandidateTransaction(stable_id("g2.19-transaction", request.tenant_id, request.reality_id, request.source_id, request.source_hash), request.tenant_id, request.reality_id, request.source_id, request.text, nodes, tuple(relations))


def commit_paragraph(state_path: Path, request: ParagraphRequest, *, repository_root: Path, attention: SharedAttention | None = None) -> tuple[ParagraphCompilation, object | None]:
    compilation = compile_paragraph(request, attention=attention, repository_root=repository_root)
    if compilation.disposition != "accept":
        return compilation, None
    try:
        field = FieldStore(state_path)
        try:
            receipt = field.commit(to_candidate(request, compilation))
        finally:
            field.close()
        return compilation, receipt
    except (OSError, RuntimeError, ValueError) as exc:
        return replace(compilation, disposition="quarantine", failures=(str(exc),), transaction_hash=""), None
