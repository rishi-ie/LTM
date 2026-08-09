from __future__ import annotations

import hashlib
import json
from pathlib import Path


def load_tasks(root: Path, split: str) -> list[tuple[str, dict]]:
    directory = root / "data" / split
    if not directory.exists(): raise ValueError("ARC_DATASET_MISSING")
    return [(path.stem, json.loads(path.read_text(encoding="utf-8"))) for path in sorted(directory.glob("*.json"))]


def public_task(task_id: str, task: dict) -> dict: return {"task_id": task_id, "train": task["train"], "test": [{"input": item["input"]} for item in task["test"]]}
def gold_task(task_id: str, task: dict) -> dict: return {"task_id": task_id, "outputs": [item["output"] for item in task["test"]]}


def shadow_tasks(root: Path) -> list[tuple[str, dict]]:
    excluded = {"8b28cd80", "cbded52d", "705a3229", "0d3d703e", "2bcee788", "5d588b4d", "3428a4f5", "b527c5c6", "3bd67248", "67e8384a", "b9b7f026", "28bf18c6", "2281f1f4", "ed74f2f2", "42a15761", "320afe60", "363442ee", "67a3c6ac", "48634b99"}
    values = [item for item in load_tasks(root, "training") if item[0] not in excluded]
    return sorted(values, key=lambda item: hashlib.sha256(("b2-shadow:" + item[0]).encode()).hexdigest())[:40]
