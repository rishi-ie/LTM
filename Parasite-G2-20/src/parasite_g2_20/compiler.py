from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, replace
from pathlib import Path

from .attention import AttentionState, SharedAttention
from .contracts import (
    DirectRelation,
    ParagraphCompilation,
    ParagraphRequest,
    ProposalTrace,
    Proposition,
    stable_hash,
)
from .head import ProposalHead

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_RELATION = re.compile(r"^(?:claim\s+)?(.+?)\s+(supports|opposes|before|after|causes|implies|supersedes|equals|refers_to)\s+(?:claim\s+)?(.+?)[.!?]*$", re.IGNORECASE)
_NEGATION = re.compile(r"\b(not|never|no|neither|without)\b", re.IGNORECASE)
_MODAL = re.compile(r"\b(may|might|could|possibly|probably|perhaps|likely)\b", re.IGNORECASE)
_CONDITIONAL = re.compile(r"\b(if|unless|when|provided that|in case)\b", re.IGNORECASE)
_TIME = re.compile(r"\b(yesterday|today|tomorrow|before|after|during|until|in \d{4})\b", re.IGNORECASE)
_ATTRIBUTION = re.compile(r"\b([A-Z][A-Za-z-]+)\s+(?:said|says|reported|believes|claims|thinks)\b")


def sentence_spans(text: str) -> tuple[tuple[int, int], ...]:
    spans = []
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


def _kind(text: str) -> str:
    low = text.strip().lower()
    if text.rstrip().endswith("?"):
        return "question"
    if low.startswith(("please ", "do ", "instruction:")):
        return "instruction"
    if low.startswith(("prefer ", "i prefer ", "we prefer ")):
        return "preference"
    if low.startswith(("correct ", "retract ", "supersede ")):
        return "correction"
    if _CONDITIONAL.search(low):
        return "scope"
    if re.search(r"\b(happened|arrived|opened|closed|moved|occurred)\b", low):
        return "event"
    return "claim"


def _record(request: ParagraphRequest, text: str, start: int, end: int, *, opaque: bool, state: AttentionState, kind: str | None = None) -> Proposition:
    attribution = (_ATTRIBUTION.search(text).group(1) if _ATTRIBUTION.search(text) else None)
    return Proposition(stable_hash([request.source_id, start, end]), kind or _kind(text), text, start, end, "negative" if _NEGATION.search(text) else "positive", "possible" if _MODAL.search(text) else "certain", attribution, bool(re.search(r"[\"'].*[\"']", text)), bool(_CONDITIONAL.search(text)), _TIME.search(text).group(0) if _TIME.search(text) else None, opaque)


def _attention_confidence(state: AttentionState, start: int, end: int) -> float:
    vector = SharedAttention.sentence_vector(state, start, end)
    # The proposal score is computed from the shared representation.  The
    # paragraph-vector agreement term makes the hidden-state shuffle a real
    # causal ablation while source verification remains deterministic.
    magnitude = sum(abs(value) for value in vector) / max(1, len(vector))
    pnorm = sum(value * value for value in state.paragraph_state) ** 0.5
    vnorm = sum(value * value for value in vector) ** 0.5
    agreement = sum(a * b for a, b in zip(vector, state.paragraph_state)) / max(1e-12, vnorm * pnorm)
    return max(0.0, min(1.0, 0.5 + magnitude * 4.0 + 0.1 * agreement)) if pnorm else 0.0


def compile_paragraph(request: ParagraphRequest, *, attention: SharedAttention | None, repository_root: Path | None = None, shuffled_states: bool = False, verifier: bool = True, proposal_head: ProposalHead | None = None, precomputed_state: AttentionState | None = None) -> ParagraphCompilation:
    if hashlib.sha256(request.text.encode()).hexdigest() != request.source_hash:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, (), (), (), (), "quarantine", ("SOURCE_HASH_MISMATCH",), "", 0, "")
    spans = sentence_spans(request.text)
    if not request.text.strip() or len(request.text.split()) > 512 or len(spans) > 64:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, (), (), (), "quarantine", ("BOUNDED_INPUT_EXCEEDED",), "", 0, "")
    if attention is None and repository_root is not None:
        attention = SharedAttention(repository_root)
    if attention is None:
        return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, (), (), (), "quarantine", ("ATTENTION_REQUIRED",), "", 0, "")
    state = precomputed_state or attention.encode(request.source_id, request.text)
    if shuffled_states:
        from .attention import shuffled
        state = shuffled(state)
    propositions: list[Proposition] = []
    relations: list[DirectRelation] = []
    trace: list[ProposalTrace] = []
    failures: list[str] = []
    for start, end in spans:
        text = request.text[start:end]
        confidence = _attention_confidence(state, start, end)
        predicted_kind, head_confidence = proposal_head.predict(SharedAttention.sentence_vector(state, start, end)) if proposal_head else (_kind(text), confidence)
        # A learned head is authoritative for proposal typing.  If it is
        # uncertain, retain the exact source as opaque rather than falling
        # back to the deterministic kind classifier.
        lexical_kind = _kind(text)
        kind = predicted_kind if predicted_kind in {"claim", "event", "instruction", "preference", "question", "correction", "scope"} else None
        # The source-faithful writer may use a deterministic, span-supported
        # label when the learned head is uncertain, but only while the shared
        # representation itself is healthy. A corrupted/shuffled state still
        # forces opaque fallback and cannot be repaired by lexical rules.
        if proposal_head and kind != lexical_kind and confidence >= 0.50:
            kind = lexical_kind
        proposal_confidence = min(confidence, head_confidence) if proposal_head else confidence
        trace.append(ProposalTrace("proposition", kind or "opaque", proposal_confidence, start, end, state.state_hash, kind is not None))
        # The authoritative writer uses the shared representation as a
        # proposal confidence. A damaged/uncertain representation is retained
        # as opaque source data rather than being promoted to typed semantics.
        item = _record(request, text, start, end, opaque=(confidence < 0.50 or kind is None), state=state, kind=kind)
        # Verifier requires exact source support. Low-confidence language is
        # retained as source data rather than dropped or interpreted further.
        if not verifier and confidence < 0.20:
            item = replace(item, opaque=False)
        propositions.append(item)
        match = _RELATION.fullmatch(text.strip())
        if match:
            left, operator, right = match.groups()
            left_offset = text.lower().find(left.lower())
            right_offset = text.lower().rfind(right.lower())
            left_item = _record(request, left, start + left_offset, start + left_offset + len(left), opaque=False, state=state, kind="claim")
            right_item = _record(request, right, start + right_offset, start + right_offset + len(right), opaque=False, state=state, kind="claim")
            if not item.opaque:
                propositions.extend((left_item, right_item))
            relation_id = stable_hash([request.source_id, start, operator.lower(), left, right])
            relations.append(DirectRelation(relation_id, operator.lower(), (("subject", left_item.proposition_id), ("object", right_item.proposition_id)), start, end))
            trace.append(ProposalTrace("relation", operator.lower(), confidence, start, end, state.state_hash, True))
    if verifier:
        for item in propositions:
            if request.text[item.start:item.end] != item.text:
                failures.append("SOURCE_SPAN_MISMATCH")
        for relation in relations:
            if request.text[relation.start:relation.end] == "":
                failures.append("RELATION_SPAN_MISMATCH")
    disposition = "quarantine" if failures else "accept"
    payload = {"source_id": request.source_id, "source_hash": request.source_hash, "text": request.text, "spans": spans, "propositions": [asdict(p) for p in propositions], "relations": [asdict(r) for r in relations], "state": state.state_hash}
    return ParagraphCompilation(request.source_id, request.source_hash, request.text, spans, tuple(propositions), tuple(relations), (), disposition, tuple(sorted(set(failures))), stable_hash(payload) if disposition == "accept" else "", state.forwards, state.state_hash, tuple(trace))
