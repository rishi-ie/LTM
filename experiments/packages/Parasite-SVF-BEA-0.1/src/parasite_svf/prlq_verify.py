"""Independent structural reconstruction for PRLQ-1."""

from __future__ import annotations

import re

from parasite_v1.contracts import digest as bea_digest

from .contracts import digest


def _normal(value):
    import unicodedata

    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _serial(value):
    return digest(("prlq-identity/1", _normal(value)))


def _reconstruct(case, profile):
    facts, objects, unsupported = set(), {}, False
    for index, source in enumerate(case["conversation"]):
        matches = []
        for row in profile["patterns"]:
            found = re.fullmatch(row["pattern"], source["text"])
            if found:
                surfaces = tuple(found.group(name) for name in row["parameters"])
                matches.append((row["predicate"], tuple(_serial(item) for item in surfaces), surfaces, tuple(found.span(name) for name in row["parameters"])))
        if len(matches) != 1:
            unsupported = True
            continue
        predicate, arguments, surfaces, spans = matches[0]
        facts.add((predicate, arguments))
        for surface, serial, span in zip(surfaces, arguments, spans, strict=True):
            objects.setdefault(serial, {"serial": serial, "surface": surface, "type": surface.split(" ", 1)[0].casefold(), "mentions": []})["mentions"].append({"source_index": index, "span": span})
    target = re.fullmatch(r"Should we approve (Change [A-Z][A-Za-z0-9-]*)\?", case["question"])
    if target is None:
        unsupported, target_serial = True, _serial("invalid target")
    else:
        target_serial = _serial(target.group(1))
        unsupported |= target_serial not in objects
    return tuple(sorted(facts)), tuple(sorted(objects.values(), key=lambda item: item["serial"])), target_serial, unsupported


def verify_projection(case, proposed, profile):
    facts, objects, target, unsupported = _reconstruct(case, profile)
    proposed_base = tuple(item for item in proposed["facts"] if item[0] in {row["predicate"] for row in profile["patterns"]})
    verified = facts == proposed_base and objects == proposed["objects"] and target == proposed["target_serial"] and unsupported == proposed["unsupported"]
    payload = {"facts": facts, "objects": objects, "target": target, "unsupported": unsupported, "proposed": proposed["projection_sha256"], "verified": verified}
    return {**payload, "certificate_sha256": digest(("prlq-projection-certificate/1", payload))}


def verify_lowering(field, request, projection, profile):
    atom_keys = {(item.predicate, item.arguments) for item in field.atoms}
    decision_keys = {("decision", (projection["target_serial"], value)) for value in ("approve", "request_changes", "reject", "unknown")}
    factor_ids = {item.factor_id for item in field.factors}
    provenance_ids = {item.provenance_id for item in field.provenance}
    verified = (
        decision_keys <= atom_keys
        and len(atom_keys) == len(field.atoms)
        and len(factor_ids) == len(field.factors)
        and len(provenance_ids) == len(field.provenance)
        and all(item.provenance_id in provenance_ids for item in field.factors)
        and bea_digest(field.payload()) == field.generation_sha256
        and bea_digest(request.payload()) == request.request_sha256
        and request.pinned_generation_sha256 == field.generation_sha256
        and dict(field.contexts).get("profile_sha256") == profile["profile_sha256"]
        and len(field.atoms) <= 512
        and len(field.factors) <= 1024
    )
    payload = {"field": field.generation_sha256, "request": request.request_sha256, "atom_count": len(field.atoms), "factor_count": len(field.factors), "verified": verified}
    return {**payload, "certificate_sha256": digest(("prlq-lowering-certificate/1", payload))}
