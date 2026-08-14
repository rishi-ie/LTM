"""Canonical materialization and independent Root validation."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from topology_g1.registry import validate_relation
from topology_g1.schemas import (
    NodeKind,
    Provenance,
    RelationInstance,
    RoleBinding,
    TopologyNode,
    ValidityInterval,
)

from .contracts import (
    CandidateIR,
    DecodedTopology,
    RootIndex,
    SourceEnvelope,
    ValidationCertificate,
    digest,
)


@dataclass(frozen=True, slots=True)
class MaterializedTopology:
    nodes: tuple[TopologyNode, ...]
    relations: tuple[RelationInstance, ...]
    opaque_spans: tuple[tuple[int, int], ...]
    evidence_links: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @property
    def fingerprint(self) -> str:
        return digest((self.nodes, self.relations))


class _UnionFind:
    def __init__(self, values):
        self.parent = {value: value for value in values}

    def find(self, value):
        while self.parent[value] != value:
            self.parent[value] = self.parent[self.parent[value]]
            value = self.parent[value]
        return value

    def union(self, left, right):
        left, right = self.find(left), self.find(right)
        if left != right:
            smaller, larger = sorted((left, right))
            self.parent[larger] = smaller


def _opaque_ranges(text: str, covered: tuple[tuple[int, int], ...]) -> tuple[tuple[int, int], ...]:
    output = []
    cursor = 0
    for start, end in sorted(covered):
        if cursor < start and text[cursor:start].strip():
            output.append((cursor, start))
        cursor = max(cursor, end)
    if cursor < len(text) and text[cursor:].strip():
        output.append((cursor, len(text)))
    return tuple(output)


def materialize(source: SourceEnvelope, root: RootIndex, candidates: CandidateIR,
                decoded: DecodedTopology) -> MaterializedTopology:
    spans = {item.hypothesis_id: item for item in candidates.spans}
    typed = {item.hypothesis_id: item for item in candidates.typed_spans}
    edges = {item.hypothesis_id: item for item in candidates.edges}
    roles = {item.hypothesis_id: item for item in candidates.roles}
    identities = {item.hypothesis_id: item for item in candidates.identities}

    selected_typed = [typed[identity] for identity in decoded.typed_span_ids]
    selected_span_ids = {item.span_id for item in selected_typed}
    groups = _UnionFind(selected_span_ids)
    for identity in decoded.identity_ids:
        item = identities[identity]
        groups.union(item.left_span_id, item.right_span_id)

    typed_by_span = {item.span_id: item for item in selected_typed}
    members: dict[str, list[str]] = defaultdict(list)
    for span_id in selected_span_ids:
        members[groups.find(span_id)].append(span_id)

    node_by_span: dict[str, TopologyNode] = {}
    nodes = []
    evidence_links = []
    for member_ids in sorted(tuple(sorted(values)) for values in members.values()):
        type_names = {typed_by_span[span_id].type_name for span_id in member_ids}
        if len(type_names) != 1:
            raise ValueError("IDENTITY_TYPE_CONFLICT")
        type_name = next(iter(type_names))
        groundings = tuple(sorted((spans[span_id].grounding for span_id in member_ids),
                                  key=lambda item: (item.source_id, item.segments)))
        provenance = tuple(Provenance(grounding.source_id, segment.char_start, segment.char_end,
                                      grounding.source_sha256)
                           for grounding in groundings for segment in grounding.segments)
        texts = tuple(dict.fromkeys(grounding.text for grounding in groundings))
        contexts = {}
        for span_id in member_ids:
            for name, value, confidence in typed_by_span[span_id].contexts:
                if confidence >= root.scores.threshold("context"):
                    contexts[name] = value
        attributes_value = dict(root.type(type_name).defaults)
        attributes_value.update({"text": " | ".join(texts), "normalized_text": " | ".join(
            dict.fromkeys(item.normalized_text for item in groundings)), "source_tier": source.tier,
            "compiler_root_sha256": root.root_sha256,
            "evidence_refs": ",".join(sorted(typed_by_span[span_id].hypothesis_id for span_id in member_ids)),
            "polarity": contexts.get("polarity", "positive"),
            "modality": contexts.get("modality", "asserted"), "opaque": False})
        attributes = tuple(sorted(attributes_value.items()))
        node = TopologyNode(digest(("node/2", source.tenant_id, source.reality_id, source.scope_id,
                                    type_name, tuple((item.source_sha256, item.segments) for item in groundings))),
                            2, NodeKind(type_name), attributes, source.scope_id,
                            ValidityInterval(source.valid_from, source.valid_to), provenance)
        nodes.append(node)
        evidence_links.append((node.node_id, tuple(sorted(typed_by_span[span_id].hypothesis_id
                                                         for span_id in member_ids))))
        for span_id in member_ids:
            node_by_span[span_id] = node

    role_by_edge: dict[str, list] = defaultdict(list)
    for identity in decoded.role_ids:
        role_by_edge[roles[identity].operator_hypothesis_id].append(roles[identity])
    relations = []
    for edge_id in decoded.edge_ids:
        edge = edges[edge_id]
        binding_values = {(role.role, node_by_span[role.span_id].node_id)
                          for role in role_by_edge[edge_id]}
        bindings = tuple(RoleBinding(role, node_id) for role, node_id in sorted(binding_values))
        argument_nodes = {node.node_id: node for node in nodes if node.node_id in {item.node_id for item in bindings}}
        provenance = tuple(sorted({item for node in argument_nodes.values() for item in node.provenance},
                                  key=lambda item: (item.source_id, item.source_span_start, item.source_span_end)))
        role_scores = [role.score.calibrated for role in role_by_edge[edge_id]]
        relation = RelationInstance(digest(("relation/2", edge.operator,
                                            tuple((item.role, item.node_id) for item in bindings))),
                                    2, edge.operator, bindings, source.scope_id,
                                    ValidityInterval(source.valid_from, source.valid_to),
                                    min([edge.score.calibrated, *role_scores]), source.authority, provenance)
        relations.append(relation)
        evidence_links.append((relation.relation_id, tuple(sorted((edge_id, *(role.hypothesis_id
                                                                             for role in role_by_edge[edge_id]))))))
    nodes = tuple(sorted(nodes, key=lambda item: item.node_id))
    relations = tuple(sorted(relations, key=lambda item: item.relation_id))
    covered = tuple((segment.char_start, segment.char_end)
                    for span_id in selected_span_ids for segment in spans[span_id].grounding.segments) + tuple(
                        (item.source_span_start, item.source_span_end)
                        for relation in relations for item in relation.provenance
                    ) + tuple(
                        (min(item.source_span_start for item in relation.provenance),
                         max(item.source_span_end for item in relation.provenance))
                        for relation in relations
                    )
    return MaterializedTopology(nodes, relations, _opaque_ranges(source.text, covered),
                                tuple(sorted(evidence_links)))


def fallback_carrier(source: SourceEnvelope, root: RootIndex) -> MaterializedTopology:
    """Canonical non-semantic source carrier for v3 total compilation."""
    kind = root.fallback_carrier(source.tier)
    if kind is None:
        raise ValueError("ROOT_FALLBACK_CARRIER_MISSING")
    provenance = (Provenance(source.source_id, 0, len(source.text), source.source_sha256),)
    attributes = tuple(sorted({"text": source.text, "normalized_text": source.text.casefold(),
                               "source_tier": source.tier, "compiler_root_sha256": root.root_sha256,
                               "opaque": True, "provisional_carrier": True,
                               "polarity": "positive", "modality": "asserted"}.items()))
    node = TopologyNode(digest(("carrier/3", source.tenant_id, source.reality_id, source.scope_id,
                                kind, source.source_sha256)), 2, NodeKind(kind), attributes, source.scope_id,
                        ValidityInterval(source.valid_from, source.valid_to), provenance)
    return MaterializedTopology((node,), (), ((0, len(source.text)),), ((node.node_id, ()),))


class RootValidator:
    revision = "root-validator/2"

    def validate(self, root: RootIndex, candidates: CandidateIR, decoded: DecodedTopology,
                 topology: MaterializedTopology,
                 persistence: MaterializedTopology) -> ValidationCertificate:
        if not decoded.complete:
            raise ValueError("DECODER_PROOF_INCOMPLETE")
        node_map = {node.node_id: node for node in topology.nodes}
        if len(node_map) != len(topology.nodes):
            raise ValueError("DUPLICATE_NODE_ID")
        if {node.kind.value for node in topology.nodes} - set(root.node_kinds):
            raise ValueError("ROOT_NODE_KIND_REJECTED")
        if {relation.relation_type for relation in topology.relations} - set(root.relation_types):
            raise ValueError("ROOT_OPERATOR_REJECTED")
        for relation in topology.relations:
            validate_relation(relation, node_map)
            operator = root.operator(relation.relation_type)
            for role in operator.roles:
                values = relation.role_ids(role.name)
                if not role.minimum <= len(values) <= role.maximum:
                    raise ValueError(f"ROOT_ROLE_CARDINALITY:{operator.name}:{role.name}")
                if any(not root.is_type_compatible(node_map[value].kind.value, role.allowed_types) for value in values):
                    raise ValueError(f"ROOT_ROLE_TYPE:{operator.name}:{role.name}")
            containment = [item for item in root.constraints.containment if item[0] == operator.name]
            if containment:
                children = relation.role_ids(operator.roles[0].name)
                parents = relation.role_ids(operator.roles[1].name)
                if not all(any(node_map[parent].kind.value == parent_type and
                               node_map[child].kind.value == child_type
                               for _name, parent_type, child_type in containment)
                           for child in children for parent in parents):
                    raise ValueError(f"ROOT_CONTAINMENT:{operator.name}")
        self._validate_exclusivity(root, topology.relations)
        self._validate_cycles(root, topology.relations)
        self._validate_required(root, topology.nodes, topology.relations)
        self.validate_projection(root, persistence)
        checks = ("node-types", "operator-types", "roles", "cardinality", "exclusivity",
                  "cycles", "required-operators", "canonical-identities", "closed-subgraph")
        return ValidationCertificate(self.revision, root.root_sha256, candidates.fingerprint,
                                     digest(decoded), topology.fingerprint, persistence.fingerprint,
                                     checks, True)

    def validate_projection(self, root: RootIndex, topology: MaterializedTopology) -> None:
        node_map = {node.node_id: node for node in topology.nodes}
        for relation in topology.relations:
            validate_relation(relation, node_map)
        self._validate_exclusivity(root, topology.relations)
        self._validate_cycles(root, topology.relations)
        self._validate_required(root, topology.nodes, topology.relations)

    @staticmethod
    def _validate_exclusivity(root, relations):
        groups = [set(group) for group in root.constraints.mutually_exclusive_operators]
        for index, left in enumerate(relations):
            left_nodes = {item.node_id for item in left.arguments}
            for right in relations[index + 1:]:
                if left_nodes == {item.node_id for item in right.arguments} and any(
                    left.relation_type in group and right.relation_type in group for group in groups
                ):
                    raise ValueError("ROOT_OPERATOR_EXCLUSIVITY")

    @staticmethod
    def _validate_cycles(root, relations):
        for operator in root.operators:
            if not operator.acyclic or len(operator.roles) < 2:
                continue
            graph: dict[str, set[str]] = defaultdict(set)
            for relation in relations:
                if relation.relation_type == operator.name:
                    for left in relation.role_ids(operator.roles[0].name):
                        graph[left].update(relation.role_ids(operator.roles[1].name))
            visiting, done = set(), set()
            def visit(node, graph=graph, visiting=visiting, done=done, operator_name=operator.name):
                if node in visiting:
                    raise ValueError(f"ROOT_CYCLE_REJECTED:{operator_name}")
                if node in done:
                    return
                visiting.add(node)
                for child in graph[node]:
                    visit(child)
                visiting.remove(node)
                done.add(node)
            for node in tuple(graph):
                visit(node)

    @staticmethod
    def _validate_required(root, nodes, relations):
        involved: dict[str, set[str]] = defaultdict(set)
        for relation in relations:
            for binding in relation.arguments:
                involved[binding.node_id].add(relation.relation_type)
        for type_name, operator_name in root.constraints.required_operators:
            if any(node.kind.value == type_name and operator_name not in involved[node.node_id] for node in nodes):
                raise ValueError(f"ROOT_REQUIRED_OPERATOR:{type_name}:{operator_name}")
