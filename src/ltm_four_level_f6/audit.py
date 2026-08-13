"""Closed response audit."""

from __future__ import annotations


def audit(bundle: dict, text: str, template_id: str) -> bool:
    if template_id not in bundle["permitted_template_ids"]: return False
    for disclosure in bundle.get("required_disclosures", ()):
        if disclosure == "custom_reality" and bundle["reality_id"] not in text: return False
        if disclosure == "verification" and "verif" not in text.casefold(): return False
        if disclosure == "material_opposition" and not any(word in text.casefold() for word in ("conflict", "positive and negative", "opposition")): return False
    label = bundle.get("label")
    if label and bundle.get("disposition") in {"candidate", "alternatives", "unknown"} and label not in text: return False
    if bundle.get("polarity") and bundle["polarity"] not in text: return False
    return True
