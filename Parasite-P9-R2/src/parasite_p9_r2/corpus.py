from __future__ import annotations

from dataclasses import dataclass

from parasite_v051.contracts import Atom, Clamp, Factor, Field, Query

DEPTHS = (1, 2, 4, 8, 16, 32, 40, 64, 96, 128, 192, 256)
FAMILIES = ("chain", "conjunction", "disjunction", "negative", "exception", "identity", "convergence", "competing", "mixed")

@dataclass(frozen=True)
class CapacityCase:
    case_id: str
    family: str
    depth: int
    field: Field
    query: Query
    expected: str = "candidate"

def _chain(case_id, depth, family="chain"):
    atoms = tuple(Atom(f"a{i}", "holds", (str(i),)) for i in range(depth + 1))
    factors = tuple(Factor(f"f{i}", "if_all_then", ((f"a{i}", 1),), (f"a{i+1}", 1), "primary", 1.0) for i in range(depth))
    field = Field(atoms, factors, (Clamp("a0", 1),))
    return CapacityCase(case_id, family, depth, field, Query(f"q-{case_id}", f"a{depth}", 1, (("a0", 1),)))

def build_capacity_cases(variants=3):
    cases = []
    for family in FAMILIES:
        for depth in DEPTHS:
            for variant in range(variants):
                cases.append(_chain(f"{family}-{depth}-{variant}", depth, family))
    return tuple(cases)

def build_long_chain(depth):
    return _chain(f"linear-{depth}", depth, "chain")
