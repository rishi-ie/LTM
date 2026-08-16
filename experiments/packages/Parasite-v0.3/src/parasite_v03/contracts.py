"""Serialization boundaries owned by the separate Parasite 0.3 instance."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from typing import Any

from topology_g1.schemas import (
    NodeKind,
    Provenance,
    RelationInstance,
    RoleBinding,
    TopologyNode,
    ValidityInterval,
)


def plain(value: Any) -> Any:
    if is_dataclass(value):
        return plain(asdict(value))
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in sorted(value.items())}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [plain(item) for item in value]
    return value


def canonical(value: Any) -> str:
    return json.dumps(plain(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def node_from(value: dict[str, Any]) -> TopologyNode:
    validity = value["validity"]
    return TopologyNode(
        value["node_id"],
        int(value["schema_version"]),
        NodeKind(value["kind"]),
        tuple((str(key), item) for key, item in value["attributes"]),
        value["scope_id"],
        ValidityInterval(validity.get("valid_from"), validity.get("valid_to")),
        tuple(Provenance(**row) for row in value["provenance"]),
    )


def relation_from(value: dict[str, Any]) -> RelationInstance:
    validity = value["validity"]
    return RelationInstance(
        value["relation_id"],
        int(value["schema_version"]),
        value["relation_type"],
        tuple(RoleBinding(**row) for row in value["arguments"]),
        value["scope_id"],
        ValidityInterval(validity.get("valid_from"), validity.get("valid_to")),
        float(value["confidence"]),
        float(value["authority"]),
        tuple(Provenance(**row) for row in value["provenance"]),
    )

