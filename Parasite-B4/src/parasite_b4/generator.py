from __future__ import annotations

import random

from .contracts import Factor, Literal


def build_cases(count: int, *, seed: int) -> list[dict]:
    rng = random.Random(seed)
    cases = []
    for index in range(count):
        depth = (index % 20) + 1
        family = index % 3
        prefix = ("animal", "object", "person")[family]
        atoms = [Literal(f"{prefix}_{index}_{step}") for step in range(depth + 1)]
        factors = [Factor(f"f-{index}-{step}", (atoms[step],), atoms[step + 1], source_key=f"generated-{seed}") for step in range(depth)]
        kind = index % 4
        if kind == 0:
            premises = (atoms[0],); query = atoms[-1]; label = "true"
        elif kind == 1:
            premises = (atoms[0],); query = atoms[-1].opposite(); label = "false"
        elif kind == 2:
            premises = (atoms[0],); query = Literal(f"unrelated_{index}"); label = "unknown"
        else:
            premises = (atoms[0], atoms[-1].opposite()); query = atoms[-1]; label = "inconsistent"
        rng.shuffle(factors)
        cases.append({"case_id": f"b4-generated-{seed}-{index:05d}", "depth": depth, "premises": premises, "factors": tuple(factors), "query": query, "label": label})
    return cases
