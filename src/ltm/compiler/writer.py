"""Canonical G1-to-Mumbrane writer shared by compiler consumers."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass
from typing import Any

from ltm_r2.codebook import CLASS_CODES, NODE_CODES, OPERATOR_CODES, ROLE_CODES, feature_mask
from ltm_r2.codec import make_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbranePort, MumbraneUnit
from topology_g1.registry import validate_relation


def plain(value: Any) -> Any:
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [plain(item) for item in value]
    return value


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def mumbrane_from_g1(nodes: tuple, relations: tuple, source_archive: tuple[tuple[str, str], ...]):
    node_map = {node.node_id: node for node in nodes}
    if len(node_map) != len(nodes):
        raise ValueError("DUPLICATE_NODE_ID")
    for relation in relations:
        validate_relation(relation, node_map)
    ordered_nodes = tuple(sorted(nodes, key=lambda item: item.node_id))
    ordered_relations = tuple(sorted(relations, key=lambda item: item.relation_id))
    unit_ids = [item.node_id for item in ordered_nodes] + [item.relation_id for item in ordered_relations]
    indexes = {identity: position for position, identity in enumerate(unit_ids)}
    ports = []
    units = []
    mask = feature_mask("content", "operator", "role", "context", "provenance", "identity", "integrity")
    for node in ordered_nodes:
        units.append(MumbraneUnit(node.node_id, MUMBRANE_SCHEMA, CLASS_CODES["content"], NODE_CODES[node.kind.value], mask, len(ports), 0, 0, 0, None, 1.0, 0, digest(("node", node))))
    for relation in ordered_relations:
        start = len(ports)
        source_index = indexes[relation.relation_id]
        for ordinal, binding in enumerate(relation.arguments):
            ports.append(MumbranePort(source_index, ROLE_CODES[binding.role], ordinal, indexes[binding.node_id]))
        units.append(MumbraneUnit(relation.relation_id, MUMBRANE_SCHEMA, CLASS_CODES["operator"], OPERATOR_CODES[relation.relation_type], mask, start, len(relation.arguments), 0, 0, None, 1.0, 0, digest(("relation", relation))))
    return make_program(tuple(units), tuple(ports), (), (), (), tuple(unit_ids), source_archive)

