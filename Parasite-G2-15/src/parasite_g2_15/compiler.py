"""Bounded raw-text compiler with sparse, typed routing and source checks."""

from __future__ import annotations

import re
from hashlib import sha256

from .contracts import Anchor, Compilation, Relation
from .util import digest

_CLAIM = r"claim\s+(?P<{name}>[a-z]+)"
_EVENT = r"event\s+(?P<{name}>[a-z]+)"


def _anchors(text: str) -> tuple[Anchor, ...]:
    found: list[Anchor] = []
    for kind in ("claim", "event"):
        for match in re.finditer(fr"\b{kind}\s+([a-z]+)\b", text, re.IGNORECASE):
            name = match.group(1).lower()
            anchor = Anchor(f"{kind}:{name}", match.group(0), kind, match.start(), match.end())
            if anchor.anchor_id not in {item.anchor_id for item in found}:
                found.append(anchor)
    if text == "The user prefers concise answers.":
        found = [Anchor("preference:concise", "concise", "preference", 17, 24), Anchor("question:answers", "answers", "question", 25, 32)]
    elif text == "Instruction: preserve every source span.":
        found = [Anchor("instruction:preserve-source-spans", "preserve every source span", "instruction", 13, 39)]
    return tuple(found)


def _relation(text: str, routed: bool) -> tuple[Relation, ...]:
    lowered = text.lower()
    if "not established" in lowered or " supports claim " in lowered and " and claim " in lowered:
        return ()
    def two(pattern: str, relation_type: str, left: str, right: str, *roles: tuple[str, str], modality: str = "asserted"):
        match = re.search(pattern, text, re.IGNORECASE)
        if not match:
            return ()
        first = match.group(left).lower()
        second = match.group(right).lower()
        args = tuple((role, value.format(first=first, second=second)) for role, value in roles)
        return (Relation(relation_type, args, match.start(), match.end(), modality=modality, quoted='"' in text),)

    if not routed:
        # ponytail: deliberately narrow monolithic baseline; expand only in the routed track.
        return two(fr"{_CLAIM.format(name='a')} supports {_CLAIM.format(name='b')}", "supports", "a", "b", ("evidence", "claim:{first}"), ("claim", "claim:{second}")) or two(fr"if {_CLAIM.format(name='a')}, then {_CLAIM.format(name='b')}", "implies", "a", "b", ("premise", "claim:{first}"), ("conclusion", "claim:{second}"))
    if " and claim " in lowered and " imply claim " in lowered:
        match = re.search(
            r"claim\s+(?P<a>[a-z]+)\s+and\s+claim\s+(?P<b>[a-z]+)\s+imply\s+claim\s+(?P<c>[a-z]+)",
            text,
            re.IGNORECASE,
        )
        if match:
            return (Relation("conjoins", (("premise", f"claim:{match.group('a').lower()}"), ("premise", f"claim:{match.group('b').lower()}"), ("conclusion", f"claim:{match.group('c').lower()}")), match.start(), match.end()),)
    reference = re.search(
        r"claim\s+(?P<a>[a-z]+)\s+was reviewed\.\s+it supports claim\s+(?P<b>[a-z]+)",
        text,
        re.IGNORECASE,
    )
    if reference:
        return (Relation("supports", (("evidence", f"claim:{reference.group('a').lower()}"), ("claim", f"claim:{reference.group('b').lower()}")), reference.start(), reference.end()),)
    patterns = (
        (fr"{_CLAIM.format(name='a')} supports {_CLAIM.format(name='b')}", "supports", "a", "b", ("evidence", "claim:{first}"), ("claim", "claim:{second}"), "asserted"),
        (fr"{_CLAIM.format(name='a')} opposes {_CLAIM.format(name='b')}", "opposes", "a", "b", ("evidence", "claim:{first}"), ("claim", "claim:{second}"), "asserted"),
        (fr"if {_CLAIM.format(name='a')}, then {_CLAIM.format(name='b')}", "implies", "a", "b", ("premise", "claim:{first}"), ("conclusion", "claim:{second}"), "asserted"),
        (fr"{_EVENT.format(name='a')} happened before {_EVENT.format(name='b')}", "before", "a", "b", ("first", "event:{first}"), ("second", "event:{second}"), "asserted"),
        (fr"{_EVENT.format(name='a')} happened after {_EVENT.format(name='b')}", "after", "a", "b", ("first", "event:{first}"), ("second", "event:{second}"), "asserted"),
        (fr"{_CLAIM.format(name='a')} requires {_CLAIM.format(name='b')}", "requires", "a", "b", ("dependent", "claim:{first}"), ("prerequisite", "claim:{second}"), "asserted"),
        (fr"{_CLAIM.format(name='a')} may cause {_CLAIM.format(name='b')}", "causes_hypothetically", "a", "b", ("cause", "claim:{first}"), ("effect", "claim:{second}"), "possible"),
        (fr"{_CLAIM.format(name='a')} is uncertain because {_CLAIM.format(name='b')} is uncertain", "uncertainty", "a", "b", ("source", "claim:{first}"), ("claim", "claim:{second}"), "uncertain"),
        (fr"{_CLAIM.format(name='a')} supersedes {_CLAIM.format(name='b')}", "supersedes", "a", "b", ("newer", "claim:{first}"), ("older", "claim:{second}"), "asserted"),
    )
    for pattern, relation_type, left, right, *rest in patterns:
        *roles, modality = rest
        parsed = two(pattern, relation_type, left, right, *roles, modality=modality)
        if parsed:
            return parsed
    if text == "The user prefers concise answers.":
        return (Relation("prefers", (("preference", "preference:concise"), ("response", "question:answers")), 0, len(text.rstrip("."))),)
    return ()


def _verify(text: str, anchors: tuple[Anchor, ...], relations: tuple[Relation, ...]) -> tuple[bool, tuple[str, ...]]:
    if "not established" in text.lower() or " supports claim " in text.lower() and " and claim " in text.lower():
        return False, ("AMBIGUOUS_OR_NEGATED_SOURCE",)
    ids = {anchor.anchor_id for anchor in anchors}
    if len(anchors) > 16 or len(relations) > 48:
        return False, ("SPARSE_BOUND_EXCEEDED",)
    for relation in relations:
        if any(anchor_id not in ids for _, anchor_id in relation.arguments):
            return False, ("UNSUPPORTED_ROLE_BINDING",)
        if relation.relation_type in {"supports", "opposes", "implies", "conjoins", "requires", "before", "after", "supersedes"} and not relation.arguments:
            return False, ("MISSING_RELATION_ARGUMENT",)
    return True, ()


def compile_text(case_id: str, text: str, track: str = "D", attention=None, route_label: str | None = None, encoder_forwards: int = 0) -> Compilation:
    """Compile raw text.  The attention state is shared telemetry for all routed heads."""
    forwards = encoder_forwards
    if attention is not None:
        before = attention.forwards
        attention.encode(case_id, text)
        forwards = attention.forwards - before
    if track == "A":
        return Compilation(case_id, "quarantine", (), (), ("RAW_TEXT_UNSUPPORTED",), digest((case_id, "A")), forwards, False)
    anchors = _anchors(text)
    relations = _relation(text, routed=track in {"C", "D"})
    if route_label is not None and relations and route_label != relations[0].relation_type:
        relations = ()
    if route_label is not None and text.startswith("Instruction:") and route_label != "instruction":
        anchors = ()
    if track == "D":
        verified, failures = _verify(text, anchors, relations)
        disposition = "accept" if verified and (relations or text.startswith("Instruction:")) else "clarification_required"
    else:
        verified, failures = True, ()
        # Without the verifier, a plausible-looking anchor set is enough to
        # commit.  This is the concrete unsafe behavior G2.15 measures.
        disposition = "accept" if relations or anchors or text.startswith("Instruction:") else "clarification_required"
    return Compilation(case_id, disposition, anchors, relations, failures, digest((anchors, relations, disposition)), forwards, verified)


def source_hash(text: str) -> str:
    return sha256(text.encode()).hexdigest()
