from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass


def canonical(value: object) -> str:
    def default(item: object):
        if is_dataclass(item):
            return asdict(item)
        raise TypeError(type(item).__name__)

    return json.dumps(value, default=default, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()
