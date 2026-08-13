from __future__ import annotations

import hashlib
import json


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=lambda x: x.__dict__)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()
