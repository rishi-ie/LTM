"""F6 reference Root and Primary sources."""

from copy import deepcopy

from ltm_four_level_f5.templates import root_template as _root, primary_source as _primary


def root_template():
    value = _root("parasite-f6-natural-v1"); value["optimizer"]["candidate_threshold"] = 0.9; value["optimizer"]["alternative_margin"] = 0.1; return value


def primary_source():
    value = _primary("Parasite F6", "brief"); value["units"].extend((
        {"source_unit_id": "policy:greeting", "kind": "conversation_policy", "atom": "f6:policy:greeting:permitted", "polarity": "positive", "authority": 1.0},
        {"source_unit_id": "policy:followup", "kind": "conversation_policy", "atom": "f6:policy:focused-followup:permitted", "polarity": "positive", "authority": 1.0},
    )); return value
