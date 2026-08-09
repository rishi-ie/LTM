from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class PrimitiveSchema:
    name: str
    input_type: str
    output_type: str
    parameter_types: tuple[str, ...]
    complexity: int
    inverse: str | None
    semantic_hash: str


@dataclass(frozen=True, slots=True)
class MacroSchema:
    operations: tuple[str, ...]
    support_count: int
    structural_signatures: tuple[str, ...]
    macro_hash: str


@dataclass(frozen=True, slots=True)
class CandidateProgramState:
    program: tuple[str, ...]
    inferred_input_type: str
    inferred_output_type: str
    parameter_bindings: tuple[tuple[str, object], ...]
    cell_residual: float
    dimension_residual: float
    object_residual: float
    relation_residual: float
    unexplained_regions: tuple[tuple[int, int], ...]
    complexity: int
    energy: float
    parent_hash: str
