"""Canonical packed Root Mumbranes for the F7 tool contract."""

from __future__ import annotations

from pathlib import Path

from ltm_r2.codebook import CLASS_CODES, feature_mask
from ltm_r2.codec import digest, make_program, pack_program, unpack_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbraneUnit

ROOT_TOOL_DECLARATION = 7100
ROOT_FLAG = 1


def compile_root_mumbranes(root: dict, destination: Path):
    declarations = {
        "tool_contracts": root["tool_contracts"],
        "tool_limits": root["tool_limits"],
        "allowed_prefixes": root["allowed_prefixes"],
        "required_disclosures": root["required_disclosures"],
        "suggestions_enabled": root["suggestions_enabled"],
        "natural_confidence": root["natural_confidence"],
        "natural_margin": root["natural_margin"],
    }
    units = tuple(MumbraneUnit(
        "root:f7:" + name, MUMBRANE_SCHEMA, CLASS_CODES["constraint"], ROOT_TOOL_DECLARATION,
        feature_mask("context", "provenance", "identity", "integrity"), 0, 0, 0, 0,
        None, 1.0, ROOT_FLAG, digest(("f7-root", name, value)),
    ) for name, value in sorted(declarations.items()))
    program = make_program(units, (), (), (), (), tuple(sorted({unit.unit_id for unit in units} | {"root:f7"})), (("f7-root-source", __import__("json").dumps(root, sort_keys=True, separators=(",", ":"), ensure_ascii=True)),))
    manifest = pack_program(destination, program); loaded = unpack_program(destination)
    if loaded.substrate_sha256 != program.substrate_sha256 or loaded.archive_sha256 != program.archive_sha256: raise ValueError("F7_ROOT_REPLAY_MISMATCH")
    return loaded, manifest
