"""Closed experiment-local vocabulary over canonical Mumbrane IR v1."""

ROOT, PRIMARY, SECONDARY, WEIGHT = 1, 2, 3, 4
TIER_MASK = 0xF
TIER_NAMES = {PRIMARY: "primary", SECONDARY: "secondary", WEIGHT: "weight"}
TIER_CODES = {value: key for key, value in TIER_NAMES.items()}

ROOT_VALUE_AXIS = 100
ROOT_CODES = {
    "profile_id": 64000, "active_operators": 64001, "conjunction_mode": 64002,
    "source_multiplier": 64003, "path_decay": 64004, "candidate_threshold": 64005,
    "alternative_margin": 64006, "maximum_sweeps": 64007, "primary_weight": 64008,
    "secondary_weight": 64009, "weight_weight": 64010, "mandatory_tension": 64011,
}
ROOT_BY_CODE = {value: key for key, value in ROOT_CODES.items()}
ROOT_ENUMS = {
    "profile_id": {"f2-fixed-root-v1": 1}, "active_operators": {"both": 1},
    "conjunction_mode": {"all": 1}, "mandatory_tension": {True: 1},
}
ROOT_ENUMS_BY_CODE = {name: {code: value for value, code in rows.items()} for name, rows in ROOT_ENUMS.items()}

ATOM = 65000
FACT = 65001
RULE_ALL = 65002
RULE_ANY = 65003
IDENTITY = 65004
CONVERSATION_BRIEF = 65005
CONVERSATION_EVIDENCE = 65006
CORRECTION = 65007

SESSION_AXIS = 101
AUTHORITY_AXIS = 102
POLARITY_AXIS = 103
PROVENANCE_AXIS = 104

