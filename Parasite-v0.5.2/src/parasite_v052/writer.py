"""Fail-closed deterministic validation for untrusted semantic proposals."""

from __future__ import annotations

import hashlib
import json
import re

from .contracts import Evidence, ProposalElement, SemanticCompilationGroup, SourceOccurrence

OPERATORS = frozenset({"if_all_then", "if_any_then", "explicit_negation", "equivalent", "definition", "same_entity", "before", "after", "supports", "opposes", "exception"})
MODALITIES = frozenset({"asserted", "possible", "uncertain", "required", "hypothetical"})
KINDS = frozenset({"entity", "atom", "factor"})


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def sentence_occurrences(source_id: str, source: str, source_hash: str) -> tuple[SourceOccurrence, ...]:
    """Conservative deterministic sentence boundaries retaining exact byte offsets."""
    rows: list[SourceOccurrence] = []
    for number, match in enumerate(re.finditer(r"[^.!?\n][^.!?\n]*(?:[.!?](?=\s|$)|$)", source)):
        text = match.group(0).strip()
        if not text:
            continue
        start = match.start() + match.group(0).find(text)
        end = start + len(text)
        byte_start = len(source[:start].encode("utf-8"))
        byte_end = len(source[:end].encode("utf-8"))
        rows.append(SourceOccurrence(
            digest((source_id, number, start, end)), source_id, text, start, end, byte_start, byte_end, source_hash,
        ))
    return tuple(rows)


def _canonical(row: dict) -> ProposalElement:
    evidence = tuple(Evidence(str(item.get("text", "")), int(item.get("occurrence", -1))) for item in row.get("evidence", ()))
    return ProposalElement(
        kind=str(row.get("kind", "")), text=str(row.get("text", "")), occurrence=int(row.get("occurrence", -1)),
        key=str(row.get("key", "")), predicate=str(row.get("predicate", "")),
        arguments=tuple(map(str, row.get("arguments", ()))), polarity=int(row.get("polarity", 1)),
        modality=str(row.get("modality", "asserted")), context=str(row.get("context", "")),
        operator=str(row.get("operator", "")), inputs=tuple(map(str, row.get("inputs", ()))),
        outcome=str(row.get("outcome", "")), evidence=evidence,
    )


def _offset(source: str, text: str, occurrence: int) -> int | None:
    if not text or occurrence < 0:
        return None
    cursor = 0
    for _ in range(occurrence + 1):
        cursor = source.find(text, cursor)
        if cursor < 0:
            return None
        if _ != occurrence:
            cursor += len(text)
    return cursor


def _valid_evidence(element: ProposalElement, source: str) -> bool:
    if _offset(source, element.text, element.occurrence) is None:
        return False
    return all(_offset(source, item.text, item.occurrence) is not None for item in element.evidence)


def _valid(element: ProposalElement, source: str) -> bool:
    if element.kind not in KINDS or element.polarity not in {-1, 1} or element.modality not in MODALITIES or not _valid_evidence(element, source):
        return False
    if element.kind == "entity":
        return bool(element.key) and bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_ .:-]{0,127}", element.key))
    if element.kind == "atom":
        return bool(re.fullmatch(r"[a-z][a-z0-9_]{0,63}", element.predicate)) and bool(element.arguments) and all(element.arguments)
    return element.operator in OPERATORS and bool(element.inputs) and bool(element.outcome) and all(element.inputs)


def _key(element: ProposalElement) -> str:
    if element.kind == "atom":
        return element.key or f"{element.predicate}({','.join(element.arguments)})#{element.polarity}"
    return element.key


def write_group(source_id: str, source: str, source_hash: str, proposal: dict, critic: dict | None, *, require_critic: bool = True) -> SemanticCompilationGroup:
    proposed = tuple(_canonical(row) for row in proposal.get("elements", ()) if isinstance(row, dict))
    reviewed = tuple(_canonical(row) for row in (critic or {}).get("elements", ()) if isinstance(row, dict))
    accepted = tuple(item for item in proposed if _valid(item, source) and (not require_critic or item in reviewed))
    entities = tuple(item for item in accepted if item.kind == "entity")
    atoms = tuple(item for item in accepted if item.kind == "atom")
    atom_keys = {_key(item) for item in atoms}
    # A factor is legal only when every endpoint is accepted in this closure.
    factors = tuple(item for item in accepted if item.kind == "factor" and set(item.inputs + (item.outcome,)) <= atom_keys)
    occurrences = sentence_occurrences(source_id, source, source_hash)
    evidence_texts = {item.text for item in accepted}
    opaque = tuple(item for item in occurrences if item.text not in evidence_texts)
    payload = {
        "source_id": source_id, "source_hash": source_hash,
        "occurrences": [item.occurrence_id for item in occurrences],
        "entities": [item.key for item in entities], "atoms": [_key(item) for item in atoms],
        "factors": [(item.operator, item.inputs, item.outcome) for item in factors],
        "opaque": [item.occurrence_id for item in opaque],
    }
    return SemanticCompilationGroup(digest(payload), source_id, source_hash, occurrences, entities, atoms, factors, opaque, digest(payload))
