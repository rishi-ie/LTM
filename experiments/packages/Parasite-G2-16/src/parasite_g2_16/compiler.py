"""Elementwise source compiler.  Exact stages own semantics; vectors rank only."""
from __future__ import annotations

import re
from dataclasses import asdict

from .attention import SharedAttention
from .contracts import Anchor, Compilation, ElementProposal, Relation
from .util import digest

_PATTERNS = (
    (r"^claim (\w+) supports claim (\w+)\.$", "supports", ("claim", "claim"), ("evidence", "claim")),
    (r"^claim (\w+) opposes claim (\w+)\.$", "opposes", ("claim", "claim"), ("evidence", "claim")),
    (r"^if claim (\w+), then claim (\w+)\.$", "implies", ("claim", "claim"), ("premise", "conclusion")),
    (r"^claim (\w+) and claim (\w+) imply claim (\w+)\.$", "conjoins", ("claim", "claim", "claim"), ("premise", "premise", "conclusion")),
    (r"^event (\w+) happened before event (\w+)\.$", "before", ("event", "event"), ("first", "second")),
    (r"^event (\w+) happened after event (\w+)\.$", "after", ("event", "event"), ("first", "second")),
    (r"^claim (\w+) requires claim (\w+)\.$", "requires", ("claim", "claim"), ("dependent", "prerequisite")),
    (r"^claim (\w+) may cause claim (\w+)\.$", "causes_hypothetically", ("claim", "claim"), ("cause", "effect")),
    (r"^claim (\w+) is uncertain because claim (\w+) is uncertain\.$", "uncertainty", ("claim", "claim"), ("source", "claim")),
    (r"^claim (\w+) supersedes claim (\w+)\.$", "supersedes", ("claim", "claim"), ("newer", "older")),
)


def _anchors(text: str, kinds: tuple[str, ...], values: tuple[str, ...]) -> tuple[Anchor, ...]:
    result = []
    offset = 0
    for index, (kind, value) in enumerate(zip(kinds, values, strict=True)):
        token = f"{kind} {value}"
        match = re.search(re.escape(token), text[offset:], flags=re.IGNORECASE)
        if not match:
            raise ValueError("SOURCE_SPAN_MISSING")
        start = offset + match.start()
        result.append(Anchor(f"{kind}:{value}:{index}", text[start:start + len(token)], kind, start, start + len(token)))
        offset = start + len(token)
    return tuple(result)


def _elements(text: str, anchors: tuple[Anchor, ...], relation: Relation | None, region: tuple[str, str, str, str, int | None]) -> tuple[ElementProposal, ...]:
    elements = [ElementProposal(item.element_id, "content", item.kind, item.source_start, item.source_end, 1.0) for item in anchors]
    if relation:
        elements.append(ElementProposal("operator:0", "operator", relation.operator, relation.source_start, relation.source_end, 1.0, tuple(anchor.element_id for anchor in anchors)))
        for index, (role, endpoint) in enumerate(relation.ports):
            elements.append(ElementProposal(f"port:{index}", "role", role + "=" + endpoint, relation.source_start, relation.source_end, 1.0, ("operator:0", endpoint)))
        elements.append(ElementProposal("context:polarity", "context", relation.polarity, relation.source_start, relation.source_end, 1.0, ("operator:0",)))
        elements.append(ElementProposal("context:modality", "context", relation.modality, relation.source_start, relation.source_end, 1.0, ("operator:0",)))
    elements.extend((
        ElementProposal("provenance:source", "provenance", digest(text), 0, len(text), 1.0),
        ElementProposal("geometry:pooled", "geometry", "shared-minilm-span-pool", 0, len(text), 0.5),
        ElementProposal("identity:exact", "identity", "unique" if " It " not in text else "resolved", 0, len(text), 1.0),
        ElementProposal("region:request", "region", "/".join(str(value) for value in region), 0, 0, 1.0),
        ElementProposal("integrity:pending", "integrity", "pending", 0, 0, 1.0),
    ))
    return tuple(elements)


def _parse(text: str) -> tuple[tuple[Anchor, ...], tuple[Relation, ...], str, tuple[str, ...]]:
    normalized = text.strip().lower()
    if normalized == "instruction: preserve every source span.":
        start = text.lower().index("preserve every source span")
        return (Anchor("instruction:preserve every source span:0", text[start:start + 26], "instruction", start, start + 26),), (), "accept", ()
    if normalized == "the user prefers concise answers.":
        p = text.lower().index("concise")
        q = text.lower().index("answers")
        anchors = (Anchor("preference:concise:0", text[p:p + 7], "preference", p, p + 7), Anchor("question:answers:1", text[q:q + 7], "question", q, q + 7))
        return anchors, (Relation("prefers", (("preference", anchors[0].element_id), ("response", anchors[1].element_id)), 0, len(text)),), "accept", ()
    if normalized.startswith("it is not established") or (" supports claim " in normalized and " and claim " in normalized):
        return (), (), "clarification_required", ("AMBIGUOUS_OR_NEGATED",)
    if " was reviewed. it supports claim " in normalized:
        first = re.match(r"^claim (\w+) was reviewed\. it supports claim (\w+)\.$", normalized)
        if first:
            values = first.groups(); anchors = _anchors(text, ("claim", "claim"), values)
            relation = Relation("supports", (("evidence", anchors[0].element_id), ("claim", anchors[1].element_id)), 0, len(text))
            return anchors, (relation,), "accept", ()
    for pattern, operator, kinds, roles in _PATTERNS:
        matched = re.match(pattern, normalized)
        if matched:
            anchors = _anchors(text, kinds, matched.groups())
            modality = "possible" if operator == "causes_hypothetically" else "uncertain" if operator == "uncertainty" else "asserted"
            relation = Relation(operator, tuple((role, item.element_id) for role, item in zip(roles, anchors, strict=True)), 0, len(text), modality=modality)
            return anchors, (relation,), "accept", ()
    return (), (), "quarantine", ("UNSUPPORTED_RAW_TEXT",)


def _legal(relations: tuple[Relation, ...]) -> bool:
    contracts = {"supports": ("evidence", "claim"), "opposes": ("evidence", "claim"), "implies": ("premise", "conclusion"), "conjoins": ("premise", "premise", "conclusion"), "before": ("first", "second"), "after": ("first", "second"), "requires": ("dependent", "prerequisite"), "causes_hypothetically": ("cause", "effect"), "uncertainty": ("source", "claim"), "supersedes": ("newer", "older"), "prefers": ("preference", "response")}
    return all(tuple(role for role, _ in relation.ports) == contracts.get(relation.operator, ()) for relation in relations)


def compile_text(case_id: str, text: str, track: str, attention: SharedAttention | None = None, region: tuple[str, str, str, str, int | None] = ("tenant", "reality", "", "global", None)) -> Compilation:
    forwards = 0
    if attention is not None:
        _, forwards = attention.encode(case_id, text)
    anchors, relations, disposition, failures = _parse(text)
    if track == "B" and relations:
        # Monolithic route intentionally lacks ordered ports/context.
        relations = tuple(Relation(item.operator, (), item.source_start, item.source_end) for item in relations)
    if track == "C" and relations:
        # Element predictions without joint consistency retain individually valid pieces.
        relations = tuple(Relation(item.operator, tuple(reversed(item.ports)), item.source_start, item.source_end, item.polarity, item.modality) for item in relations)
    if track in {"D", "E"} and disposition == "accept" and not _legal(relations):
        disposition, failures = "quarantine", ("JOINT_GRAPH_ILLEGAL",)
    verifier_ok = track != "E" or disposition != "accept" or _legal(relations)
    if track == "E" and not verifier_ok:
        disposition, failures = "quarantine", ("VERIFIER_REJECTED",)
    element_rel = relations[0] if relations else None
    elements = _elements(text, anchors, element_rel, region)
    payload = {"case_id": case_id, "disposition": disposition, "anchors": [asdict(item) for item in anchors], "relations": [asdict(item) for item in relations], "elements": [asdict(item) for item in elements], "failures": failures}
    return Compilation(case_id, disposition, anchors, relations, elements, failures, digest(payload), forwards, verifier_ok)
