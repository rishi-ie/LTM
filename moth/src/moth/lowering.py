"""Lower grounded Moth programs into unchanged Parasite v19 contracts."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from parasite_v1.bea.contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    FieldGeneration,
    Provenance,
    RequestProgram,
    SignedLiteral,
    TargetPattern,
)
from parasite_v1.contracts import SourceSpan
from parasite_v1.contracts import digest as parasite_digest

from .contracts import GroundedProgram
from .grounding import atom_key
from .hashing import digest


def _atom(predicate: str, arguments: tuple[str, ...], sort: str = "Prop") -> FieldAtom:
    atom_id = digest((predicate, arguments, sort), "moth/bea-atom/1")
    return FieldAtom(atom_id, predicate, arguments, sort, atom_key(predicate, arguments))


def lower_program(
    program: GroundedProgram,
    artifacts: list[dict[str, Any]],
    moth_request: Any,
    bea_root: BEARoot,
    compiler_sha256: str,
) -> tuple[FieldGeneration, RequestProgram, dict[str, str]]:
    source_map = {item["source"]["source_id"]: item["source"] for item in artifacts}
    atoms: dict[str, FieldAtom] = {}
    hypothesis_atoms: dict[str, str] = {}
    provenance: list[Provenance] = []
    factors: list[FieldFactor] = []
    evidence_text: dict[str, str] = {}

    def add_atom(value: FieldAtom) -> str:
        atoms.setdefault(value.atom_id, value)
        return value.atom_id


    for hypothesis in program.predicates:
        atom_id = add_atom(_atom(hypothesis.predicate, hypothesis.arguments))
        hypothesis_atoms[hypothesis.hypothesis_id] = atom_id
        source = source_map[hypothesis.source_id]
        text = source["text"][hypothesis.char_start : hypothesis.char_end]
        byte_start = len(source["text"][: hypothesis.char_start].encode("utf-8"))
        byte_end = len(source["text"][: hypothesis.char_end].encode("utf-8"))
        span = SourceSpan(
            hypothesis.char_start,
            hypothesis.char_end,
            byte_start,
            byte_end,
            text,
        )
        provenance_id = digest((hypothesis.hypothesis_id, source["source_sha256"]), "moth/provenance/1")
        provenance.append(
            Provenance(
                provenance_id,
                hypothesis.source_id,
                source["source_sha256"],
                "predicate_hypothesis",
                hypothesis.hypothesis_id,
                span,
            )
        )
        evidence_text[provenance_id] = text
        factor = FieldFactor(
            digest(("asserts", hypothesis.hypothesis_id), "moth/bea-factor/1"),
            "asserts",
            (),
            SignedLiteral(atom_id, 1),
            hypothesis.source_id,
            source["source_sha256"],
            hypothesis.independent_source_key,
            hypothesis.authority,
            hypothesis.confidence,
            1.0,
            source["reality_id"],
            source["scope_id"],
            source.get("valid_from"),
            source.get("valid_to"),
            provenance_id,
        )
        factors.append(factor)

    derived_atoms: dict[str, str] = {}
    for canonical in program.derived_atoms:
        predicate, raw = canonical.split("(", 1)
        arguments = tuple(item for item in raw[:-1].split(",") if item)
        derived_atoms[canonical] = add_atom(_atom(predicate, arguments))

    dimension_source_sha = digest(program.dimension_ids, "moth/dimension-source/1")
    dimension_span = SourceSpan(0, 1, 0, 1, "D")
    for rule in program.rules:
        outcome_id = derived_atoms[rule.outcome]
        inputs = tuple(
            SignedLiteral(hypothesis_atoms[item] if item in hypothesis_atoms else derived_atoms[item], 1)
            for item in rule.premises
        )
        provenance_id = digest((rule.rule_id, program.program_sha256), "moth/provenance/1")
        provenance.append(
            Provenance(
                provenance_id,
                f"dimension:{program.dimension_ids[0]}",
                dimension_source_sha,
                "grounded_rule",
                rule.rule_id,
                dimension_span,
            )
        )
        factors.append(
            FieldFactor(
                digest(("rule", rule.rule_id), "moth/bea-factor/1"),
                "all_implies",
                inputs,
                SignedLiteral(outcome_id, 1),
                f"dimension:{program.dimension_ids[0]}",
                dimension_source_sha,
                f"dimension:{program.dimension_ids[0]}",
                1.0,
                1.0,
                rule.weight,
                bea_root.reality_id,
                "global",
                None,
                None,
                provenance_id,
            )
        )

    decisions = {}
    for value in ("approve", "request_changes", "reject", "unknown"):
        decisions[value] = add_atom(_atom("decision", (program.target_serial, value), "Decision"))
    eligibility = add_atom(_atom("eligible_for_approval", (program.target_serial,)))

    for value, weight, evidence_ids in program.decision_support:
        # Grounding has already established the bounded clause. The categorical weight is a
        # support assertion, not another confidence multiplier over source-authority activation.
        # Evidence IDs remain sealed in the factor identity and grounded-program lineage.
        inputs: tuple[SignedLiteral, ...] = ()
        operator = "asserts"
        provenance_id = digest((program.program_sha256, value), "moth/provenance/1")
        provenance.append(
            Provenance(
                provenance_id,
                f"dimension:{program.dimension_ids[0]}",
                dimension_source_sha,
                "decision_support",
                f"decision:{value}",
                dimension_span,
            )
        )
        factors.append(
            FieldFactor(
                digest(("decision", value, evidence_ids), "moth/bea-factor/1"),
                operator,
                inputs,
                SignedLiteral(decisions[value], 1),
                f"dimension:{program.dimension_ids[0]}",
                dimension_source_sha,
                f"dimension:{program.dimension_ids[0]}",
                1.0,
                1.0,
                weight,
                bea_root.reality_id,
                "global",
                None,
                None,
                provenance_id,
            )
        )

    # Conflict opposition is deliberately intermediate, never a negative target decision.
    for conflict in program.conflicts:
        provenance_id = digest((conflict, "eligibility-opposition"), "moth/provenance/1")
        provenance.append(
            Provenance(
                provenance_id,
                f"dimension:{program.dimension_ids[0]}",
                dimension_source_sha,
                "generic_conflict_opposition",
                conflict,
                dimension_span,
            )
        )
        factors.append(
            FieldFactor(
                digest((conflict, "eligibility-opposition"), "moth/bea-factor/1"),
                "all_implies",
                (SignedLiteral(derived_atoms[conflict], 1),),
                SignedLiteral(eligibility, -1),
                f"dimension:{program.dimension_ids[0]}",
                dimension_source_sha,
                f"dimension:{program.dimension_ids[0]}",
                1.0,
                1.0,
                1.0,
                bea_root.reality_id,
                "global",
                None,
                None,
                provenance_id,
            )
        )

    if len(atoms) > 512 or len(factors) > 1024:
        raise ValueError("MOTH_PROGRAM_RESOURCE_LIMIT")
    source_groups: dict[str, list[str]] = {}
    for factor in factors:
        source_groups.setdefault(factor.independent_source_key, []).append(factor.source_id)
    base_field = FieldGeneration(
        "",
        None,
        bea_root.sha256,
        compiler_sha256,
        tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
        tuple(sorted(factors, key=lambda item: item.factor_id)),
        (("moth_program_sha256", program.program_sha256),),
        tuple(sorted(provenance, key=lambda item: item.provenance_id)),
        tuple((key, tuple(sorted(set(values)))) for key, values in sorted(source_groups.items())),
        tuple(sorted(source_map)),
        (),
    )
    field = replace(base_field, generation_sha256=parasite_digest(base_field.payload()))
    base_request = RequestProgram(
        "",
        moth_request.request_id,
        bea_root.tenant_id,
        bea_root.reality_id,
        moth_request.session_id,
        field.generation_sha256,
        TargetPattern("decision", (program.target_serial, "?answer"), "Decision"),
        (),
        moth_request.scope_id,
        None,
        (("alternative_margin", 0.05), ("minimum_independent_sources", 1)),
        64,
    )
    request = replace(base_request, request_sha256=parasite_digest(base_request.payload()))
    return field, request, evidence_text


def field_from_json(value: dict[str, Any]) -> FieldGeneration:
    from parasite_v1.bea.contracts import OpaqueEvidence

    atoms = tuple(FieldAtom(**item) for item in value["atoms"])
    provenance = tuple(
        Provenance(
            item["provenance_id"],
            item["source_id"],
            item["source_sha256"],
            item["record_type"],
            item["record_id"],
            SourceSpan(**item["span"]),
        )
        for item in value["provenance"]
    )
    factors = tuple(
        FieldFactor(
            item["factor_id"],
            item["operator"],
            tuple(SignedLiteral(**literal) for literal in item["inputs"]),
            SignedLiteral(**item["outcome"]),
            item["source_id"],
            item["source_sha256"],
            item["independent_source_key"],
            item["authority"],
            item["confidence"],
            item["base_weight"],
            item["reality_id"],
            item["scope_id"],
            item["valid_from"],
            item["valid_to"],
            item["provenance_id"],
        )
        for item in value["factors"]
    )
    return FieldGeneration(
        value["generation_sha256"], value["parent_sha256"], value["root_sha256"],
        value["compiler_sha256"], atoms, factors,
        tuple((item[0], item[1]) for item in value["contexts"]), provenance,
        tuple((item[0], tuple(item[1])) for item in value["source_groups"]),
        tuple(value["active_source_ids"]), tuple(value["tombstoned_source_ids"]),
        tuple(OpaqueEvidence(**item) for item in value.get("opaque_evidence", [])), (),
    )


def request_from_json(value: dict[str, Any]) -> RequestProgram:
    return RequestProgram(
        value["request_sha256"], value["request_id"], value["tenant_id"], value["reality_id"],
        value["session_id"], value["pinned_generation_sha256"], TargetPattern(**value["target"]),
        tuple(SignedLiteral(**item) for item in value["clamps"]), value["scope_id"], value["valid_at"],
        tuple((item[0], item[1]) for item in value["policy"]), value["maximum_sweeps"],
    )
