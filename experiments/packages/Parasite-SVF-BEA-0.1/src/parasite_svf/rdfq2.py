"""RDFQ-2 optimized-subspace qualification over a frozen BGE encoder."""

from __future__ import annotations

import json
import os
import resource
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import bytes_digest, canonical, digest, plain
from .odq import CONCEPTS

EXPERIMENT = "RDFQ-2"
REVISION = "d4532f2586b716fbde44bc9fb1c5f4e4e0f590cb"
MODEL_ID = "BAAI/bge-large-en-v1.5"
RANKS = (2, 4, 8, 16)
CLASSES = ("positive", "negative", "neutral")
OPERATORS = (
    "factual",
    "negative",
    "conjunction",
    "universal",
    "antecedent-role",
    "consequent-role",
)
CLASSIFICATIONS = {
    "pass": "RDFQ-2-A — OPTIMIZED NATURAL-LANGUAGE ARCHITECTURE PASS",
    "semantic": "RDFQ-2-B — OPTIMIZED DIMENSIONAL PIPELINE FAILURE",
    "integrity": "RDFQ-2-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "RDFQ-2-D — EXECUTION INCOMPLETE",
}
TAUS = (0.01, 0.025, 0.05, 0.1, 0.2)
TEMPERATURES = TAUS
THRESHOLDS = tuple(index / 100 for index in range(50, 100))
MARGINS = tuple(index / 100 for index in range(1, 26))


@dataclass(frozen=True, slots=True)
class RDFQ2EncoderRoot:
    model_id: str
    revision: str
    hidden_size: int
    layers: int
    heads: int
    maximum_positions: int
    model_manifest_sha256: str
    root_sha256: str


@dataclass(frozen=True, slots=True)
class OptimizedFocusDimension:
    dimension_id: str
    family: str
    rank: int
    eigenvalues: tuple[float, ...]
    basis_sha256: str
    positive_prototypes_sha256: str
    negative_prototypes_sha256: str
    neutral_prototypes_sha256: str
    tau: float
    temperature: float
    threshold: float
    margin: float
    optimization_sha256: str
    calibration_sha256: str
    stability_gap: float
    dimension_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("dimension_sha256")
        return value


@dataclass(frozen=True, slots=True)
class OptimizedDimensionProfile:
    profile_id: str
    encoder_root_sha256: str
    global_rank: int
    dimensions: tuple[OptimizedFocusDimension, ...]
    profile_sha256: str


@dataclass(frozen=True, slots=True)
class RDFQ2Result:
    experiment_id: str
    classification: str
    stage: str
    first_failed_gate: str | None
    selected_rank: int | None
    passing_dimensions: int
    required_dimensions: int
    failed_dimensions: tuple[str, ...]
    optimization_rows: int
    calibration_rows: int
    preflight_cases: int
    model_manifest_sha256: str
    optimization_manifest_sha256: str
    calibration_manifest_sha256: str
    optimization_vectors_sha256: str
    calibration_vectors_sha256: str
    independent_verification: bool
    blind_panel_opened: bool
    request_time_model_calls: int
    network_calls: int
    elapsed_seconds: float
    peak_rss_bytes: int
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


def acquire_model(model_id: str, revision: str, artifact_dir: str | Path) -> dict[str, Any]:
    if model_id != MODEL_ID or revision != REVISION:
        raise ValueError("RDFQ2_MODEL_REVISION_INVALID")
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("RDFQ2_ARTIFACT_DIRECTORY_EXISTS")
    from huggingface_hub import snapshot_download

    path = Path(snapshot_download(model_id, revision=revision, local_dir=destination))
    return model_manifest(path)


def model_manifest(model_path: str | Path) -> dict[str, Any]:
    root = Path(model_path).resolve()
    config = json.loads((root / "config.json").read_text())
    if (
        int(config["hidden_size"]),
        int(config["num_hidden_layers"]),
        int(config["num_attention_heads"]),
        int(config["max_position_embeddings"]),
    ) != (1024, 24, 16, 512):
        raise ValueError("RDFQ2_MODEL_ARCHITECTURE_INVALID")
    files = tuple(
        (path.relative_to(root).as_posix(), bytes_digest(path.read_bytes()), path.stat().st_size)
        for path in sorted(root.rglob("*"))
        if path.is_file() and ".cache" not in path.parts
    )
    value = {
        "schema": "rdfq2-model-manifest/1",
        "model_id": MODEL_ID,
        "revision": REVISION,
        "files": files,
        "hidden_size": 1024,
        "layers": 24,
        "heads": 16,
        "maximum_positions": 512,
    }
    value["manifest_sha256"] = digest(value)
    return value


SEMANTIC_TEMPLATES = (
    "{entity} is {phrase}.",
    "{entity} remains {phrase}.",
    "The record describes {entity} as {phrase}.",
    "{phrase_cap} is the documented status of {entity}.",
    "According to the register, {entity} is {phrase}.",
    "The entry for {entity} classifies it as {phrase}.",
    "The status assigned to {entity} is {phrase}.",
    "{entity} counts as {phrase}.",
)
NEGATIVE_TEMPLATES = (
    "{entity} is not {phrase}.",
    "{entity} does not remain {phrase}.",
    "The record does not describe {entity} as {phrase}.",
    "{phrase_cap} is not the documented status of {entity}.",
    "According to the register, {entity} is not {phrase}.",
    "The entry for {entity} does not classify it as {phrase}.",
    "The status assigned to {entity} is not {phrase}.",
    "{entity} does not count as {phrase}.",
)


def _render(template: str, entity: str, phrase: str) -> str:
    return template.format(entity=entity, phrase=phrase, phrase_cap=phrase.capitalize())


def _semantic_rows(partition: str, per_class: int) -> list[dict[str, str]]:
    if per_class not in {24, 88}:
        raise ValueError("RDFQ2_DATA_COUNT_INVALID")
    rows: list[dict[str, str]] = []
    for concept_index, aliases in enumerate(CONCEPTS):
        dimension = aliases[0]
        if per_class == 88:
            for entity_index in range(11):
                entity = f"{partition.title()}C{concept_index:02d}E{entity_index:02d}"
                phrase = aliases[entity_index % len(aliases)]
                for template_index in range(8):
                    for kind, templates in (
                        ("positive", SEMANTIC_TEMPLATES),
                        ("negative", NEGATIVE_TEMPLATES),
                    ):
                        rows.append({
                            "row_id": f"{partition}-s-{concept_index:02d}-{kind}-{entity_index:02d}-{template_index}",
                            "family": "semantic", "dimension": dimension, "kind": kind,
                            "text": _render(templates[template_index], entity, phrase),
                        })
            for other_index, other_aliases in enumerate(CONCEPTS):
                if other_index == concept_index:
                    continue
                entity = f"{partition.title()}N{concept_index:02d}O{other_index:02d}"
                phrase = other_aliases[(concept_index + other_index) % len(other_aliases)]
                for template_index, template in enumerate(SEMANTIC_TEMPLATES):
                    rows.append({
                        "row_id": f"{partition}-s-{concept_index:02d}-neutral-{other_index:02d}-{template_index}",
                        "family": "semantic", "dimension": dimension, "kind": "neutral",
                        "text": _render(template, entity, phrase),
                    })
        else:
            for kind, templates in (
                ("positive", SEMANTIC_TEMPLATES),
                ("negative", NEGATIVE_TEMPLATES),
            ):
                for index in range(24):
                    entity = f"{partition.title()}C{concept_index:02d}{kind[0]}{index:02d}"
                    phrase = aliases[(index + 1) % len(aliases)]
                    template = templates[(index + 3) % len(templates)]
                    rows.append({
                        "row_id": f"{partition}-s-{concept_index:02d}-{kind}-{index:02d}",
                        "family": "semantic", "dimension": dimension, "kind": kind,
                        "text": _render(template, entity, phrase),
                    })
            others = [item for index, item in enumerate(CONCEPTS) if index != concept_index]
            for index in range(24):
                other = others[index % len(others)]
                entity = f"{partition.title()}C{concept_index:02d}n{index:02d}"
                template = SEMANTIC_TEMPLATES[(index + 5) % len(SEMANTIC_TEMPLATES)]
                rows.append({
                    "row_id": f"{partition}-s-{concept_index:02d}-neutral-{index:02d}",
                    "family": "semantic", "dimension": dimension, "kind": "neutral",
                    "text": _render(template, entity, other[index % len(other)]),
                })
    return rows


def _operator_examples(operator: str, entity: str, variant: int) -> tuple[str, str, str]:
    left = CONCEPTS[variant % len(CONCEPTS)][0]
    right = CONCEPTS[(variant * 5 + 3) % len(CONCEPTS)][0]
    if left == right:
        right = CONCEPTS[(variant + 1) % len(CONCEPTS)][0]
    values = {
        "factual": (f"{entity} is {left}.", f"Every {left} entity is {right}.", f"Perhaps {entity} is {left}."),
        "negative": (f"{entity} is not {left}.", f"{entity} is {left}.", f"{entity} might not be {left}."),
        "conjunction": (f"{entity} is {left} and {right}.", f"{entity} is {left}.", f"{entity} is either {left} or {right}."),
        "universal": (f"Every {left} entity is {right}.", f"{entity} is {right}.", f"Some {left} entities may be {right}."),
        "antecedent-role": (f"Every {left} entity is {right}.", f"Every {right} entity is {left}.", f"{entity} is {left}."),
        "consequent-role": (f"Every {right} entity is {left}.", f"Every {left} entity is {right}.", f"{entity} is {right}."),
    }
    return values[operator]


def _operator_rows(partition: str, per_class: int) -> list[dict[str, str]]:
    rows = []
    for operator_index, operator in enumerate(OPERATORS):
        for index in range(per_class):
            entity = f"{partition.title()}Op{operator_index:02d}E{index:02d}"
            texts = _operator_examples(operator, entity, index + (17 if partition == "calibration" else 0))
            for kind, text in zip(CLASSES, texts, strict=True):
                rows.append({
                    "row_id": f"{partition}-o-{operator_index:02d}-{kind}-{index:02d}",
                    "family": "operator", "dimension": operator, "kind": kind, "text": text,
                })
    return rows


def _preflight_rows() -> list[dict[str, Any]]:
    categories = (
        "same_meaning", "entailment", "contradiction", "direction_reversal",
        "composition", "missing_premise", "conflict_tension", "profile_mask",
    )
    rows = []
    for category_index, category in enumerate(categories):
        for index in range(30):
            concept = CONCEPTS[(category_index + index) % len(CONCEPTS)][0]
            entity = f"Preflight{category_index:02d}E{index:02d}"
            rows.append({
                "case_id": f"rdfq2-preflight-{category_index:02d}-{index:02d}",
                "category": category,
                "concept": concept,
                "entity": entity,
                "control_id": f"rdfq2-preflight-control-{category_index:02d}-{index:02d}",
            })
    return rows


def write_data(optimization: str | Path, calibration: str | Path, preflight: str | Path):
    destinations = tuple(Path(item) for item in (optimization, calibration, preflight))
    if any(path.exists() for path in destinations):
        raise FileExistsError("RDFQ2_ARTIFACT_DIRECTORY_EXISTS")
    optimization_rows = _semantic_rows("optimization", 88) + _operator_rows("optimization", 48)
    calibration_rows = _semantic_rows("calibration", 24) + _operator_rows("calibration", 24)
    preflight_rows = _preflight_rows()
    if (len(optimization_rows), len(calibration_rows), len(preflight_rows)) != (4032, 1296, 240):
        raise AssertionError("RDFQ2_DATA_COUNT_INVALID")
    values = (
        {"schema": "rdfq2-optimization/1", "rows": optimization_rows},
        {"schema": "rdfq2-calibration/1", "rows": calibration_rows},
        {"schema": "rdfq2-preflight/1", "rows": preflight_rows},
    )
    for path, value in zip(destinations, values, strict=True):
        _write(path, value)
    return {
        "optimization_rows": 4032, "calibration_rows": 1296, "preflight_cases": 240,
        "hashes": tuple((path.name, bytes_digest(path.read_bytes())) for path in destinations),
    }


class BGEEncoder:
    def __init__(self, model_path: str | Path):
        import torch
        from transformers import AutoModel, AutoTokenizer

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_path), use_fast=True, local_files_only=True)
        self.model = AutoModel.from_pretrained(str(model_path), local_files_only=True).to("cpu")
        self.model.eval()
        for parameter in self.model.parameters():
            parameter.requires_grad_(False)

    def encode_sentences(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        output = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            encoded = self.tokenizer(
                batch, padding=True, truncation=False, return_special_tokens_mask=True,
                return_tensors="pt",
            )
            if encoded["input_ids"].shape[1] > 98:
                raise ValueError("RDFQ2_SENTENCE_TOKEN_LIMIT")
            special = encoded.pop("special_tokens_mask")
            with self.torch.no_grad():
                states = self.model(**encoded, return_dict=True).last_hidden_state
            values = states.detach().cpu().numpy().astype(np.float64)
            keep = ((encoded["attention_mask"] == 1) & (special == 0)).cpu().numpy()
            for row in range(len(batch)):
                tokens = values[row][keep[row]]
                norms = np.linalg.norm(tokens, axis=1, keepdims=True)
                pooled = np.add.reduce(tokens / norms, axis=0, dtype=np.float64) / len(tokens)
                pooled /= np.linalg.norm(pooled)
                output.append(np.asarray(pooled, dtype="<f4"))
        return np.asarray(output, dtype="<f4")


def _scatter(groups: tuple[np.ndarray, ...]) -> np.ndarray:
    within = np.zeros((groups[0].shape[1], groups[0].shape[1]), dtype=np.float64)
    for group in groups:
        centered = group - group.mean(axis=0)
        within += 2.0 * (centered.T @ centered) / max(1, len(group) - 1)
    within /= len(groups)
    cross = np.zeros_like(within)
    pairs = 0
    for left in range(len(groups)):
        for right in range(left + 1, len(groups)):
            a, b = groups[left], groups[right]
            ma, mb = a.mean(axis=0), b.mean(axis=0)
            ca = (a - ma).T @ (a - ma) / len(a)
            cb = (b - mb).T @ (b - mb) / len(b)
            delta = (ma - mb).reshape(-1, 1)
            cross += ca + cb + delta @ delta.T
            pairs += 1
    return (cross / pairs) - within


def _basis(groups: tuple[np.ndarray, ...], rank: int) -> tuple[np.ndarray, np.ndarray, float]:
    matrix = _scatter(groups)
    matrix = (matrix + matrix.T) / 2.0
    eigenvalues, eigenvectors = np.linalg.eigh(matrix)
    order = np.argsort(eigenvalues)[::-1]
    eigenvalues = eigenvalues[order]
    basis = eigenvectors[:, order[:rank]]
    for column in range(rank):
        vector = basis[:, column]
        pivot = int(np.argmax(np.abs(vector)))
        if vector[pivot] < 0:
            basis[:, column] *= -1
    gap = float(eigenvalues[rank - 1] - eigenvalues[rank])
    return np.asarray(basis, dtype=np.float64), eigenvalues[:rank], gap


def _energies(query: np.ndarray, prototypes: tuple[np.ndarray, ...], tau: float) -> np.ndarray:
    rows = []
    for bank in prototypes:
        distance = ((query[:, None, :] - bank[None, :, :]) ** 2).sum(axis=2)
        logits = -distance / tau
        maximum = logits.max(axis=1, keepdims=True)
        logmean = maximum[:, 0] + np.log(np.exp(logits - maximum).mean(axis=1))
        rows.append(-tau * logmean)
    return np.stack(rows, axis=1)


def _configuration(
    train: np.ndarray, train_labels: np.ndarray, calibration: np.ndarray,
    calibration_labels: np.ndarray, basis: np.ndarray,
) -> dict[str, Any] | None:
    projected_train, projected_calibration = train @ basis, calibration @ basis
    banks = tuple(projected_train[train_labels == index] for index in range(3))
    candidates = []
    for tau in TAUS:
        train_energy = _energies(projected_train, banks, tau)
        calibration_energy = _energies(projected_calibration, banks, tau)
        for temperature in TEMPERATURES:
            metrics = []
            valid = True
            for energy, labels in ((train_energy, train_labels), (calibration_energy, calibration_labels)):
                shifted = -energy / temperature
                shifted -= shifted.max(axis=1, keepdims=True)
                probability = np.exp(shifted)
                probability /= probability.sum(axis=1, keepdims=True)
                selected = probability.argmax(axis=1)
                if not np.array_equal(selected, labels):
                    valid = False
                    break
                confidence = probability[np.arange(len(labels)), labels]
                ordered = np.sort(energy, axis=1)
                margin = ordered[:, 1] - ordered[:, 0]
                metrics.append((float(confidence.min()), float(margin.min())))
            if not valid:
                continue
            minimum_confidence = min(item[0] for item in metrics)
            minimum_margin = min(item[1] for item in metrics)
            thresholds = [item for item in THRESHOLDS if item <= minimum_confidence]
            margins = [item for item in MARGINS if item <= minimum_margin]
            if thresholds and margins:
                candidates.append({
                    "tau": tau, "temperature": temperature,
                    "threshold": max(thresholds), "margin": max(margins),
                    "minimum_confidence": minimum_confidence,
                    "minimum_energy_margin": minimum_margin,
                })
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda item: (-item["threshold"], -item["margin"], item["tau"], item["temperature"]),
    )


def _rows(path: str | Path, schema: str) -> tuple[list[dict[str, str]], str]:
    blob = Path(path).read_bytes()
    value = json.loads(blob)
    if value.get("schema") != schema or not isinstance(value.get("rows"), list):
        raise ValueError("RDFQ2_DATA_MANIFEST_INVALID")
    return value["rows"], bytes_digest(blob)


def optimize_profile(
    model_path: str | Path, optimization_path: str | Path, calibration_path: str | Path,
    preflight_path: str | Path, artifact_dir: str | Path,
) -> dict[str, Any]:
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("RDFQ2_ARTIFACT_DIRECTORY_EXISTS")
    destination.mkdir(parents=True)
    manifest = model_manifest(model_path)
    optimization, optimization_sha = _rows(optimization_path, "rdfq2-optimization/1")
    calibration, calibration_sha = _rows(calibration_path, "rdfq2-calibration/1")
    preflight, _preflight_sha = _rows(preflight_path, "rdfq2-preflight/1")
    if (len(optimization), len(calibration), len(preflight)) != (4032, 1296, 240):
        raise ValueError("RDFQ2_DATA_COUNT_INVALID")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    encoder = BGEEncoder(model_path)
    optimization_vectors = encoder.encode_sentences([item["text"] for item in optimization])
    calibration_vectors = encoder.encode_sentences([item["text"] for item in calibration])
    optimization_blob = optimization_vectors.tobytes(order="C")
    calibration_blob = calibration_vectors.tobytes(order="C")
    (destination / "optimization-vectors.f32").write_bytes(optimization_blob)
    (destination / "calibration-vectors.f32").write_bytes(calibration_blob)

    dimensions = tuple(("semantic", item[0]) for item in CONCEPTS) + tuple(
        ("operator", item) for item in OPERATORS
    )
    rank_audits: dict[int, list[dict[str, Any]]] = {rank: [] for rank in RANKS}
    selected_by_rank: dict[int, list[OptimizedFocusDimension]] = {rank: [] for rank in RANKS}
    for family, dimension in dimensions:
        train_indices = [index for index, row in enumerate(optimization) if row["family"] == family and row["dimension"] == dimension]
        calibration_indices = [index for index, row in enumerate(calibration) if row["family"] == family and row["dimension"] == dimension]
        train = optimization_vectors[train_indices].astype(np.float64)
        cal = calibration_vectors[calibration_indices].astype(np.float64)
        train_labels = np.asarray([CLASSES.index(optimization[index]["kind"]) for index in train_indices])
        cal_labels = np.asarray([CLASSES.index(calibration[index]["kind"]) for index in calibration_indices])
        groups = tuple(train[train_labels == index] for index in range(3))
        for rank in RANKS:
            basis, eigenvalues, gap = _basis(groups, rank)
            configuration = _configuration(train, train_labels, cal, cal_labels, basis)
            audit = {
                "family": family, "dimension": dimension, "rank": rank,
                "passed": configuration is not None and gap >= 1e-10,
                "stability_gap": gap,
                "eigenvalues": tuple(float(item) for item in eigenvalues),
                "basis_sha256": bytes_digest(np.asarray(basis, dtype="<f8").tobytes()),
                "configuration": configuration,
            }
            rank_audits[rank].append(audit)
            if audit["passed"]:
                projected = train @ basis
                banks = tuple(projected[train_labels == index] for index in range(3))
                base = OptimizedFocusDimension(
                    dimension, family, rank, tuple(float(item) for item in eigenvalues),
                    audit["basis_sha256"],
                    bytes_digest(np.asarray(banks[0], dtype="<f8").tobytes()),
                    bytes_digest(np.asarray(banks[1], dtype="<f8").tobytes()),
                    bytes_digest(np.asarray(banks[2], dtype="<f8").tobytes()),
                    configuration["tau"], configuration["temperature"],
                    configuration["threshold"], configuration["margin"],
                    optimization_sha, calibration_sha, gap, "",
                )
                selected_by_rank[rank].append(replace(
                    base, dimension_sha256=digest(("rdfq2-dimension/1", base.payload()))
                ))
    selected_rank = next(
        (rank for rank in RANKS if len(selected_by_rank[rank]) == len(dimensions)), None
    )
    audits = tuple(item for rank in RANKS for item in rank_audits[rank])
    _write(destination / "rank-audits.json", audits)
    _write(destination / "model-manifest.json", manifest)
    from .rdfq2_verify import verify_spectral_audit

    verification = verify_spectral_audit(
        optimization, optimization_blob, tuple(rank_audits[rank] for rank in RANKS)
    )
    _write(destination / "spectral-verification.json", verification)
    failed = tuple(
        f"{family}:{dimension}" for family, dimension in dimensions
        if not any(
            item["dimension"] == dimension and item["family"] == family and item["passed"]
            for item in rank_audits[RANKS[-1]]
        )
    )
    if selected_rank is not None:
        profile_base = OptimizedDimensionProfile(
            "semantic-consistency-optimized-v1", manifest["manifest_sha256"], selected_rank,
            tuple(selected_by_rank[selected_rank]), "",
        )
        profile = replace(
            profile_base, profile_sha256=digest(("rdfq2-profile/1", profile_base))
        )
        _write(destination / "profile.json", profile)
    classification = CLASSIFICATIONS["pass"] if selected_rank is not None else CLASSIFICATIONS["semantic"]
    stage = "optimized_profile_passed" if selected_rank is not None else "optimized_profile_failed"
    base = RDFQ2Result(
        EXPERIMENT, classification, stage,
        None if selected_rank is not None else "optimized dimension accuracy and coverage",
        selected_rank, len(dimensions) - len(failed), len(dimensions), failed,
        len(optimization), len(calibration), len(preflight), manifest["manifest_sha256"],
        optimization_sha, calibration_sha, bytes_digest(optimization_blob),
        bytes_digest(calibration_blob), bool(verification["verified"]), False, 0, 0,
        time.monotonic() - started, int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), "",
    )
    result = replace(base, result_sha256=digest(("rdfq2-result/1", base.payload())))
    _write(destination / "result.json", result)
    return plain(result)


def freeze(profile_dir: str | Path, model_path: str | Path, artifact_dir: str | Path):
    del model_path, artifact_dir
    result = json.loads((Path(profile_dir) / "result.json").read_text())
    if result["classification"] != CLASSIFICATIONS["pass"]:
        raise ValueError("RDFQ2_PROFILE_NOT_QUALIFIED_BLIND_PANEL_MUST_REMAIN_UNOPENED")
    raise NotImplementedError("RDFQ2_RUNTIME_PREFLIGHT_REQUIRED")


def qualify(sealed_dir: str | Path, panel: str | Path, artifact_dir: str | Path):
    del sealed_dir, panel, artifact_dir
    raise ValueError("RDFQ2_BLIND_QUALIFICATION_NOT_AUTHORIZED")
