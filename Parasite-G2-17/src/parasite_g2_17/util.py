from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass


def canonical(value: object) -> str:
    return json.dumps(asdict(value) if is_dataclass(value) else value, sort_keys=True, separators=(",", ":"), default=str)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()
