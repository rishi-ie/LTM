"""Deterministic NDJSON and request compilers for Parasite v19."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ..contracts import SourceEnvelope, SourceSpan, digest
from .contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    OpaqueEvidence,
    Provenance,
    RequestProgram,
    SignedLiteral,
    TargetPattern,
)

COMPILER_REVISION = "parasite-bea-compiler/1"
STRUCTURED_MEDIA_TYPE = "application/x-parasite-field-ndjson"
REQUEST_SCHEMA = "parasite-request/1"


@dataclass(frozen=True, slots=True)
class CompiledSource:
    disposition: str
    atoms: tuple[FieldAtom, ...]
    factors: tuple[FieldFactor, ...]
    provenance: tuple[Provenance, ...]
    opaque_evidence: tuple[OpaqueEvidence, ...]
    compiler_sha256: str
    evidence_sha256: str


def _literal(value: Any) -> SignedLiteral:
    if not isinstance(value, dict) or set(value) != {"atom", "polarity"}:
        raise ValueError("BEA_LITERAL_SCHEMA_INVALID")
    return SignedLiteral(str(value["atom"]), int(value["polarity"]))


def _line_spans(source: SourceEnvelope):
    char_at = byte_at = 0
    for raw in source.text.splitlines(keepends=True):
        text = raw.rstrip("\r\n")
        encoded = text.encode("utf-8")
        if text.strip():
            yield (
                text,
                SourceSpan(char_at, char_at + len(text), byte_at, byte_at + len(encoded), text),
            )
        char_at += len(raw)
        byte_at += len(raw.encode("utf-8"))


def compile_source(source: SourceEnvelope, root: BEARoot) -> CompiledSource:
    compiler_sha = digest((COMPILER_REVISION, root.sha256))
    if source.media_type.split(";")[0].strip() != STRUCTURED_MEDIA_TYPE:
        if not source.text:
            raise ValueError("SOURCE_EMPTY")
        span = SourceSpan(0, len(source.text), 0, len(source.source_bytes), source.text)
        opaque = (
            OpaqueEvidence(source.source_id, source.source_sha256, span, "UNSTRUCTURED_SOURCE"),
        )
        return CompiledSource("opaque_preserved", (), (), (), opaque, compiler_sha, digest(opaque))

    atoms: list[FieldAtom] = []
    factors: list[FieldFactor] = []
    provenance: list[Provenance] = []
    for text, span in _line_spans(source):
        try:
            row = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError("BEA_NDJSON_INVALID") from exc
        if not isinstance(row, dict) or row.get("type") not in {"atom", "factor"}:
            raise ValueError("BEA_RECORD_TYPE_INVALID")
        if row["type"] == "atom":
            if set(row) != {"type", "id", "predicate", "arguments", "sort", "text"}:
                raise ValueError("BEA_ATOM_SCHEMA_INVALID")
            if not isinstance(row["arguments"], list) or not all(
                isinstance(item, str) for item in row["arguments"]
            ):
                raise ValueError("BEA_ATOM_ARGUMENTS_INVALID")
            atom = FieldAtom(
                str(row["id"]),
                str(row["predicate"]),
                tuple(row["arguments"]),
                str(row["sort"]),
                str(row["text"]),
            )
            if not all((atom.atom_id, atom.predicate, atom.sort, atom.canonical_text)):
                raise ValueError("BEA_ATOM_INVALID")
            record_id = atom.atom_id
            atoms.append(atom)
        else:
            required = {"type", "id", "operator", "inputs", "outcome", "confidence", "weight"}
            if set(row) != required or row["operator"] not in {"asserts", "all_implies"}:
                raise ValueError("BEA_FACTOR_SCHEMA_INVALID")
            if not isinstance(row["inputs"], list):
                raise ValueError("BEA_FACTOR_INPUTS_INVALID")
            inputs = tuple(_literal(item) for item in row["inputs"])
            if len(inputs) > root.maximum_premises:
                raise ValueError("BEA_PREMISE_LIMIT_EXCEEDED")
            if (row["operator"] == "asserts" and inputs) or (
                row["operator"] == "all_implies" and not inputs
            ):
                raise ValueError("BEA_FACTOR_ARITY_INVALID")
            confidence, weight = float(row["confidence"]), float(row["weight"])
            if not 0 <= confidence <= 1 or not 0 <= weight <= 1:
                raise ValueError("BEA_FACTOR_WEIGHT_INVALID")
            record_id = str(row["id"])
            provenance_id = digest((source.source_sha256, span, "factor", record_id))
            factors.append(
                FieldFactor(
                    record_id,
                    str(row["operator"]),
                    inputs,
                    _literal(row["outcome"]),
                    source.source_id,
                    source.source_sha256,
                    source.source_id,
                    source.authority,
                    confidence,
                    weight,
                    source.reality_id,
                    source.scope_id,
                    source.valid_from,
                    source.valid_to,
                    provenance_id,
                )
            )
        provenance.append(
            Provenance(
                digest((source.source_sha256, span, row["type"], record_id)),
                source.source_id,
                source.source_sha256,
                str(row["type"]),
                record_id,
                span,
            )
        )

    if not atoms and not factors:
        raise ValueError("SOURCE_EMPTY")
    payload = (tuple(atoms), tuple(factors), tuple(provenance))
    return CompiledSource("compiled", *payload, (), compiler_sha, digest(payload))


def compile_language_proposal(
    source: SourceEnvelope, root: BEARoot, proposal: dict[str, Any]
) -> CompiledSource:
    """Validate a proposal against exact source spans; the proposal has no write authority."""
    if (
        not isinstance(proposal, dict)
        or set(proposal) != {"fingerprint", "records"}
        or not isinstance(proposal["fingerprint"], str)
        or len(proposal["fingerprint"]) != 64
        or not isinstance(proposal["records"], list)
    ):
        raise ValueError("BEA_DOCUMENT_PROPOSAL_INVALID")
    atoms, factors, provenance = [], [], []
    for item in proposal["records"]:
        if not isinstance(item, dict) or set(item) != {"record", "grounding"}:
            raise ValueError("BEA_DOCUMENT_PROPOSAL_INVALID")
        row, grounding = item["record"], item["grounding"]
        if not isinstance(grounding, dict) or set(grounding) != {
            "char_start",
            "char_end",
            "byte_start",
            "byte_end",
            "text",
        }:
            raise ValueError("BEA_DOCUMENT_GROUNDING_INVALID")
        span = SourceSpan(
            int(grounding["char_start"]),
            int(grounding["char_end"]),
            int(grounding["byte_start"]),
            int(grounding["byte_end"]),
            str(grounding["text"]),
        )
        span.validate(source)
        if not isinstance(row, dict) or row.get("type") not in {"atom", "factor"}:
            raise ValueError("BEA_RECORD_TYPE_INVALID")
        if row["type"] == "atom":
            if (
                set(row) != {"type", "id", "predicate", "arguments", "sort", "text"}
                or row["text"] != span.text
            ):
                raise ValueError("BEA_ATOM_SCHEMA_INVALID")
            atom = FieldAtom(
                str(row["id"]),
                str(row["predicate"]),
                tuple(row["arguments"]),
                str(row["sort"]),
                str(row["text"]),
            )
            atoms.append(atom)
            record_id = atom.atom_id
        else:
            if set(row) != {"type", "id", "operator", "inputs", "outcome", "confidence", "weight"}:
                raise ValueError("BEA_FACTOR_SCHEMA_INVALID")
            inputs = tuple(_literal(value) for value in row["inputs"])
            if (
                row["operator"] not in {"asserts", "all_implies"}
                or len(inputs) > root.maximum_premises
            ):
                raise ValueError("BEA_FACTOR_SCHEMA_INVALID")
            if (row["operator"] == "asserts" and inputs) or (
                row["operator"] == "all_implies" and not inputs
            ):
                raise ValueError("BEA_FACTOR_ARITY_INVALID")
            confidence, weight = float(row["confidence"]), float(row["weight"])
            if not 0 <= confidence <= 1 or not 0 <= weight <= 1:
                raise ValueError("BEA_FACTOR_WEIGHT_INVALID")
            record_id = str(row["id"])
            provenance_id = digest((source.source_sha256, span, "factor", record_id))
            factors.append(
                FieldFactor(
                    record_id,
                    str(row["operator"]),
                    inputs,
                    _literal(row["outcome"]),
                    source.source_id,
                    source.source_sha256,
                    source.source_id,
                    source.authority,
                    confidence,
                    weight,
                    source.reality_id,
                    source.scope_id,
                    source.valid_from,
                    source.valid_to,
                    provenance_id,
                )
            )
        provenance.append(
            Provenance(
                digest((source.source_sha256, span, row["type"], record_id)),
                source.source_id,
                source.source_sha256,
                str(row["type"]),
                record_id,
                span,
            )
        )
    if not atoms and not factors:
        raise ValueError("BEA_DOCUMENT_PROPOSAL_EMPTY")
    payload = (tuple(atoms), tuple(factors), tuple(provenance))
    compiler_sha = digest(
        ("parasite-bea-document-proposal/1", root.sha256, proposal["fingerprint"])
    )
    return CompiledSource("compiled", *payload, (), compiler_sha, digest((proposal, payload)))


def compile_request(
    value: dict[str, Any],
    *,
    root: BEARoot,
    request_id: str,
    session_id: str,
    generation_sha256: str,
) -> RequestProgram:
    required = {"schema", "target", "clamps", "scope_id", "valid_at", "policy", "maximum_sweeps"}
    if not isinstance(value, dict) or set(value) != required or value["schema"] != REQUEST_SCHEMA:
        raise ValueError("BEA_REQUEST_SCHEMA_INVALID")
    target = value["target"]
    if not isinstance(target, dict) or set(target) != {"predicate", "arguments", "sort"}:
        raise ValueError("BEA_REQUEST_TARGET_INVALID")
    if not isinstance(target["arguments"], list) or not all(
        isinstance(item, str) for item in target["arguments"]
    ):
        raise ValueError("BEA_REQUEST_TARGET_INVALID")
    clamps = value["clamps"]
    if not isinstance(clamps, list) or len(clamps) > 32:
        raise ValueError("BEA_REQUEST_CLAMPS_INVALID")
    policy_rows = value["policy"]
    if not isinstance(policy_rows, list):
        raise TypeError("BEA_REQUEST_POLICY_INVALID")
    policy: dict[str, Any] = {}
    for row in policy_rows:
        if not isinstance(row, dict) or set(row) != {"opcode", "value"}:
            raise ValueError("BEA_REQUEST_POLICY_INVALID")
        opcode, item = str(row["opcode"]), row["value"]
        if (
            opcode == "alternative_margin"
            and not 0 <= float(item) <= 0.5
            or opcode == "minimum_independent_sources"
            and not 1 <= int(item) <= 8
            or opcode == "source_multiplier"
            and (
                not isinstance(item, dict)
                or not item
                or any(
                    not isinstance(key, str) or not 0 <= float(amount) <= 2
                    for key, amount in item.items()
                )
            )
            or opcode == "disclose_opposition"
            and not isinstance(item, bool)
            or opcode
            not in {
                "alternative_margin",
                "minimum_independent_sources",
                "source_multiplier",
                "disclose_opposition",
            }
        ):
            raise ValueError("BEA_REQUEST_POLICY_INVALID")
        if opcode in policy:
            raise ValueError("BEA_REQUEST_POLICY_CONFLICT")
        policy[opcode] = item
    maximum_sweeps = int(value["maximum_sweeps"])
    if not 1 <= maximum_sweeps <= root.maximum_sweeps:
        raise ValueError("BEA_REQUEST_SWEEPS_INVALID")
    base = RequestProgram(
        "",
        request_id,
        root.tenant_id,
        root.reality_id,
        session_id,
        generation_sha256,
        TargetPattern(str(target["predicate"]), tuple(target["arguments"]), str(target["sort"])),
        tuple(_literal(item) for item in clamps),
        str(value["scope_id"]),
        None if value["valid_at"] is None else int(value["valid_at"]),
        tuple(sorted(policy.items())),
        maximum_sweeps,
    )
    return RequestProgram(
        digest(base.payload()),
        *tuple(
            getattr(base, field)
            for field in (
                "request_id",
                "tenant_id",
                "reality_id",
                "session_id",
                "pinned_generation_sha256",
                "target",
                "clamps",
                "scope_id",
                "valid_at",
                "policy",
                "maximum_sweeps",
            )
        ),
    )
