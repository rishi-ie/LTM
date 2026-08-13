"""Frozen experiment-local semantic extension over Mumbrane IR v1."""

ROOT = 1
PRIMARY = 2
SECONDARY = 3
GENERAL = 4
TIER_MASK = 0xF
CLAMP = 1 << 8

ROOT_CODES = {
    "profile_id": 61000,
    "state_channels": 61001,
    "optimizer_lane": 61002,
    "active_operators": 61003,
    "source_multiplier": 61004,
    "conjunction_mode": 61005,
    "path_decay": 61006,
    "alternative_margin": 61007,
    "candidate_threshold": 61008,
    "maximum_sweeps": 61009,
}
ROOT_BY_CODE = {value: key for key, value in ROOT_CODES.items()}
OPERATOR_CODES = {"if_all_then": 62000, "if_any_then": 62001}
OPERATOR_BY_CODE = {value: key for key, value in OPERATOR_CODES.items()}
ROOT_VALUE_AXIS = 100

ENUMS = {
    "profile_id": {"root-signed-v1": 1, "root-signed-v1-alias": 2},
    "state_channels": {"signed-dual": 1},
    "optimizer_lane": {"signed-energy-v0.5.1": 1},
    "active_operators": {"if_all_then": 1, "if_any_then": 2, "both": 3},
    "conjunction_mode": {"all": 1, "quorum": 2},
}
ENUMS_BY_CODE = {name: {code: value for value, code in values.items()} for name, values in ENUMS.items()}

REQUIRED_ROOT = frozenset(ROOT_CODES)
