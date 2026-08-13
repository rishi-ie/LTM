"""Reference F7 Root/Primary templates."""

from __future__ import annotations

from ltm_four_level_f6.templates import primary_source as f6_primary, root_template as f6_root
from .contracts import ARGUMENTS, FLOORS, RISKS, TOOLS


def root_template(profile_id: str = "parasite-f7-tools-v1") -> dict:
    contracts = {
        tool: {
            "enabled": True,
            "risk": RISKS[tool],
            "arguments": sorted(ARGUMENTS[tool]),
            "observation_tier": "secondary",
            "confirmation": "required",
        }
        for tool in TOOLS
    }
    return {
        "root_revision": "f7-root/1",
        "profile_id": profile_id,
        "base_root": f6_root(),
        "tool_contracts": contracts,
        "tool_limits": dict(FLOORS),
        "allowed_prefixes": ["."],
        "required_disclosures": ["tool", "preview", "verification"],
        "suggestions_enabled": True,
        "natural_confidence": 0.9,
        "natural_margin": 0.1,
    }


def primary_source() -> dict:
    value = f6_primary()
    value["units"].extend((
        {"source_unit_id": "policy:tool-suggestion", "kind": "conversation_policy", "atom": "f7:policy:tool-suggestion:permitted", "polarity": "positive", "authority": 1.0},
        {"source_unit_id": "policy:tool-confirmation", "kind": "conversation_policy", "atom": "f7:policy:tool-confirmation:required", "polarity": "positive", "authority": 1.0},
    ))
    return value
