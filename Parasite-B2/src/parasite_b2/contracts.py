from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class PolicyInstruction:
    opcode: str


@dataclass(frozen=True, slots=True)
class CompiledArcPolicy:
    policy_id: str
    revision: str
    stages: tuple[str, ...]
    enabled_hypothesis_families: tuple[str, ...]
    invariance_requirements: tuple[str, ...]
    residual_actions: tuple[str, ...]
    ranking_terms: tuple[str, ...]
    diversity_requirement: bool
    policy_hash: str
    factual_operations: tuple[()] = ()
