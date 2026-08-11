from __future__ import annotations

from parasite.integrity import mumbrane_from_g1, verify_representation_agreement

from ltm.adapters import from_g1
from topology_g1.schemas import (
    NodeKind,
    Provenance,
    RelationInstance,
    RoleBinding,
    TopologyNode,
    ValidityInterval,
)

from .contracts import DocumentCompilation, ParagraphCompilation, ParagraphRequest, SourceEnvelope

_NODE_KIND = {
    "fact": NodeKind.FACT,
    "claim": NodeKind.CLAIM, "observation": NodeKind.OBSERVATION, "event": NodeKind.EVENT,
    "rule": NodeKind.RULE,
    "instruction": NodeKind.INSTRUCTION, "preference": NodeKind.PREFERENCE, "question": NodeKind.QUESTION,
    "correction": NodeKind.CORRECTION, "scope": NodeKind.SCOPE, "opaque": NodeKind.OBSERVATION,
}


def materialize(request: ParagraphRequest, compilation: ParagraphCompilation) -> tuple[object, object, object]:
    def provenance(start: int, end: int):
        return (Provenance(request.source_id, start, end, request.source_hash),)
    validity = ValidityInterval(request.valid_from, request.valid_to)
    nodes = tuple(
        TopologyNode(record.record_id, 2, _NODE_KIND[record.kind],
                     tuple(sorted({"text": record.text, "polarity": record.polarity, "modality": record.modality,
                                   "quoted": record.quoted, "opaque": record.opaque}.items())),
                     request.scope_key, validity, provenance(record.start, record.end))
        for record in compilation.records
    )
    relations = tuple(
        RelationInstance(relation.relation_id, 2, relation.operator,
                         tuple(RoleBinding(role, node_id) for role, node_id in relation.ports),
                         request.scope_key, validity, 1.0, 1.0, provenance(relation.start, relation.end))
        for relation in compilation.relations
    )
    fieldir, archive = from_g1(nodes, relations)
    mumbrane = mumbrane_from_g1(nodes, relations, ((request.source_id, request.text),))
    verify_representation_agreement(nodes, relations, mumbrane, fieldir, archive)
    return mumbrane, fieldir, archive


def materialize_document(envelope: SourceEnvelope, compilation: DocumentCompilation) -> tuple[object, object, object]:
    request = ParagraphRequest(
        envelope.tenant_id, envelope.reality_id, envelope.source_id, envelope.source_sha256,
        compilation.exact_text, envelope.scope_key, envelope.valid_from, envelope.valid_to,
    )
    return materialize(request, compilation)  # type: ignore[arg-type]
