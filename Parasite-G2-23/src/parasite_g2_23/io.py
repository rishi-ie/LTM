from __future__ import annotations

import json
import os
from dataclasses import asdict, is_dataclass
from pathlib import Path


def _plain(value: object) -> object:
    if is_dataclass(value):
        return _plain(asdict(value))
    if isinstance(value, bytes):
        return value.decode("utf-8")
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    return value


def write_json(path: Path, value: object, *, immutable: bool = False) -> None:
    if immutable and path.exists():
        raise FileExistsError(f"G223_IMMUTABLE:{path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(_plain(value), sort_keys=True, indent=2, ensure_ascii=False))
    os.replace(temporary, path)


def write_jsonl(path: Path, values: list[object], *, immutable: bool = False) -> None:
    if immutable and path.exists():
        raise FileExistsError(f"G223_IMMUTABLE:{path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(_plain(value), sort_keys=True, ensure_ascii=False) + "\n" for value in values))
    os.replace(temporary, path)

