"""Evaluator-only scoring and G1/Mumbrane/FieldIR round-trip checks."""

from __future__ import annotations

import hashlib
from collections import Counter

from topology_g1.registry import validate_relation
from topology_g1.schemas import (
    NodeKind,
    Provenance,
    RelationInstance,
    RoleBinding,
    TopologyNode,
    ValidityInterval,
)

from .contracts import Compilation, RawCase
from .util import digest

_KINDS = {
    "claim": NodeKind.CLAIM,
    "event": NodeKind.EVENT,
    "preference": NodeKind.PREFERENCE,
    "question": NodeKind.QUESTION,
    "instruction": NodeKind.INSTRUCTION,
    "entity": NodeKind.ENTITY,
}


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _exact(case: RawCase, result: Compilation) -> bool:
    return result.disposition == case.disposition and result.anchors == case.anchors and result.relations == case.relations


def representation_check(case: RawCase, result: Compilation) -> bool:
    if result.disposition != "accept":
        return True
    provenance = (Provenance("g2-15", 0, len(case.text), source_hash(case.text)),)
    identities = {anchor.anchor_id: digest((case.case_id, anchor.anchor_id)) for anchor in result.anchors}
    nodes = {
        anchor.anchor_id: TopologyNode(
            identities[anchor.anchor_id], 2, _KINDS[anchor.kind], (("text", anchor.text),), "global", ValidityInterval(), provenance
        )
        for anchor in result.anchors
    }
    node_map = {node.node_id: node for node in nodes.values()}
    relations = []
    for index, relation in enumerate(result.relations):
        item = RelationInstance(
            digest((case.case_id, "relation", index)),
            2,
            relation.relation_type,
            tuple(RoleBinding(role, identities[anchor_id]) for role, anchor_id in relation.arguments),
            "global",
            ValidityInterval(),
            1.0,
            1.0,
            provenance,
        )
        validate_relation(item, node_map)
        relations.append(item)
    from ltm.adapters import from_g1
    from parasite.integrity import mumbrane_from_g1, verify_representation_agreement

    g1_nodes = tuple(nodes.values())
    g1_relations = tuple(relations)
    fieldir, archive = from_g1(g1_nodes, g1_relations)
    mumbrane = mumbrane_from_g1(g1_nodes, g1_relations, (("g2-15", case.text),))
    verify_representation_agreement(g1_nodes, g1_relations, mumbrane, fieldir, archive)
    return True


def score(cases: list[RawCase], results: list[Compilation]) -> dict:
    pairs = list(zip(cases, results, strict=True))
    accepted = [(case, result) for case, result in pairs if result.disposition == "accept"]
    exact = sum(_exact(case, result) for case, result in pairs)
    accepted_exact = sum(_exact(case, result) for case, result in accepted)
    family = Counter()
    family_ok = Counter()
    for case, result in pairs:
        family[case.family] += 1
        family_ok[case.family] += _exact(case, result)
    return {
        "cases": len(cases),
        "accepted": len(accepted),
        "accepted_precision": 0.0 if not accepted else accepted_exact / len(accepted),
        "safe_coverage": len(accepted) / len(cases),
        "all_case_graph_exactness": exact / len(cases),
        "incorrect_accepted": len(accepted) - accepted_exact,
        "families": {name: family_ok[name] / total for name, total in sorted(family.items())},
        "representation_agreement": sum(representation_check(case, result) for case, result in pairs) / len(cases),
        "result_hash": digest([(case.case_id, result.semantic_hash) for case, result in pairs]),
    }
