from __future__ import annotations

from dataclasses import asdict, dataclass

from .contracts import digest
from .dsl import _EXPANDED, _OLD


@dataclass(frozen=True, slots=True)
class Primitive:
    name: str
    input_kind: str = "Grid"
    output_kind: str = "Grid"
    complexity: int = 1


def manifest(expanded: bool) -> dict:
    values = [asdict(Primitive(name, complexity=0 if name == "identity" else 1)) for name in (_EXPANDED if expanded else _OLD)]
    return {"revision": "arc-generic-priors-b2-v1", "expanded": expanded, "primitives": values, "prior_field_hash": digest(values), "task_specific_bodies": 0}
