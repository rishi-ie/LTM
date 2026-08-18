"""JTRQ-1 uncompressed token-prototype qualification.

The profile gate is intentionally fail-fast.  Downstream topology and BEA
qualification are authorized only after every semantic and role dimension
has perfect anchor/calibration precision and coverage.
"""

from __future__ import annotations

import hashlib
import json
import os
import resource
import socket
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import bytes_digest, canonical, digest, plain
from .odq import CONCEPTS
from .rdfq2 import model_manifest

EXPERIMENT = "JTRQ-1"
ROLES = ("entity", "negation", "conjunction", "universal", "antecedent", "consequent")
ANCHOR_ENTITY_FIRST = ("Adam", "Alice", "Anna", "Bob", "Carol", "David", "Emma", "Frank")
CALIBRATION_ENTITY_FIRST = ("Grace", "Henry", "James")
ENTITY_LAST = ("Brown", "Clark", "Davis", "Green", "Hall", "King", "Lee", "Miller")
TAUS = (0.01, 0.025, 0.05, 0.1, 0.2)
THRESHOLDS = tuple(index / 100 for index in range(50, 100))
MARGINS = tuple(index / 100 for index in range(1, 26))
CLASSIFICATIONS = {
    "pass": "JTRQ-1-A — JOINT TOKEN-RUNTIME ARCHITECTURE PASS",
    "semantic": "JTRQ-1-B — JOINT LATENT OPTIMIZATION FAILURE",
    "integrity": "JTRQ-1-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "JTRQ-1-D — EXECUTION INCOMPLETE",
}


def _install_socket_guard() -> None:
    def forbidden(*_args, **_kwargs):
        raise RuntimeError("JTRQ_NETWORK_FORBIDDEN")

    socket.socket.connect = forbidden
    socket.create_connection = forbidden


@dataclass(frozen=True, slots=True)
class TokenPrototypeSpan:
    row_id: str
    family: str
    dimension: str
    kind: str
    vector_start: int
    vector_count: int
    token_ids: tuple[int, ...]
    span_sha256: str


@dataclass(frozen=True, slots=True)
class TokenDimension:
    family: str
    dimension: str
    classes: tuple[str, ...]
    tau: float | None
    confidence_threshold: float | None
    energy_margin: float | None
    optimization_precision: float
    optimization_coverage: float
    calibration_precision: float
    calibration_coverage: float
    passed: bool
    distance_sha256: str
    dimension_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("dimension_sha256")
        return value


@dataclass(frozen=True, slots=True)
class JTRQResult:
    experiment_id: str
    classification: str
    stage: str
    first_failed_gate: str | None
    passing_dimensions: int
    required_dimensions: int
    failed_dimensions: tuple[str, ...]
    optimization_rows: int
    calibration_rows: int
    preflight_opened: bool
    blind_panel_opened: bool
    verifier_agreement: bool
    request_time_model_calls: int
    network_calls_after_acquisition: int
    runtime_v19_changed: bool
    elapsed_seconds: float
    peak_rss_kib: int
    result_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("result_sha256")
        return value


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(canonical(value))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _row(
    row_id: str, family: str, dimension: str, kind: str,
    prefix: str, marked: str, suffix: str, entity: str,
) -> dict[str, Any]:
    text = f"{prefix}{marked}{suffix}"
    start, end = len(prefix), len(prefix) + len(marked)
    skeleton = f"{prefix}<MARK>{suffix}".casefold()
    return {
        "row_id": row_id,
        "family": family,
        "dimension": dimension,
        "kind": kind,
        "text": text,
        "span_start": start,
        "span_end": end,
        "span_text": marked,
        "entity": entity,
        "skeleton_sha256": hashlib.sha256(skeleton.encode()).hexdigest(),
    }


def _semantic_rows(partition: str, per_kind: int) -> list[dict[str, Any]]:
    if per_kind not in {24, 48}:
        raise ValueError("JTRQ_DATA_COUNT_INVALID")
    positive_frames = (
        ("The current dossier assigns ", " to {entity}."),
        ("For {entity}, the recorded designation is ", "."),
        ("The verified entry concerning {entity} remains ", "."),
        ("Auditors describe {entity} with the status ", "."),
        ("In this register, {entity} carries the label ", "."),
        ("The formal classification of {entity} is ", "."),
    )
    negative_frames = (
        ("The current dossier says {entity} is not ", "."),
        ("For {entity}, the record explicitly denies ", "."),
        ("The verified entry does not classify {entity} as ", "."),
        ("Auditors state that {entity} is not ", "."),
        ("In this register, {entity} does not carry the label ", "."),
        ("The formal classification excludes ", " for {entity}."),
    )
    rows: list[dict[str, Any]] = []
    for concept_index, aliases in enumerate(CONCEPTS):
        dimension = aliases[0]
        others = [item for index, item in enumerate(CONCEPTS) if index != concept_index]
        for kind in ("positive", "negative", "neutral"):
            for index in range(per_kind):
                entity = f"J{partition.title()}S{concept_index:02d}{kind[0]}{index:02d}"
                if kind == "neutral":
                    selected = others[(index * 5 + concept_index) % len(others)]
                    phrase = selected[index % len(selected)]
                    frames = positive_frames
                else:
                    phrase = aliases[(index + (partition == "calibration")) % len(aliases)]
                    frames = positive_frames if kind == "positive" else negative_frames
                prefix, suffix = frames[(index + concept_index) % len(frames)]
                prefix = prefix.format(entity=entity)
                suffix = suffix.format(entity=entity)
                rows.append(_row(
                    f"jtrq-{partition}-s-{concept_index:02d}-{kind}-{index:02d}",
                    "semantic", dimension, kind, prefix, phrase, suffix, entity,
                ))
    return rows


def _role_parts(role: str, kind: str, entity: str, index: int) -> tuple[str, str, str]:
    left = CONCEPTS[index % len(CONCEPTS)][index % 2]
    right = CONCEPTS[(index * 5 + 3) % len(CONCEPTS)][(index + 1) % 2]
    if left == right:
        right = CONCEPTS[(index + 1) % len(CONCEPTS)][0]
    universal = "Every" if index % 2 == 0 else "All"
    if role == "entity":
        values = {
            "positive": ("The register says ", entity, f" is {left}."),
            "contrast": (f"The register says {entity} is ", left, "."),
            "neutral": ("The ", "record", f" concerning {entity} is current."),
        }
    elif role == "negation":
        values = {
            "positive": (f"The register says {entity} is ", "not", f" {left}."),
            "contrast": (f"The register says {entity} ", "is", f" {left}."),
            "neutral": ("", "Perhaps", f" {entity} is {left}."),
        }
    elif role == "conjunction":
        values = {
            "positive": (f"{entity} is {left} ", "and", f" {right}."),
            "contrast": (f"{entity} is either {left} ", "or", f" {right}."),
            "neutral": (f"{entity} is {left}; ", "also", f" the record mentions {right}."),
        }
    elif role == "universal":
        values = {
            "positive": ("", universal, f" {left} entity is {right}."),
            "contrast": ("", "Some", f" {left} entities may be {right}."),
            "neutral": ("", entity, f" is {right}."),
        }
    elif role == "antecedent":
        values = {
            "positive": (f"{universal} ", left, f" entity is {right}."),
            "contrast": (f"{universal} {right} entity is ", left, "."),
            "neutral": (f"The register says {entity} is ", left, "."),
        }
    elif role == "consequent":
        values = {
            "positive": (f"{universal} {right} entity is ", left, "."),
            "contrast": (f"{universal} ", left, f" entity is {right}."),
            "neutral": (f"The register says {entity} is ", left, "."),
        }
    else:
        raise ValueError("JTRQ_ROLE_INVALID")
    return values[kind]


def _role_rows(partition: str, per_kind: int) -> list[dict[str, Any]]:
    if per_kind not in {24, 64}:
        raise ValueError("JTRQ_DATA_COUNT_INVALID")
    rows: list[dict[str, Any]] = []
    for role_index, role in enumerate(ROLES):
        for kind in ("positive", "contrast", "neutral"):
            for index in range(per_kind):
                first = ANCHOR_ENTITY_FIRST if partition == "anchors" else CALIBRATION_ENTITY_FIRST
                entity = f"{first[index // len(ENTITY_LAST)]} {ENTITY_LAST[index % len(ENTITY_LAST)]}"
                shifted = index + role_index * 11 + (37 if partition == "calibration" else 0)
                prefix, marked, suffix = _role_parts(role, kind, entity, shifted)
                rows.append(_row(
                    f"jtrq-{partition}-r-{role_index:02d}-{kind}-{index:02d}",
                    "role", role, kind, prefix, marked, suffix, entity,
                ))
    return rows


def _preflight_rows() -> list[dict[str, Any]]:
    categories = (
        "fact", "paraphrase", "negation", "conjunction", "rule_direction",
        "two_hop", "missing_premise", "conflict", "profile_mask", "unsupported",
    )
    rows = []
    for category_index, category in enumerate(categories):
        for index in range(24):
            concepts = tuple(CONCEPTS[(category_index + index + offset) % 12][0] for offset in range(3))
            rows.append({
                "case_id": f"jtrq-preflight-{category_index:02d}-{index:02d}",
                "category": category,
                "entity": f"JPreflight{category_index:02d}E{index:02d}",
                "active_dimensions": concepts,
                "control_id": f"jtrq-preflight-control-{category_index:02d}-{index:02d}",
            })
    return rows


def write_data(anchors: str | Path, calibration: str | Path, preflight: str | Path):
    destinations = tuple(Path(item) for item in (anchors, calibration, preflight))
    if any(path.exists() for path in destinations):
        raise FileExistsError("JTRQ_ARTIFACT_EXISTS")
    anchor_rows = _semantic_rows("anchors", 48) + _role_rows("anchors", 64)
    calibration_rows = _semantic_rows("calibration", 24) + _role_rows("calibration", 24)
    preflight_rows = _preflight_rows()
    if (len(anchor_rows), len(calibration_rows), len(preflight_rows)) != (2880, 1296, 240):
        raise AssertionError("JTRQ_DATA_COUNT_INVALID")
    values = (
        {"schema": "jtrq-anchors/1", "rows": anchor_rows},
        {"schema": "jtrq-calibration/1", "rows": calibration_rows},
        {"schema": "jtrq-preflight/1", "rows": preflight_rows},
    )
    for path, value in zip(destinations, values, strict=True):
        _write(path, value)
    return {
        "anchor_rows": 2880,
        "calibration_rows": 1296,
        "preflight_cases": 240,
        "hashes": tuple((path.name, bytes_digest(path.read_bytes())) for path in destinations),
    }


class BGETokenEncoder:
    def __init__(self, model_path: str | Path):
        import torch
        from transformers import AutoModel, AutoTokenizer

        torch.set_num_threads(1)
        try:
            torch.set_num_interop_threads(1)
        except RuntimeError:
            pass
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(model_path), use_fast=True, local_files_only=True
        )
        self.model = AutoModel.from_pretrained(str(model_path), local_files_only=True).to("cpu")
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)

    def encode_marked(
        self, rows: list[dict[str, Any]], batch_size: int = 32
    ) -> tuple[list[TokenPrototypeSpan], bytes]:
        records: list[TokenPrototypeSpan] = []
        vectors: list[np.ndarray] = []
        for start in range(0, len(rows), batch_size):
            batch = rows[start : start + batch_size]
            encoded = self.tokenizer(
                [item["text"] for item in batch], padding=True, truncation=False,
                return_offsets_mapping=True, return_special_tokens_mask=True, return_tensors="pt",
            )
            if encoded["input_ids"].shape[1] > 34:
                raise ValueError("JTRQ_SENTENCE_TOKEN_LIMIT")
            offsets = encoded.pop("offset_mapping").cpu().numpy()
            special = encoded.pop("special_tokens_mask").cpu().numpy()
            with self.torch.no_grad():
                states = self.model(**encoded, return_dict=True).last_hidden_state
            values = states.detach().cpu().numpy().astype(np.float64)
            ids = encoded["input_ids"].cpu().numpy()
            mask = encoded["attention_mask"].cpu().numpy()
            for local, item in enumerate(batch):
                selected = [
                    index for index, (left, right) in enumerate(offsets[local])
                    if mask[local, index] and not special[local, index]
                    and left < item["span_end"] and right > item["span_start"]
                ]
                if not selected or len(selected) > 4:
                    raise ValueError("JTRQ_MARKED_SPAN_INVALID")
                token_values = values[local, selected]
                norms = np.linalg.norm(token_values, axis=1, keepdims=True)
                if np.any(norms <= 1e-8) or not np.isfinite(token_values).all():
                    raise ValueError("JTRQ_TOKEN_VECTOR_INVALID")
                token_values = token_values / norms
                offset = len(vectors)
                vectors.extend(np.asarray(token_values, dtype="<f4"))
                blob = np.asarray(token_values, dtype="<f4").tobytes(order="C")
                records.append(TokenPrototypeSpan(
                    item["row_id"], item["family"], item["dimension"], item["kind"],
                    offset, len(selected), tuple(int(ids[local, index]) for index in selected),
                    bytes_digest(blob),
                ))
        return records, np.asarray(vectors, dtype="<f4").tobytes(order="C")


def _sequence(records: list[TokenPrototypeSpan], blob: bytes, index: int) -> np.ndarray:
    record = records[index]
    values = np.frombuffer(blob, dtype="<f4").reshape(-1, 1024)
    return values[record.vector_start : record.vector_start + record.vector_count].astype(np.float64)


def _dtw(left: np.ndarray, right: np.ndarray) -> tuple[float, tuple[tuple[int, int], ...]]:
    costs = 1.0 - np.clip(left @ right.T, -1.0, 1.0)
    m, n = costs.shape
    values = np.full((m + 1, n + 1), np.inf, dtype=np.float64)
    paths: list[list[list[tuple[int, int]] | None]] = [[None] * (n + 1) for _ in range(m + 1)]
    values[0, 0], paths[0][0] = 0.0, []
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            choices = ((values[i - 1, j - 1], 0, i - 1, j - 1),
                       (values[i - 1, j], 1, i - 1, j),
                       (values[i, j - 1], 2, i, j - 1))
            _, _, pi, pj = min(choices, key=lambda item: (item[0], item[1]))
            values[i, j] = values[pi, pj] + costs[i - 1, j - 1]
            paths[i][j] = [*(paths[pi][pj] or []), (i - 1, j - 1)]
    path = tuple(paths[m][n] or ())
    return float(values[m, n] / len(path)), path


def _distance_matrix(
    query_records: list[TokenPrototypeSpan], query_blob: bytes, query_indices: list[int],
    bank_records: list[TokenPrototypeSpan], bank_blob: bytes, bank_indices: list[int],
) -> np.ndarray:
    output = np.empty((len(query_indices), len(bank_indices)), dtype=np.float64)
    for row, query_index in enumerate(query_indices):
        query = _sequence(query_records, query_blob, query_index)
        for column, bank_index in enumerate(bank_indices):
            bank = _sequence(bank_records, bank_blob, bank_index)
            output[row, column] = _dtw(query, bank)[0]
    return output


def _bank_energy(distances: np.ndarray, groups: tuple[np.ndarray, ...], tau: float) -> np.ndarray:
    values = []
    for indices in groups:
        logits = -distances[:, indices] / tau
        maximum = logits.max(axis=1, keepdims=True)
        values.append(-tau * (maximum[:, 0] + np.log(np.exp(logits - maximum).mean(axis=1))))
    return np.stack(values, axis=1)


def _labels(family: str, records: list[TokenPrototypeSpan], indices: list[int]) -> np.ndarray:
    if family == "semantic":
        return np.asarray([0 if records[index].kind in {"positive", "negative"} else 1 for index in indices])
    return np.asarray([
        {"positive": 0, "contrast": 1, "neutral": 2}[records[index].kind]
        for index in indices
    ])


def _configuration(
    train_distance: np.ndarray, train_labels: np.ndarray,
    calibration_distance: np.ndarray, calibration_labels: np.ndarray,
    group_count: int,
) -> tuple[dict[str, float] | None, dict[str, Any]]:
    groups = tuple(np.flatnonzero(train_labels == label) for label in range(group_count))
    candidates, diagnostics = [], []
    for tau in TAUS:
        split_metrics = []
        total_correct = 0
        counterexamples = []
        for name, distances, labels in (
            ("optimization", train_distance, train_labels),
            ("calibration", calibration_distance, calibration_labels),
        ):
            energy = _bank_energy(distances, groups, tau)
            logits = -energy / tau
            logits -= logits.max(axis=1, keepdims=True)
            probability = np.exp(logits)
            probability /= probability.sum(axis=1, keepdims=True)
            selected = probability.argmax(axis=1)
            correct = selected == labels
            total_correct += int(correct.sum())
            confidence = probability[np.arange(len(labels)), labels]
            ordered = np.sort(energy, axis=1)
            margin = ordered[:, 1] - ordered[:, 0]
            split_metrics.append({
                "name": name,
                "accuracy": float(correct.mean()),
                "minimum_confidence": float(confidence.min()),
                "minimum_margin": float(margin.min()),
            })
            counterexamples.extend((name, int(index), int(labels[index]), int(selected[index]))
                                   for index in np.flatnonzero(~correct))
        diagnostics.append((total_correct, tau, split_metrics, counterexamples))
        if all(item["accuracy"] == 1.0 for item in split_metrics):
            minimum_confidence = min(item["minimum_confidence"] for item in split_metrics)
            minimum_margin = min(item["minimum_margin"] for item in split_metrics)
            thresholds = [value for value in THRESHOLDS if value <= minimum_confidence]
            margins = [value for value in MARGINS if value <= minimum_margin]
            if thresholds and margins:
                candidates.append({
                    "tau": tau, "threshold": max(thresholds), "margin": max(margins),
                    "minimum_confidence": minimum_confidence,
                    "minimum_margin": minimum_margin,
                })
    chosen = min(candidates, key=lambda item: (-item["margin"], -item["threshold"], item["tau"])) if candidates else None
    best = max(diagnostics, key=lambda item: (item[0], -item[1]))
    return chosen, {
        "best_tau": best[1], "splits": best[2],
        "counterexamples": tuple(best[3]), "configuration": chosen,
    }


def _load(path: str | Path, schema: str, count: int) -> tuple[list[dict[str, Any]], str]:
    blob = Path(path).read_bytes()
    value = json.loads(blob)
    if value.get("schema") != schema or len(value.get("rows", ())) != count:
        raise ValueError("JTRQ_DATA_MANIFEST_INVALID")
    return value["rows"], bytes_digest(blob)


def build_profile(
    model_path: str | Path, anchors_path: str | Path, calibration_path: str | Path,
    preflight_path: str | Path, artifact_dir: str | Path,
) -> dict[str, Any]:
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("JTRQ_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    manifest = model_manifest(model_path)
    anchors, anchors_sha = _load(anchors_path, "jtrq-anchors/1", 2880)
    calibration, calibration_sha = _load(calibration_path, "jtrq-calibration/1", 1296)
    _preflight, preflight_sha = _load(preflight_path, "jtrq-preflight/1", 240)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    _install_socket_guard()
    encoder = BGETokenEncoder(model_path)
    anchor_records, anchor_blob = encoder.encode_marked(anchors)
    calibration_records, calibration_blob = encoder.encode_marked(calibration)
    (destination / "anchor-token-vectors.f32").write_bytes(anchor_blob)
    (destination / "calibration-token-vectors.f32").write_bytes(calibration_blob)
    _write(destination / "anchor-spans.json", tuple(anchor_records))
    _write(destination / "calibration-spans.json", tuple(calibration_records))
    _write(destination / "model-manifest.json", manifest)

    dimensions: list[TokenDimension] = []
    scorecard: list[dict[str, Any]] = []
    for family, dimension in (
        *(("semantic", aliases[0]) for aliases in CONCEPTS),
        *(("role", role) for role in ROLES),
    ):
        train_indices = [index for index, item in enumerate(anchor_records)
                         if item.family == family and item.dimension == dimension]
        cal_indices = [index for index, item in enumerate(calibration_records)
                       if item.family == family and item.dimension == dimension]
        train_distance = _distance_matrix(
            anchor_records, anchor_blob, train_indices,
            anchor_records, anchor_blob, train_indices,
        )
        calibration_distance = _distance_matrix(
            calibration_records, calibration_blob, cal_indices,
            anchor_records, anchor_blob, train_indices,
        )
        train_labels = _labels(family, anchor_records, train_indices)
        calibration_labels = _labels(family, calibration_records, cal_indices)
        configuration, diagnostics = _configuration(
            train_distance, train_labels, calibration_distance, calibration_labels,
            2 if family == "semantic" else 3,
        )
        distance_hash = bytes_digest(
            np.asarray(train_distance, dtype="<f8").tobytes()
            + np.asarray(calibration_distance, dtype="<f8").tobytes()
        )
        splits = diagnostics["splits"]
        base = TokenDimension(
            family, dimension,
            ("match", "neutral") if family == "semantic" else ("positive", "contrast", "neutral"),
            None if configuration is None else configuration["tau"],
            None if configuration is None else configuration["threshold"],
            None if configuration is None else configuration["margin"],
            splits[0]["accuracy"], 1.0 if configuration else 0.0,
            splits[1]["accuracy"], 1.0 if configuration else 0.0,
            configuration is not None, distance_hash, "",
        )
        item = replace(base, dimension_sha256=digest(("jtrq-token-dimension/1", base.payload())))
        dimensions.append(item)
        scorecard.append({
            "family": family, "dimension": dimension, "passed": item.passed,
            "distance_sha256": distance_hash, "diagnostics": diagnostics,
            "dimension_sha256": item.dimension_sha256,
        })

    from .jtrq_verify import verify_profile

    verification = verify_profile(
        tuple(anchor_records), anchor_blob, tuple(calibration_records), calibration_blob,
        tuple(scorecard),
    )
    _write(destination / "token-dimensions.json", tuple(dimensions))
    _write(destination / "scorecard.json", tuple(scorecard))
    _write(destination / "verification.json", verification)
    failed = tuple(f"{item.family}:{item.dimension}" for item in dimensions if not item.passed)
    counterexamples = tuple({
        "family": item["family"], "dimension": item["dimension"],
        "counterexamples": item["diagnostics"]["counterexamples"],
        "splits": item["diagnostics"]["splits"],
    } for item in scorecard if not item["passed"])
    _write(destination / "counterexamples.json", counterexamples)
    _write(destination / "data-manifests.json", {
        "anchors": anchors_sha, "calibration": calibration_sha, "preflight": preflight_sha,
    })
    passed = not failed and bool(verification["verified"])
    classification = CLASSIFICATIONS["pass"] if passed else CLASSIFICATIONS["semantic"]
    stage = "profile_ready" if passed else "token_dimension_profile_failed"
    first_failed = None if passed else "semantic/role token-prototype accuracy and coverage"
    base_result = JTRQResult(
        EXPERIMENT, classification, stage, first_failed, 18 - len(failed), 18, failed,
        len(anchors), len(calibration), False, False, bool(verification["verified"]),
        0, 0, False, time.monotonic() - started,
        int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), "",
    )
    result = replace(base_result, result_sha256=digest(("jtrq-result/1", base_result.payload())))
    _write(destination / "result.json", result)
    return plain(result)


def freeze(profile_dir: str | Path, model_path: str | Path, artifact_dir: str | Path):
    del model_path, artifact_dir
    result = json.loads((Path(profile_dir) / "result.json").read_text())
    if result["classification"] != CLASSIFICATIONS["pass"]:
        raise ValueError("JTRQ_PROFILE_NOT_QUALIFIED_PREFLIGHT_AND_BLIND_PANEL_MUST_REMAIN_UNOPENED")
    raise NotImplementedError("JTRQ_FREEZE_REQUIRES_PASSED_PREFLIGHT")


def qualify(sealed_dir: str | Path, panel: str | Path, artifact_dir: str | Path):
    del sealed_dir, panel, artifact_dir
    raise ValueError("JTRQ_BLIND_QUALIFICATION_NOT_AUTHORIZED")
