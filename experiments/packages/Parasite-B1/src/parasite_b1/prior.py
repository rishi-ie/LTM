"""Frozen generic visual-spatial prior manifest; never contains ARC tasks."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class Primitive:
    name: str; input_kind: str; output_kind: str; complexity: int


_NAMES = (
    "identity", "rotate90", "rotate180", "rotate270", "reflect_horizontal",
    "reflect_vertical", "transpose", "recolor", "crop_nonbackground", "fill_bbox",
)


def build_prior() -> tuple[Primitive, ...]:
    # Only primitives with registered deterministic executors are opened.
    return tuple(Primitive(name, "Grid", "Grid", 0 if name == "identity" else 1) for name in _NAMES)


def manifest() -> dict:
    values = [asdict(item) for item in build_prior()]
    return {"revision": "arc-generic-priors-v1", "primitives": values, "prior_field_hash": hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest(), "task_specific_bodies": 0}
