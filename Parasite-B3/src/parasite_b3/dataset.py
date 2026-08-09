"""B3 split construction without exposing protected task targets to runtime."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def load_tasks(root: Path, split: str) -> list[tuple[str, dict]]:
    directory = root / "data" / split
    if not directory.exists(): raise ValueError("ARC_DATASET_MISSING")
    return [(path.stem, json.loads(path.read_text(encoding="utf-8"))) for path in sorted(directory.glob("*.json"))]


def _ids(path: Path) -> set[str]:
    if not path.exists(): return set()
    try: return {item["task_id"] for item in json.loads(path.read_text())}
    except (json.JSONDecodeError, KeyError, TypeError): return set()


def b3_split(root: Path, b1_shadow: Path, b2_shadow: Path) -> dict[str, list[tuple[str, dict]]]:
    excluded = _ids(b1_shadow) | _ids(b2_shadow)
    remaining = [item for item in load_tasks(root, "training") if item[0] not in excluded]
    ordered = sorted(remaining, key=lambda item: hashlib.sha256(("b3-shadow:" + item[0]).encode()).hexdigest())
    shadow, development = ordered[:60], ordered[60:]
    if len(shadow) != 60 or len(development) != 880: raise ValueError("B3_SPLIT_SIZE_INVALID")
    return {"shadow": shadow, "development": development}


def public_task(task_id: str, task: dict) -> dict: return {"task_id": task_id, "train": task["train"], "test": [{"input": row["input"]} for row in task["test"]]}
def gold_task(task_id: str, task: dict) -> dict: return {"task_id": task_id, "outputs": [row["output"] for row in task["test"]]}
