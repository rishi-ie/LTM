"""Packed Root Mumbranes for the F8 plan contract."""

from __future__ import annotations

from pathlib import Path

from ltm_r2.codebook import CLASS_CODES, feature_mask
from ltm_r2.codec import digest, make_program, pack_program, unpack_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbraneUnit

ROOT_PLAN_DECLARATION = 8100


def compile_root_mumbranes(root: dict, destination: Path):
    declarations = {key: root[key] for key in ("plan_contract", "required_disclosures", "suggestions_enabled", "natural_confidence", "natural_margin")}
    units = tuple(MumbraneUnit("root:f8:" + name, MUMBRANE_SCHEMA, CLASS_CODES["constraint"], ROOT_PLAN_DECLARATION, feature_mask("context", "provenance", "identity", "integrity"), 0, 0, 0, 0, None, 1.0, 1, digest(("f8-root", name, value))) for name, value in sorted(declarations.items()))
    archive = (("f8-root-source", __import__("json").dumps(root, sort_keys=True, separators=(",", ":"), ensure_ascii=True)),)
    program = make_program(units, (), (), (), (), tuple(sorted({unit.unit_id for unit in units} | {"root:f8"})), archive)
    manifest = pack_program(destination, program); loaded = unpack_program(destination)
    if (loaded.substrate_sha256, loaded.archive_sha256) != (program.substrate_sha256, program.archive_sha256): raise ValueError("F8_ROOT_REPLAY_MISMATCH")
    return loaded, manifest
