"""Dataset isolation for public ARC task inputs and evaluator-only targets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def load_tasks(root: Path, split: str) -> list[tuple[str, dict]]:
    directory = root / "data" / split
    if not directory.exists(): raise ValueError("ARC_DATASET_MISSING")
    values = []
    for path in sorted(directory.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8")); values.append((path.stem, payload))
    if not values: raise ValueError("ARC_TASKS_MISSING")
    return values


def public_task(task_id: str, task: dict) -> dict:
    return {"task_id": task_id, "train": task["train"], "test": [{"input": item["input"]} for item in task["test"]]}


def gold_task(task_id: str, task: dict) -> dict:
    return {"task_id": task_id, "outputs": [item["output"] for item in task["test"]]}


def dataset_manifest(root: Path) -> dict:
    entries = []
    for split in ("training", "evaluation"):
        for task_id, task in load_tasks(root, split):
            entries.append({"split": split, "task_id": task_id, "sha256": hashlib.sha256(json.dumps(task, sort_keys=True, separators=(",", ":")).encode()).hexdigest()})
    return {"source": "https://github.com/arcprize/ARC-AGI-2", "tasks": entries, "task_count": len(entries)}
