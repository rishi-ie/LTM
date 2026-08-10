from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass


def canonical(value: object) -> str:
    return json.dumps(value, default=asdict if is_dataclass(value) else str, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()
