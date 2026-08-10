from __future__ import annotations

from pathlib import Path

from .contracts import DirectRelation, LookupResult, Record


def lookup(state_path: Path, tenant_id: str, reality_id: str, source_id: str | None = None, text: str | None = None) -> LookupResult:
    from parasite.field import FieldStore

    store = FieldStore(state_path)
    try:
        loaded = store.load(tenant_id, reality_id)
        if loaded is None:
            return LookupResult("unknown", (), (), ("REALITY_EMPTY",))
        records = []
        for node in loaded.nodes:
            provenance = node.provenance[0]
            if source_id is not None and provenance.source_id != source_id:
                continue
            if text is not None and str(node.attr("text", "")) != text:
                continue
            records.append(Record(
                node.node_id, node.kind.value, str(node.attr("text", "")), provenance.source_span_start,
                provenance.source_span_end, str(node.attr("polarity", "positive")), str(node.attr("modality", "asserted")),
                bool(node.attr("quoted", False)), None, bool(node.attr("opaque", False)),
            ))
        relations = []
        for relation in loaded.relations:
            relations.append(DirectRelation(
                relation.relation_id, relation.relation_type,
                tuple((binding.role, binding.node_id) for binding in relation.arguments),
                relation.provenance[0].source_span_start, relation.provenance[0].source_span_end,
            ))
        return LookupResult("candidate" if records or relations else "unknown", tuple(records), tuple(relations))
    finally:
        store.close()
