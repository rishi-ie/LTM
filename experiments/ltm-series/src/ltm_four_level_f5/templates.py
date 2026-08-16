"""Reference F5 Root and Primary documents for local bootstrap and tests."""

from __future__ import annotations

from copy import deepcopy

from ltm_four_level_f4.cases import primary_source as f4_primary_source, root_template as f4_root_template


def root_template(profile_id: str = "parasite-f5-controlled-v1"):
    root = deepcopy(f4_root_template("weight_operator", "low", 0))
    root["profile_id"] = profile_id
    root["source_id"] = "root:f5"
    root["source_text"] = "F5 controlled conversational Root template"
    root["tier_contracts"]["primary"]["kinds"]["conversation_policy"] = {
        "primitive": "fact", "unit_class": "constraint", "required_fields": ["atom"],
        "optional_fields": ["polarity", "authority", "confidence"],
    }
    root["tier_contracts"]["secondary"]["kinds"]["response_preference"] = {
        "primitive": "fact", "unit_class": "context", "required_fields": ["atom"],
        "optional_fields": ["polarity", "authority", "confidence"],
    }
    return root


def primary_source(identity: str = "Parasite F5", style: str = "brief"):
    source = f4_primary_source("f5")
    source["units"][0]["name"] = identity
    source["units"].extend((
        {"source_unit_id": "policy:style", "kind": "conversation_policy", "atom": f"f5:policy:style:{style}", "polarity": "positive", "authority": 1.0},
        {"source_unit_id": "policy:identity", "kind": "conversation_policy", "atom": "f5:policy:identity-disclosure", "polarity": "positive", "authority": 1.0},
        {"source_unit_id": "policy:reality", "kind": "conversation_policy", "atom": "f5:policy:reality-qualification", "polarity": "positive", "authority": 1.0},
    ))
    return source
