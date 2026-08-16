"""Deterministic sentence boundary and semantic-IR conversion for v19."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from ..contracts import SourceEnvelope, SourceSpan, digest
from .compiler import CompiledSource
from .contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    OpaqueEvidence,
    Provenance,
    SignedLiteral,
)

ENTITY_TYPES = {"entity", "concept", "event", "operation", "value"}
OBJECT_TYPES = ENTITY_TYPES | {"property", "time"}
CLASSIFICATIONS = {"declarative", "conditional", "definition", "negated", "context", "ambiguous"}
RECORD_KINDS = {"fact", "negated_fact", "definition", "rule"}
RELATION = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*\Z")


@dataclass(frozen=True, slots=True)
class SentenceUnit:
    sentence_id: str
    region_kind: str
    char_start: int
    char_end: int
    text: str


def _sentence_id(source: SourceEnvelope, start: int, end: int, text: str) -> str:
    return f"s_{digest((source.source_sha256, start, end, text))[:32]}"


def _sentences(source: SourceEnvelope, kind: str, start: int, text: str) -> list[SentenceUnit]:
    if kind not in {"prose", "list_item", "block_quote"}:
        end = start + len(text)
        return [SentenceUnit(_sentence_id(source, start, end, text), kind, start, end, text)]
    rows = []
    for match in re.finditer(r"[^.!?]+(?:[.!?]+(?=\s|$)|$)", text, re.DOTALL):
        left = len(match.group()) - len(match.group().lstrip())
        right = len(match.group().rstrip())
        item_start, item_end = start + match.start() + left, start + match.start() + right
        if item_start >= item_end:
            continue
        value = source.text[item_start:item_end]
        rows.append(SentenceUnit(
            _sentence_id(source, item_start, item_end, value), kind,
            item_start, item_end, value,
        ))
    return rows


def segment_markdown(source: SourceEnvelope) -> tuple[SentenceUnit, ...]:
    """Classify Markdown regions and identify exact source-bound sentences."""
    text = source.text
    lines = text.splitlines(keepends=True)
    rows: list[SentenceUnit] = []
    offset = 0
    paragraph_start: int | None = None
    paragraph_parts: list[str] = []
    fenced = False
    fence_start = 0
    fence_parts: list[str] = []
    metadata = bool(lines and lines[0].strip() == "---")

    def flush_paragraph() -> None:
        nonlocal paragraph_start, paragraph_parts
        if paragraph_start is not None:
            value = "".join(paragraph_parts).rstrip("\r\n")
            rows.extend(_sentences(source, "prose", paragraph_start, value))
        paragraph_start, paragraph_parts = None, []

    for line_index, line in enumerate(lines):
        stripped = line.strip()
        if fenced:
            fence_parts.append(line)
            if stripped.startswith("```") and len(fence_parts) > 1:
                value = "".join(fence_parts).rstrip("\r\n")
                rows.extend(_sentences(source, "fenced_code", fence_start, value))
                fenced, fence_parts = False, []
            offset += len(line)
            continue
        if stripped.startswith("```"):
            flush_paragraph()
            fenced, fence_start, fence_parts = True, offset, [line]
            offset += len(line)
            continue
        if metadata:
            flush_paragraph()
            kind = "metadata"
            value = line.rstrip("\r\n")
            rows.extend(_sentences(source, kind, offset, value))
            if line_index and stripped == "---":
                metadata = False
            offset += len(line)
            continue
        if not stripped:
            flush_paragraph()
            offset += len(line)
            continue
        if line.lstrip().startswith("#"):
            flush_paragraph()
            rows.extend(_sentences(source, "heading", offset, line.rstrip("\r\n")))
        elif re.match(r"\s*(?:[-+*]|\d+[.)])\s+", line):
            flush_paragraph()
            rows.extend(_sentences(source, "list_item", offset, line.rstrip("\r\n")))
        elif re.match(r"\s*>\s?", line):
            flush_paragraph()
            rows.extend(_sentences(source, "block_quote", offset, line.rstrip("\r\n")))
        else:
            if paragraph_start is None:
                paragraph_start = offset
            paragraph_parts.append(line)
        offset += len(line)
    flush_paragraph()
    if fenced:
        value = "".join(fence_parts).rstrip("\r\n")
        rows.extend(_sentences(source, "fenced_code", fence_start, value))
    return tuple(rows)


def context_for(units: tuple[SentenceUnit, ...], index: int) -> tuple[str, ...]:
    candidates = [item.text for item in units if item.region_kind not in {"heading", "fenced_code", "metadata"}]
    target = units[index].text
    try:
        position = candidates.index(target)
    except ValueError:
        return ()
    return tuple(candidates[max(0, position - 2):position] + candidates[position + 1:position + 3])


def _normalized(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = " ".join(value.casefold().split())
    return re.sub(r"^(?:the|a|an)\s+", "", value)


def _entity(value: Any, types: set[str], sentence: str, glossary: dict[str, str]) -> tuple[str, str, str]:
    if not isinstance(value, dict) or set(value) != {"type", "canonical_name", "surface_form"}:
        raise ValueError("BEA_SEMANTIC_ENTITY_SCHEMA_INVALID")
    entity_type = value["type"]
    canonical_name, surface = value["canonical_name"], value["surface_form"]
    if entity_type not in types or not isinstance(canonical_name, str) or not canonical_name:
        raise ValueError("BEA_SEMANTIC_ENTITY_SCHEMA_INVALID")
    if not isinstance(surface, str) or not surface:
        raise ValueError("BEA_SEMANTIC_SURFACE_INVALID")
    if surface not in sentence and glossary.get(surface.casefold()) != _normalized(canonical_name):
        raise ValueError("BEA_SEMANTIC_SURFACE_UNGROUNDED")
    return entity_type, _normalized(canonical_name), surface


def _clause(
    value: Any, sentence: SentenceUnit, glossary: dict[str, str], *, condition: bool = False
) -> tuple[tuple[str, str, str], tuple[str, str, str], str, int]:
    expected = {"subject", "relation", "object", "polarity"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("BEA_SEMANTIC_CLAUSE_SCHEMA_INVALID")
    relation = value["relation"]
    polarity = value["polarity"]
    if not isinstance(relation, str) or RELATION.fullmatch(relation) is None:
        raise ValueError("BEA_SEMANTIC_RELATION_INVALID")
    if polarity not in {-1, 1}:
        raise ValueError("BEA_SEMANTIC_POLARITY_INVALID")
    return (
        _entity(value["subject"], ENTITY_TYPES, sentence.text, glossary),
        _entity(value["object"], OBJECT_TYPES, sentence.text, glossary),
        relation,
        polarity,
    )


def validate_semantic_proposal(
    value: Any, sentence: SentenceUnit, glossary: dict[str, str]
) -> tuple[tuple[dict[str, Any], ...], tuple[tuple[str, str], ...]]:
    required = {"sentence_id", "classification", "records", "aliases", "reason"}
    if not isinstance(value, dict) or set(value) != required:
        raise ValueError("BEA_SEMANTIC_PROPOSAL_SCHEMA_INVALID")
    if value["sentence_id"] != sentence.sentence_id:
        raise ValueError("BEA_SEMANTIC_SENTENCE_ID_MISMATCH")
    if value["classification"] not in CLASSIFICATIONS:
        raise ValueError("BEA_SEMANTIC_CLASSIFICATION_INVALID")
    if not isinstance(value["records"], list) or not isinstance(value["aliases"], list):
        raise TypeError("BEA_SEMANTIC_PROPOSAL_SCHEMA_INVALID")
    if value["classification"] in {"context", "ambiguous"} and value["records"]:
        raise ValueError("BEA_SEMANTIC_NONEXECUTABLE_RECORD_FORBIDDEN")
    aliases = []
    for alias in value["aliases"]:
        if not isinstance(alias, dict) or set(alias) != {"surface_form", "canonical_name", "status"}:
            raise ValueError("BEA_SEMANTIC_ALIAS_SCHEMA_INVALID")
        if alias["status"] not in {"resolved", "ambiguous"}:
            raise ValueError("BEA_SEMANTIC_ALIAS_SCHEMA_INVALID")
        if alias["status"] == "ambiguous" and value["records"]:
            raise ValueError("BEA_SEMANTIC_AMBIGUOUS_ALIAS_EXECUTABLE")
        if alias["status"] == "resolved":
            aliases.append((alias["surface_form"].casefold(), _normalized(alias["canonical_name"])))
    local_glossary = {**glossary, **dict(aliases)}
    records = []
    for record in value["records"]:
        expected = {"kind", "subject", "relation", "object", "polarity", "conditions", "evidence_text"}
        if not isinstance(record, dict) or set(record) != expected:
            raise ValueError("BEA_SEMANTIC_RECORD_SCHEMA_INVALID")
        if record["kind"] not in RECORD_KINDS or not isinstance(record["conditions"], list):
            raise ValueError("BEA_SEMANTIC_RECORD_SCHEMA_INVALID")
        evidence = record["evidence_text"]
        if not isinstance(evidence, str) or not evidence or evidence not in sentence.text:
            raise ValueError("BEA_SEMANTIC_EVIDENCE_INVALID")
        if sentence.text.count(evidence) != 1:
            raise ValueError("BEA_SEMANTIC_EVIDENCE_AMBIGUOUS")
        if record["kind"] == "rule" and not record["conditions"]:
            raise ValueError("BEA_SEMANTIC_RULE_PREMISE_REQUIRED")
        if record["kind"] != "rule" and record["conditions"]:
            raise ValueError("BEA_SEMANTIC_FACT_CONDITION_FORBIDDEN")
        subject, obj, relation, polarity = _clause({
            key: record[key] for key in ("subject", "relation", "object", "polarity")
        }, sentence, local_glossary)
        conditions = tuple(
            _clause(item, sentence, local_glossary, condition=True)
            for item in record["conditions"]
        )
        if record["kind"] == "negated_fact" and polarity != -1:
            raise ValueError("BEA_SEMANTIC_NEGATION_POLARITY_INVALID")
        records.append({
            "kind": record["kind"], "subject": subject, "object": obj,
            "relation": relation, "polarity": polarity, "conditions": conditions,
            "evidence": evidence,
        })
    return tuple(records), tuple(aliases)


def compile_semantic_records(
    source: SourceEnvelope,
    root: BEARoot,
    units: tuple[SentenceUnit, ...],
    proposals: tuple[dict[str, Any] | None, ...],
    *,
    fingerprint: str,
    response_sha256s: tuple[str, ...],
) -> dict[str, Any]:
    atoms: dict[str, FieldAtom] = {}
    factors: dict[str, FieldFactor] = {}
    provenance: dict[str, Provenance] = {}
    opaque: list[OpaqueEvidence] = []
    accepted_spans: list[SourceSpan] = []
    rejected: list[str] = []
    glossary: dict[str, str] = {}

    def atom_for(clause: tuple[tuple[str, str, str], tuple[str, str, str], str, int]) -> tuple[FieldAtom, int]:
        subject, obj, relation, polarity = clause
        arguments = (f"{subject[0]}:{subject[1]}", f"{obj[0]}:{obj[1]}")
        key = (subject[0], subject[1], relation, obj[0], obj[1], "Prop")
        atom_id = f"a_{digest(('bea-semantic-atom/1', key))[:32]}"
        atom = FieldAtom(atom_id, relation, arguments, "Prop", f"{relation}({', '.join(arguments)})")
        atoms.setdefault(atom_id, atom)
        return atom, polarity

    for index, (unit, proposal) in enumerate(zip(units, proposals)):
        if proposal is None:
            span = SourceSpan(
                unit.char_start, unit.char_end,
                len(source.text[:unit.char_start].encode()),
                len(source.text[:unit.char_end].encode()), unit.text,
            )
            opaque.append(OpaqueEvidence(source.source_id, source.source_sha256, span, unit.region_kind))
            continue
        try:
            records, aliases = validate_semantic_proposal(proposal, unit, glossary)
            glossary.update(aliases)
        except (TypeError, ValueError) as exc:
            rejected.append(f"sentence:{index}:{exc}")
            records = ()
        if not records:
            span = SourceSpan(
                unit.char_start, unit.char_end,
                len(source.text[:unit.char_start].encode()),
                len(source.text[:unit.char_end].encode()), unit.text,
            )
            opaque.append(OpaqueEvidence(source.source_id, source.source_sha256, span, "NON_EXECUTABLE_SENTENCE"))
            continue
        for record in records:
            evidence = record["evidence"]
            relative = unit.text.index(evidence)
            start, end = unit.char_start + relative, unit.char_start + relative + len(evidence)
            span = SourceSpan(
                start, end, len(source.text[:start].encode()), len(source.text[:end].encode()), evidence,
            )
            span.validate(source)
            outcome_atom, outcome_polarity = atom_for((
                record["subject"], record["object"], record["relation"], record["polarity"],
            ))
            conditions = tuple(atom_for(item) for item in record["conditions"])
            inputs = tuple(SignedLiteral(atom.atom_id, polarity) for atom, polarity in conditions)
            outcome = SignedLiteral(outcome_atom.atom_id, outcome_polarity)
            operator = "all_implies" if record["kind"] == "rule" else "asserts"
            factor_id = f"f_{digest(('bea-semantic-factor/1', source.source_sha256, span, operator, inputs, outcome))[:32]}"
            factor_provenance = digest((source.source_sha256, span, "factor", factor_id))
            factors[factor_id] = FieldFactor(
                factor_id, operator, inputs, outcome, source.source_id, source.source_sha256,
                source.source_id, source.authority, 1.0, 1.0, source.reality_id,
                source.scope_id, source.valid_from, source.valid_to, factor_provenance,
            )
            provenance[factor_provenance] = Provenance(
                factor_provenance, source.source_id, source.source_sha256, "factor", factor_id, span,
            )
            for atom, _ in (*conditions, (outcome_atom, outcome_polarity)):
                provenance_id = digest((source.source_sha256, span, "atom", atom.atom_id))
                provenance[provenance_id] = Provenance(
                    provenance_id, source.source_id, source.source_sha256, "atom", atom.atom_id, span,
                )
            accepted_spans.append(span)
            for entity in (record["subject"], record["object"]):
                glossary[entity[2].casefold()] = entity[1]
    atom_rows = tuple(sorted(atoms.values(), key=lambda item: item.atom_id))
    factor_rows = tuple(sorted(factors.values(), key=lambda item: item.factor_id))
    provenance_rows = tuple(sorted(provenance.values(), key=lambda item: item.provenance_id))
    opaque_rows = tuple(sorted(opaque, key=lambda item: (item.span.char_start, item.span.char_end)))
    disposition = "compiled" if factor_rows and not opaque_rows else "partially_understood" if factor_rows else "opaque_preserved"
    compiler_sha = digest(("bea-semantic-compiler/1", root.sha256, fingerprint))
    compiled = CompiledSource(
        disposition, atom_rows, factor_rows, provenance_rows, opaque_rows,
        compiler_sha, digest((fingerprint, atom_rows, factor_rows, provenance_rows, opaque_rows)),
    )
    return {
        "compiled": compiled,
        "accepted_spans": tuple(accepted_spans),
        "opaque_spans": tuple(item.span for item in opaque_rows),
        "rejected": tuple(rejected),
        "glossary": tuple(sorted(glossary.items())),
        "response_sha256s": response_sha256s,
    }
