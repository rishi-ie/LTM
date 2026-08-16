from __future__ import annotations

from pathlib import Path

from parasite.field import FieldStore

from .contracts import DirectRelation, LookupResult, Record


def lookup(state_path: Path, tenant_id: str, reality_id: str, source_id: str | None = None, text: str | None = None) -> LookupResult:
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
            records.append(Record(node.node_id, node.kind.value, str(node.attr("text", "")), provenance.source_span_start, provenance.source_span_end, str(node.attr("polarity", "positive")), str(node.attr("modality", "asserted")), bool(node.attr("quoted", False)), None, bool(node.attr("opaque", False))))
        relations = tuple(DirectRelation(r.relation_id, r.relation_type, tuple((b.role, b.node_id) for b in r.arguments), r.provenance[0].source_span_start, r.provenance[0].source_span_end) for r in loaded.relations)
        return LookupResult("candidate" if records or relations else "unknown", tuple(records), relations)
    finally:
        store.close()
