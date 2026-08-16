"""Controlled prose, vector fields, and evaluator-isolated VNM-0 gold."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np

TRAIN_TEMPLATES = (
    "From {left}, the signal passes to {right}.",
    "The route leaves {left} and arrives at {right}.",
    "A courier travels from {left} toward {right}.",
    "Starting at {left}, the marked passage ends at {right}.",
)
HELDOUT_TEMPLATES = (
    "The channel beginning at {left} terminates at {right}.",
    "Travel proceeds out of {left} into {right}.",
    "{left} is the departure point, while {right} is the arrival point.",
    "A directed passage connects {left} onward to {right}.",
)
PROMPT_TEMPLATES = (
    "Trace the route from {left} to {right}.",
    "Which passages lead from {left} into {right}?",
    "Find the directed route beginning at {left} and ending at {right}.",
)
ADJECTIVES = (
    "amber", "azure", "brisk", "calm", "cobalt", "coral", "crimson", "dawn",
    "ember", "frost", "golden", "indigo", "ivory", "jade", "lunar", "misty",
    "opal", "quiet", "rapid", "silver", "solar", "teal", "umber", "violet",
)
NOUNS = (
    "acorn", "beacon", "cedar", "delta", "falcon", "garden", "harbor", "island",
    "junction", "lantern", "meadow", "orchard", "pavilion", "quarry", "ridge", "summit",
    "tower", "valley", "willow", "zenith", "bridge", "canyon", "forest", "grove",
)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _write_jsonl(path: Path, rows: list[dict[str, object]] | tuple[dict[str, object], ...]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    os.replace(temporary, path)


def load_jsonl(path: Path) -> tuple[dict[str, object], ...]:
    return tuple(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _name(namespace: str, index: int) -> str:
    adjective = ADJECTIVES[(index * 7 + len(namespace)) % len(ADJECTIVES)]
    noun = NOUNS[(index * 11 + sum(map(ord, namespace))) % len(NOUNS)]
    return f"{namespace} {adjective} {noun} {index:05d}"


def training_records(count: int, seed: int) -> tuple[dict[str, str], ...]:
    rng = np.random.default_rng(seed)
    base_count = max(1, count // 4)
    base: list[dict[str, str]] = []
    for index in range(base_count):
        left = _name("training", index * 3)
        bridge = _name("training", index * 3 + 1)
        right = _name("training", index * 3 + 2)
        template_left = TRAIN_TEMPLATES[index % len(TRAIN_TEMPLATES)]
        template_right = TRAIN_TEMPLATES[(index + 1) % len(TRAIN_TEMPLATES)]
        base.append({
            "left": template_left.format(left=left, right=bridge),
            "right": template_right.format(left=bridge, right=right),
            "prompt": PROMPT_TEMPLATES[index % len(PROMPT_TEMPLATES)].format(left=left, right=right),
        })
    rows = [base[int(value)] for value in rng.integers(0, len(base), size=count)]
    return tuple(rows)


def write_training(workspace: Path, count: int, seed: int) -> dict[str, object]:
    rows = training_records(count, seed)
    _write_jsonl(workspace / "training" / "pairs.jsonl", list(rows))
    return {"pairs": len(rows), "unique_texts": len({value for row in rows for value in row.values()})}


def _unit(rng: np.random.Generator, dimension: int) -> np.ndarray:
    value = rng.normal(size=dimension)
    return value / max(float(np.linalg.norm(value)), 1e-8)


def _slot_bank(rng: np.random.Generator, primary: np.ndarray, slots: int) -> np.ndarray:
    values = [primary]
    for _ in range(slots - 1):
        values.append(_unit(rng, len(primary)))
    return np.asarray(values, dtype=np.float32)


def _source_records(field_id: str, texts: list[str]) -> tuple[str, list[dict[str, object]]]:
    document = "\n".join(texts)
    source_sha = hashlib.sha256(document.encode()).hexdigest()
    records: list[dict[str, object]] = []
    offset = 0
    for index, text in enumerate(texts):
        semantic_hash = hashlib.sha256(f"{source_sha}:{offset}:{offset + len(text)}".encode()).hexdigest()
        records.append({
            "mumbrane_id": f"{field_id}:m:{index:04d}", "source_id": f"{field_id}:source",
            "source_sha256": source_sha, "char_start": offset, "char_end": offset + len(text),
            "semantic_hash": semantic_hash, "text": text,
        })
        offset += len(text) + 1
    return document, records


def _make_field(
    split: str,
    panel: str,
    field_index: int,
    size: int,
    slots: int,
    dimension: int,
    seed: int,
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]], dict[str, np.ndarray] | None]:
    field_id = f"{split}:{panel}:field:{field_index:05d}"
    rng = np.random.default_rng(seed)
    templates = HELDOUT_TEMPLATES if split != "training" else TRAIN_TEMPLATES
    texts: list[str] = []
    paths: list[tuple[int, ...]] = []
    node_names: list[str] = []
    source_nodes: list[int] = []
    target_nodes: list[int] = []
    component_count = max(1, size // 4)
    for component in range(component_count):
        nodes = [_name(f"{split} realm {field_index}", component * 5 + item) for item in range(5)]
        base = len(node_names)
        node_names.extend(nodes)
        edge_indexes = []
        for edge in range(4):
            edge_indexes.append(len(texts))
            texts.append(templates[(component + edge) % len(templates)].format(left=nodes[edge], right=nodes[edge + 1]))
            source_nodes.append(base + edge); target_nodes.append(base + edge + 1)
        for depth in range(1, 5):
            for start in range(5 - depth):
                paths.append(tuple(edge_indexes[start:start + depth]))
    while len(texts) < size:
        left = _name(f"{split} distractor {field_index}", len(node_names))
        right = _name(f"{split} distractor {field_index}", len(node_names) + 1)
        base = len(node_names); node_names.extend((left, right))
        texts.append(templates[len(texts) % len(templates)].format(left=left, right=right))
        source_nodes.append(base); target_nodes.append(base + 1)
    texts = texts[:size]; source_nodes = source_nodes[:size]; target_nodes = target_nodes[:size]
    paths = [path for path in paths if max(path) < size]
    document, records = _source_records(field_id, texts)
    field = {
        "field_id": field_id, "panel": panel, "size": size, "slots": slots,
        "document": document, "records": records, "texts": texts,
    }
    public_cases: list[dict[str, object]] = []
    gold_cases: list[dict[str, object]] = []
    node_vectors = np.asarray([_unit(rng, dimension) for _ in node_names], dtype=np.float32)
    query_start: list[np.ndarray] = []; query_goal: list[np.ndarray] = []
    for case_index, path in enumerate(paths):
        start_name = node_names[source_nodes[path[0]]]; goal_name = node_names[target_nodes[path[-1]]]
        prompt = PROMPT_TEMPLATES[case_index % len(PROMPT_TEMPLATES)].format(left=start_name, right=goal_name)
        case_id = f"{field_id}:case:{case_index:04d}"
        query_start.append(_slot_bank(rng, node_vectors[source_nodes[path[0]]], slots))
        query_goal.append(_slot_bank(rng, node_vectors[target_nodes[path[-1]]], slots))
        public_cases.append({
            "case_id": case_id, "field_id": field_id, "query_index": case_index,
            "prompt": prompt, "maximum_depth": 4,
        })
        gold_cases.append({
            "case_id": case_id, "panel": panel, "intended_path": path, "depth": len(path),
            "answerable": True, "field_size": size, "slots": slots,
        })
    arrays = None
    if panel in {"oracle", "noise"}:
        inbound = np.asarray([_slot_bank(rng, node_vectors[index], slots) for index in source_nodes], dtype=np.float32)
        outbound = np.asarray([_slot_bank(rng, node_vectors[index], slots) for index in target_nodes], dtype=np.float32)
        if panel == "noise":
            epsilon = .01
            inbound += rng.normal(scale=epsilon, size=inbound.shape).astype(np.float32)
            outbound += rng.normal(scale=epsilon, size=outbound.shape).astype(np.float32)
            query_start = [value + rng.normal(scale=epsilon, size=value.shape) for value in query_start]
            query_goal = [value + rng.normal(scale=epsilon, size=value.shape) for value in query_goal]
            for row in gold_cases:
                row["epsilon_q"] = epsilon; row["epsilon_b"] = epsilon
        content = np.asarray([
            (node_vectors[source] + node_vectors[target]) / max(float(np.linalg.norm(node_vectors[source] + node_vectors[target])), 1e-8)
            for source, target in zip(source_nodes, target_nodes, strict=True)
        ], dtype=np.float32)
        arrays = {
            "content": content, "inbound": inbound, "outbound": outbound,
            "confidence": np.ones(size, dtype=np.float32),
            "query_start": np.asarray(query_start, dtype=np.float32),
            "query_goal": np.asarray(query_goal, dtype=np.float32),
            "query_content": np.asarray([
                (left[0] + right[0]) / max(float(np.linalg.norm(left[0] + right[0])), 1e-8)
                for left, right in zip(query_start, query_goal, strict=True)
            ], dtype=np.float32),
        }
    return field, public_cases, gold_cases, arrays


def _make_append_field(
    split: str, field_index: int, size: int, slots: int, dimension: int, seed: int,
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]], None]:
    field_id = f"{split}:append:field:{field_index:05d}"
    templates = HELDOUT_TEMPLATES
    nodes = [_name(f"{split} append {field_index}", item) for item in range(4)]
    first = templates[0].format(left=nodes[0], right=nodes[1])
    missing = templates[1].format(left=nodes[1], right=nodes[2])
    last = templates[2].format(left=nodes[2], right=nodes[3])
    texts = [first, last]
    cursor = 4
    while len(texts) < max(2, size - 1):
        left = _name(f"{split} append distractor {field_index}", cursor)
        right = _name(f"{split} append distractor {field_index}", cursor + 1)
        texts.append(templates[len(texts) % len(templates)].format(left=left, right=right))
        cursor += 2
    document, records = _source_records(field_id, texts)
    append_document, append_records = _source_records(f"{field_id}:append", [missing])
    prompt = PROMPT_TEMPLATES[field_index % len(PROMPT_TEMPLATES)].format(left=nodes[0], right=nodes[3])
    case_id = f"{field_id}:case:0000"
    field = {
        "field_id": field_id, "panel": "append", "size": len(texts), "slots": slots,
        "document": document, "records": records, "texts": texts,
        "append_document": append_document, "append_records": append_records, "append_texts": [missing],
    }
    public = [{"case_id": case_id, "field_id": field_id, "query_index": 0, "prompt": prompt, "maximum_depth": 4}]
    gold = [{
        "case_id": case_id, "panel": "append", "intended_path": (0, len(texts), 1),
        "depth": 3, "answerable": False, "field_size": len(texts), "slots": slots,
    }]
    return field, public, gold, None


def _save_field(root: Path, field: dict[str, object], arrays: dict[str, np.ndarray] | None) -> None:
    field_id = str(field["field_id"])
    safe = hashlib.sha256(field_id.encode()).hexdigest()[:20]
    source_path = root / "sources" / f"{safe}.json"
    _write_json(source_path, field)
    if arrays is not None:
        vector_path = root / "public" / "fields" / f"{safe}.npz"
        vector_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(vector_path, **arrays)


def build_cases(
    workspace: Path,
    split: str,
    panel_counts: dict[str, int],
    field_sizes: list[int],
    dimension: int,
    seed: int,
) -> dict[str, object]:
    root = workspace / "datasets" / split
    public: list[dict[str, object]] = []
    gold: list[dict[str, object]] = []
    fields: list[dict[str, object]] = []
    for panel_index, (panel, target) in enumerate(panel_counts.items()):
        produced = 0; field_index = 0
        while produced < target:
            size = field_sizes[field_index % len(field_sizes)]
            slots = (1, 2, 4, 8)[field_index % 4]
            if panel == "append":
                field, cases, hidden, arrays = _make_append_field(
                    split, field_index, min(size, 64), slots, dimension,
                    seed + panel_index * 100000 + field_index,
                )
            else:
                field, cases, hidden, arrays = _make_field(
                    split, panel, field_index, size, slots, dimension,
                    seed + panel_index * 100000 + field_index,
                )
            keep = min(len(cases), target - produced)
            cases = cases[:keep]; hidden = hidden[:keep]
            if arrays is not None:
                arrays["query_start"] = arrays["query_start"][:keep]
                arrays["query_goal"] = arrays["query_goal"][:keep]
                arrays["query_content"] = arrays["query_content"][:keep]
            _save_field(root, field, arrays)
            safe = hashlib.sha256(str(field["field_id"]).encode()).hexdigest()[:20]
            fields.append({
                "field_id": field["field_id"], "panel": panel, "size": size, "slots": slots,
                "source_file": f"sources/{safe}.json", "vector_file": f"fields/{safe}.npz",
            })
            public.extend(cases); gold.extend(hidden)
            produced += keep; field_index += 1
    _write_jsonl(root / "public" / "fields.jsonl", fields)
    _write_jsonl(root / "public" / "cases.jsonl", public)
    _write_jsonl(root / "evaluator-gold" / "gold.jsonl", gold)
    result = {"split": split, "cases": len(public), "fields": len(fields), "panels": panel_counts}
    _write_json(root / "manifest.json", result)
    return result
