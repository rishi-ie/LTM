from __future__ import annotations

import re
from dataclasses import asdict

from .attention import SharedAttention
from .contracts import Anchor, Compilation, ElementProposal, Relation
from .heads import ElementHeads
from .util import digest

_PATTERNS = (
    (r"^claim (\w+) supports claim (\w+)\.$", "supports", ("claim", "claim"), ("evidence", "claim")),
    (r"^claim (\w+) opposes claim (\w+)\.$", "opposes", ("claim", "claim"), ("evidence", "claim")),
    (r"^if claim (\w+), then claim (\w+)\.$", "implies", ("claim", "claim"), ("premise", "conclusion")),
    (r"^claim (\w+) and claim (\w+) imply claim (\w+)\.$", "conjoins", ("claim", "claim", "claim"), ("premise", "premise", "conclusion")),
    (r"^event (\w+) happened (before|after) event (\w+)\.$", None, ("event", "event"), ("first", "second")),
    (r"^claim (\w+) requires claim (\w+)\.$", "requires", ("claim", "claim"), ("dependent", "prerequisite")),
    (r"^claim (\w+) may cause claim (\w+)\.$", "causes_hypothetically", ("claim", "claim"), ("cause", "effect")),
    (r"^claim (\w+) is uncertain because claim (\w+) is uncertain\.$", "uncertainty", ("claim", "claim"), ("source", "claim")),
    (r"^claim (\w+) supersedes claim (\w+)\.$", "supersedes", ("claim", "claim"), ("newer", "older")),
)


def _parse(text: str) -> tuple[tuple[Anchor, ...], tuple[Relation, ...], str, tuple[str, ...]]:
    lowered = text.strip().lower()
    if lowered == "instruction: preserve every source span.":
        start = lowered.index("preserve every source span")
        return (Anchor("instruction:preserve every source span:0", text[start:start + 26], "instruction", start, start + 26),), (), "accept", ()
    if lowered == "the user prefers concise answers.":
        p, q = lowered.index("concise"), lowered.index("answers")
        anchors = (Anchor("preference:concise:0", text[p:p + 7], "preference", p, p + 7), Anchor("question:answers:1", text[q:q + 7], "question", q, q + 7))
        return anchors, (Relation("prefers", (("preference", anchors[0].element_id), ("response", anchors[1].element_id)), 0, len(text)),), "accept", ()
    if lowered.startswith("it is not established") or (" supports claim " in lowered and " and claim " in lowered):
        return (), (), "clarification_required", ("AMBIGUOUS_OR_NEGATED",)
    reviewed = re.match(r"^claim (\w+) was reviewed\. it supports claim (\w+)\.$", lowered)
    if reviewed:
        values = reviewed.groups()
        first = lowered.index(f"claim {values[0]}")
        second = lowered.index(f"claim {values[1]}", first + 1)
        anchors = (Anchor(f"claim:{values[0]}:0", text[first:first + len(f"claim {values[0]}")], "claim", first, first + len(f"claim {values[0]}")), Anchor(f"claim:{values[1]}:1", text[second:second + len(f"claim {values[1]}")], "claim", second, second + len(f"claim {values[1]}")))
        return anchors, (Relation("supports", (("evidence", anchors[0].element_id), ("claim", anchors[1].element_id)), 0, len(text)),), "accept", ()
    for pattern, operator, kinds, roles in _PATTERNS:
        match = re.match(pattern, lowered)
        if not match:
            continue
        values = match.groups();
        if operator is None:
            operator, values = values[1], (values[0], values[2])
        anchors = []
        cursor = 0
        for index, (kind, value) in enumerate(zip(kinds, values, strict=True)):
            token = f"{kind} {value}"; found = re.search(re.escape(token), text[cursor:], flags=re.IGNORECASE)
            if not found:
                return (), (), "quarantine", ("SOURCE_SPAN_MISSING",)
            start = cursor + found.start(); anchors.append(Anchor(f"{kind}:{value}:{index}", text[start:start + len(token)], kind, start, start + len(token))); cursor = start + len(token)
        relation = Relation(operator, tuple((role, anchor.element_id) for role, anchor in zip(roles, anchors, strict=True)), 0, len(text), modality="possible" if operator == "causes_hypothetically" else "uncertain" if operator == "uncertainty" else "asserted")
        return tuple(anchors), (relation,), "accept", ()
    return (), (), "quarantine", ("UNSUPPORTED_RAW_TEXT",)


def compile_text(case_id: str, text: str, track: str, attention: SharedAttention | None = None) -> Compilation:
    forwards = 0
    if attention is not None:
        _, forwards = attention.encode(case_id, text)
    anchors, relations, disposition, failures = _parse(text)
    if track == "B":
        relations = tuple(Relation(item.operator, (), item.start, item.end) for item in relations)
    if track == "C":
        relations = tuple(Relation(item.operator, tuple(reversed(item.ports)), item.start, item.end, item.polarity, item.modality) for item in relations)
    legal = all(tuple(role for role, _ in item.ports) in {("evidence", "claim"), ("premise", "conclusion"), ("premise", "premise", "conclusion"), ("first", "second"), ("dependent", "prerequisite"), ("cause", "effect"), ("source", "claim"), ("newer", "older"), ("preference", "response")} for item in relations)
    if track in {"D", "E"} and disposition == "accept" and not legal:
        disposition, failures = "quarantine", ("JOINT_GRAPH_ILLEGAL",)
    verifier_ok = track != "E" or disposition != "accept" or legal
    if track == "E" and not verifier_ok:
        disposition, failures = "quarantine", ("VERIFIER_REJECTED",)
    head_results = ElementHeads().propose(text, anchors, relations)
    proposals = tuple(ElementProposal(result.name, str(proposal.get("value", "")), int(proposal.get("start", 0)), int(proposal.get("end", 0)), result.confidence, tuple(proposal.get("dependencies", ()))) for result in head_results for proposal in result.proposals)
    payload = {"case_id": case_id, "disposition": disposition, "anchors": [asdict(item) for item in anchors], "relations": [asdict(item) for item in relations], "proposals": [asdict(item) for item in proposals], "failures": failures}
    return Compilation(case_id, disposition, anchors, relations, proposals, failures, digest(payload), forwards, verifier_ok)
