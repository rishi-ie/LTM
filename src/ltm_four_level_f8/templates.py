"""Reference F8 Root and Primary templates."""

from __future__ import annotations

from ltm_four_level_f7.templates import primary_source as f7_primary, root_template as f7_root
from .contracts import FLOORS, SELECTORS, TOOLS


def root_template(profile_id: str = "parasite-f8-plans-v1") -> dict:
    return {
        "root_revision": "f8-root/1",
        "profile_id": profile_id,
        "base_root": f7_root(),
        "plan_contract": {
            **FLOORS,
            "enabled": True,
            "topology": "linear",
            "planned_writes": True,
            "write_position": "final_only",
            "read_compute_delegation": "plan_confirmation",
            "write_confirmation": "separate_exact_token",
            "failure_policy": "stop_and_preserve",
            "automatic_retry": False,
            "permitted_tools": list(TOOLS),
            "permitted_selectors": sorted(SELECTORS),
        },
        "required_disclosures": ["plan", "steps", "dependencies", "confirmation", "verification"],
        "suggestions_enabled": True,
        "natural_confidence": 0.9,
        "natural_margin": 0.1,
    }


def primary_source() -> dict:
    value = f7_primary()
    value["units"].extend((
        {"source_unit_id": "policy:plan-suggestion", "kind": "conversation_policy", "atom": "f8:policy:plan-suggestion:permitted", "polarity": "positive", "authority": 1.0},
        {"source_unit_id": "policy:plan-confirmation", "kind": "conversation_policy", "atom": "f8:policy:plan-confirmation:required", "polarity": "positive", "authority": 1.0},
    ))
    return value

