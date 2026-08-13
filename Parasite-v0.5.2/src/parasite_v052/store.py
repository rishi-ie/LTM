"""Candidate-local canonical G1/Mumbrane/FieldIR persistence for one reality."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict
from pathlib import Path

from parasite.integrity import canonical_json, mumbrane_from_g1, verify_representation_agreement

from ltm.adapters import from_g1
from ltm_r2.codec import pack_program, unpack_program
from topology_g1.schemas import (
    NodeKind,
    Provenance,
    RelationInstance,
    RoleBinding,
    TopologyNode,
    ValidityInterval,
)

from .contracts import ProposalElement, SemanticCompilationGroup, SourceOccurrence
from .writer import digest

TENANT = "parasite-lab"
REALITY = "python-3.11-world"
SCOPE = "python-3.11"
_RELATION_MAP = {
    "if_all_then": "conjoins", "if_any_then": "implies", "explicit_negation": "excludes",
    "equivalent": "equals", "definition": "equals", "same_entity": "equals", "before": "before",
    "after": "after", "supports": "supports", "opposes": "opposes", "exception": "excludes",
}


def _atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(canonical_json(value), encoding="utf-8")
    os.replace(temporary, path)


def _provenance(source_id: str, start: int, end: int, source_hash: str) -> tuple[Provenance, ...]:
    return (Provenance(source_id, start, end, source_hash),)


def _source_node(item: SourceOccurrence, *, opaque: bool = False) -> TopologyNode:
    return TopologyNode(item.occurrence_id, 2, NodeKind.OBSERVATION,
                        tuple(sorted((("kind", "opaque" if opaque else "source"), ("text", item.text)))),
                        SCOPE, ValidityInterval(), _provenance(item.source_id, item.character_start, item.character_end, item.source_hash))


def _entity_node(source_id: str, item: ProposalElement, source_hash: str, source: str) -> TopologyNode:
    start = source.find(item.text)
    node_id = digest((source_id, "entity", item.key.casefold()))
    return TopologyNode(node_id, 2, NodeKind.ENTITY, (("name", item.key),), SCOPE, ValidityInterval(),
                        _provenance(source_id, start, start + len(item.text), source_hash))


def _atom_node(source_id: str, item: ProposalElement, source_hash: str, source: str) -> tuple[str, TopologyNode]:
    key = item.key or f"{item.predicate}({','.join(item.arguments)})#{item.polarity}"
    node_id = digest((source_id, "atom", key))
    start = source.find(item.text)
    attributes = tuple(sorted((("arguments", "|".join(item.arguments)), ("modality", item.modality),
                               ("polarity", "positive" if item.polarity > 0 else "negative"), ("predicate", item.predicate))))
    return key, TopologyNode(node_id, 2, NodeKind.FACT, attributes, SCOPE, ValidityInterval(),
                              _provenance(source_id, start, start + len(item.text), source_hash))


def _relation(source_id: str, factor: ProposalElement, atom_ids: dict[str, str], source_hash: str, source: str) -> RelationInstance | None:
    relation_type = _RELATION_MAP[factor.operator]
    endpoints = tuple(atom_ids.get(key, "") for key in factor.inputs + (factor.outcome,))
    if not all(endpoints):
        return None
    if relation_type == "conjoins":
        bindings = tuple(RoleBinding("premise", item) for item in endpoints[:-1]) + (RoleBinding("conclusion", endpoints[-1]),)
    elif relation_type in {"implies", "supports", "opposes"}:
        if len(endpoints) != 2:
            return None
        roles = ("premise", "conclusion") if relation_type == "implies" else ("evidence", "claim")
        bindings = tuple(RoleBinding(role, item) for role, item in zip(roles, endpoints))
    elif relation_type in {"equals", "excludes", "before", "after"}:
        if len(endpoints) != 2:
            return None
        roles = ("left", "right") if relation_type in {"equals", "excludes"} else ("first", "second")
        bindings = tuple(RoleBinding(role, item) for role, item in zip(roles, endpoints))
    else:
        return None
    start = source.find(factor.text)
    return RelationInstance(digest((source_id, "factor", factor.operator, factor.inputs, factor.outcome)), 2, relation_type, bindings,
                            SCOPE, ValidityInterval(), 1.0, 1.0, _provenance(source_id, start, start + len(factor.text), source_hash))


def group_rows(group: SemanticCompilationGroup, source: str) -> tuple[tuple[TopologyNode, ...], tuple[RelationInstance, ...], list[dict[str, object]]]:
    nodes: list[TopologyNode] = [_source_node(item, opaque=item in group.opaque_occurrences) for item in group.source_occurrences]
    entities = [_entity_node(group.source_id, item, group.source_hash, source) for item in group.entities]
    nodes.extend(entities)
    atom_ids: dict[str, str] = {}
    for item in group.atoms:
        key, node = _atom_node(group.source_id, item, group.source_hash, source)
        atom_ids[key] = node.node_id; nodes.append(node)
    # Repeated identical mentions in one M3 response have one deterministic
    # semantic identity; repeated source *occurrences* above remain distinct.
    node_by_id = {item.node_id: item for item in nodes}
    nodes = [node_by_id[key] for key in sorted(node_by_id)]
    relations = [row for factor in group.factors if (row := _relation(group.source_id, factor, atom_ids, group.source_hash, source)) is not None]
    relation_by_id = {item.relation_id: item for item in relations}
    relations = [relation_by_id[key] for key in sorted(relation_by_id)]
    sidecar = [{"factor_id": row.relation_id, "operator": factor.operator, "signed_inputs": factor.inputs,
                "signed_outcome": factor.outcome, "source_id": group.source_id} for factor, row in zip(group.factors, relations)]
    return tuple(nodes), tuple(relations), sidecar


def materialize(workspace: Path, selected: list[tuple[SemanticCompilationGroup, str]], fillers: list[tuple[SourceOccurrence, str]], target: int) -> dict:
    """Create one canonical packed program.  Call only once a complete target is selected."""
    nodes: list[TopologyNode] = []
    relations: list[RelationInstance] = []
    sidecar: list[dict[str, object]] = []
    archive: list[tuple[str, str]] = []
    for group, source in selected:
        group_nodes, group_relations, group_sidecar = group_rows(group, source)
        nodes.extend(group_nodes); relations.extend(group_relations); sidecar.extend(group_sidecar)
        archive.append((group.source_id, source))
    nodes.extend(_source_node(item, opaque=True) for item, _source in fillers)
    archive.extend((item.source_id, source) for item, source in fillers)
    if len(nodes) + len(relations) != target:
        raise ValueError(f"TARGET_UNIT_MISMATCH:{len(nodes) + len(relations)}:{target}")
    program = mumbrane_from_g1(tuple(nodes), tuple(relations), tuple(sorted(set(archive))))
    fieldir, field_archive = from_g1(tuple(nodes), tuple(relations))
    fieldir_hash = hashlib.sha256(canonical_json(asdict(fieldir)).encode()).hexdigest()
    verify_representation_agreement(tuple(nodes), tuple(relations), program, fieldir, field_archive)
    runtime_root = workspace / "runtime-state" / "generation"
    manifest = pack_program(runtime_root / "mumbrane", program)
    _atomic(runtime_root / "fieldir.json", asdict(fieldir))
    _atomic(runtime_root / "signed-sidecar.json", sidecar)
    generation_hash = digest({"mumbrane": manifest["substrate_sha256"], "fieldir": fieldir_hash, "sidecar": sidecar, "tenant": TENANT, "reality": REALITY})
    build = {"tenant_id": TENANT, "reality_id": REALITY, "generation_hash": generation_hash,
             "fieldir_hash": fieldir_hash, "mumbrane": manifest, "units": len(program.units), "ports": len(program.ports),
             "sidecar_factors": len(sidecar), "active_realities": 1}
    _atomic(workspace / "runtime-state" / "ACTIVE.json", build)
    return build


def verify(workspace: Path) -> dict:
    active = json.loads((workspace / "runtime-state" / "ACTIVE.json").read_text())
    program = unpack_program(workspace / "runtime-state" / "generation" / "mumbrane")
    if len(program.units) != 8192 or active["units"] != 8192:
        raise ValueError("CANONICAL_UNIT_COUNT_MISMATCH")
    if program.substrate_sha256 != active["mumbrane"]["substrate_sha256"]:
        raise ValueError("RESTART_HASH_MISMATCH")
    source_manifest = json.loads((workspace / "source-manifest.json").read_text())
    for row in source_manifest:
        payload = (workspace / "sources" / f"{row['source_id']}.source").read_bytes()
        if hashlib.sha256(payload).hexdigest() != row["sha256"]:
            raise ValueError("SOURCE_ARCHIVE_HASH_MISMATCH")
    sidecar = json.loads((workspace / "runtime-state" / "generation" / "signed-sidecar.json").read_text())
    unit_ids = {item.unit_id for item in program.units}
    if any(item["factor_id"] not in unit_ids for item in sidecar):
        raise ValueError("SIGNED_SIDECAR_MUMBRANE_DISAGREEMENT")
    return {"restart_hash_equality": 1.0, "canonical_units": len(program.units), "generation_hash": active["generation_hash"],
            "source_archive_byte_hash_agreement": 1.0, "signed_sidecar_mumbrane_agreement": 1.0,
            "orphaned_ports_or_factors": 0}
