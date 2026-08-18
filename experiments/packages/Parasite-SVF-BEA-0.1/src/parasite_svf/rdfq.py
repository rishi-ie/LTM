"""RDFQ-1: fail-fast runtime-dimension qualification without model training."""

from __future__ import annotations

import json
import os
import resource
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from .compiler import MiniLMEncoder
from .contracts import bytes_digest, canonical, digest, plain
from .odq import CONCEPTS

MODEL_HASHES = {
    "model.safetensors": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "config.json": "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41",
}
OPERATORS = (
    "factual",
    "negative",
    "conjunction",
    "universal",
    "antecedent-role",
    "consequent-role",
)
CLASSIFICATIONS = {
    "pass": "RDFQ-1-A — RUNTIME-DIMENSIONAL NATURAL-LANGUAGE PASS",
    "semantic": "RDFQ-1-B — DIMENSIONAL ENERGY FAILURE",
    "integrity": "RDFQ-1-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "RDFQ-1-D — EXECUTION INCOMPLETE",
}
SCHEMA = "rdfq-1/1"
SEMANTIC_ANCHOR_COUNT = 12 * 16 * 3
OPERATOR_ANCHOR_COUNT = 6 * 32 * 3
ANCHOR_COUNT = SEMANTIC_ANCHOR_COUNT + OPERATOR_ANCHOR_COUNT


@dataclass(frozen=True, slots=True)
class FocusDimension:
    dimension_id: str
    revision: str
    definition: str
    positive_anchor_ids: tuple[str, ...]
    negative_anchor_ids: tuple[str, ...]
    neutral_anchor_ids: tuple[str, ...]
    positive_vector_sha256: str
    negative_vector_sha256: str
    neutral_vector_sha256: str
    temperature: float
    threshold: float
    minimum_signed_margin: float
    endpoint_applicability: str
    dimension_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("dimension_sha256")
        return value


@dataclass(frozen=True, slots=True)
class OperatorDimension:
    operator_id: str
    positive_anchor_ids: tuple[str, ...]
    negative_anchor_ids: tuple[str, ...]
    neutral_anchor_ids: tuple[str, ...]
    axis_sha256: str
    temperature: float
    threshold: float
    operator_sha256: str


@dataclass(frozen=True, slots=True)
class RuntimeDimensionProfile:
    profile_id: str
    revision: str
    encoder_sha256: str
    active_dimensions: tuple[str, ...]
    relation_ids: tuple[str, ...]
    limits: tuple[int, ...]
    anchor_manifest_sha256: str
    dimensions_sha256: str
    profile_sha256: str


@dataclass(frozen=True, slots=True)
class DimensionalRequest:
    request_id: str
    field_sha256: str
    profile_sha256: str
    subject_sentence_id: str
    object_sentence_id: str
    reality_id: str
    scope_id: str
    valid_at: int | None
    request_sha256: str


@dataclass(frozen=True, slots=True)
class DimensionActivationTrace:
    sentence_id: str
    dimension_id: str
    positive_logits_sha256: str
    negative_logits_sha256: str
    positive_weights_sha256: str
    negative_weights_sha256: str
    focused_vectors_sha256: str
    signed_activation: float
    coverage: float
    margin: float
    operator_activations: tuple[tuple[str, float], ...]
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class PairDifferenceTrace:
    subject_sentence_id: str
    object_sentence_id: str
    dimension_id: str
    projected_sha256: str
    cross_attention_sha256: str
    directed_subject_object: float
    directed_object_subject: float
    symmetric_difference: float
    entity_alignment: float
    exclusion: str | None
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class LatentRuleTrace:
    sentence_id: str
    antecedent_dimension: str
    consequent_dimension: str
    universal_activation: float
    forward_energy: float
    reverse_energy: float
    positive_mass: float
    opposing_mass: float
    accepted: bool
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class RuntimeRelationCandidate:
    subject_sentence_id: str
    object_sentence_id: str
    relation_id: str
    positive_energy: float
    counter_energy: float
    positive_mass: float
    opposing_mass: float
    margin: float
    proof_sentence_ids: tuple[str, ...]
    evidence_span_ids: tuple[str, ...]
    unknown_reason: str | None
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class RuntimeFieldProgram:
    field_sha256: str
    request_sha256: str
    profile_sha256: str
    activation_sha256: str
    rule_sha256: str
    pair_sha256: str
    candidate_sha256: str
    exclusion_sha256: str
    composition_sha256: str
    bea_field_sha256: str
    bea_request_sha256: str
    program_sha256: str


@dataclass(frozen=True, slots=True)
class RuntimeProjectionCertificate:
    field_sha256: str
    profile_sha256: str
    request_sha256: str
    activation_agreement: bool
    attention_agreement: bool
    energy_agreement: bool
    pair_count: int
    relation_sha256: str
    lowering_sha256: str
    verified: bool
    failure_codes: tuple[str, ...]
    certificate_sha256: str


@dataclass(frozen=True, slots=True)
class RDFQResult:
    experiment_id: str
    classification: str
    stage: str
    first_failed_gate: str | None
    anchor_count: int
    passing_dimensions: int
    required_dimensions: int
    failed_dimensions: tuple[str, ...]
    counterexample_count: int
    model_hashes: tuple[tuple[str, str], ...]
    anchor_manifest_sha256: str
    vectors_sha256: str
    reconstruction_verified: bool
    request_time_model_calls: int
    network_calls: int
    blind_panel_opened: bool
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


def _anchor_rows() -> list[dict[str, str]]:
    names16 = (
        "Alaric", "Brenna", "Caelum", "Daphne", "Evander", "Freya", "Gideon", "Helena",
        "Isolde", "Jasper", "Kendra", "Leander", "Mirella", "Nolan", "Ophelia", "Peregrine",
    )
    names32 = (*names16, *(f"OperatorName{index:02d}" for index in range(16, 32)))
    rows: list[dict[str, str]] = []
    for concept_index, aliases in enumerate(CONCEPTS):
        concept = aliases[0]
        neutral = CONCEPTS[(concept_index + 1) % len(CONCEPTS)][0]
        for index, name in enumerate(names16):
            for kind, text in (
                ("positive", f"{name} is {concept}."),
                ("negative", f"{name} is not {concept}."),
                ("neutral", f"{name} is {neutral}."),
            ):
                rows.append({
                    "anchor_id": f"semantic-{concept_index:02d}-{kind}-{index:02d}",
                    "family": "semantic", "dimension": concept, "kind": kind, "text": text,
                })
    operator_text = {
        "factual": lambda n, k: (
            f"{n} is amber.", "Every amber entity is inspected.", f"Perhaps {n} is amber."
        ),
        "negative": lambda n, k: (f"{n} is not amber.", f"{n} is amber.", f"{n} might be amber."),
        "conjunction": lambda n, k: (f"{n} is amber and locked.", f"{n} is amber.", f"Either {n} is amber or locked."),
        "universal": lambda n, k: ("Every amber entity is inspected.", f"{n} is inspected.", "Some entities may be inspected."),
        "antecedent-role": lambda n, k: ("Every amber entity is inspected.", "Every inspected entity is amber.", f"{n} is amber."),
        "consequent-role": lambda n, k: ("Every inspected entity is amber.", "Every amber entity is inspected.", f"{n} is inspected."),
    }
    for operator in OPERATORS:
        for index, name in enumerate(names32):
            texts = operator_text[operator](name, index)
            for kind, text in zip(("positive", "negative", "neutral"), texts, strict=True):
                rows.append({
                    "anchor_id": f"operator-{operator}-{kind}-{index:02d}",
                    "family": "operator", "dimension": operator, "kind": kind, "text": text,
                })
    assert len(rows) == ANCHOR_COUNT
    return rows


def write_rdfq_data(anchor_path: str | Path) -> dict[str, Any]:
    destination = Path(anchor_path)
    if destination.exists():
        raise FileExistsError("RDFQ_ARTIFACT_DIRECTORY_EXISTS")
    rows = _anchor_rows()
    value = {
        "schema": "rdfq-anchor-corpus/1",
        "registered_count_correction": {"stated": 832, "arithmetic_total": ANCHOR_COUNT},
        "rows": rows,
    }
    _write(destination, value)
    return {"anchor_count": len(rows), "anchor_sha256": bytes_digest(destination.read_bytes())}


def _model_hashes(model_path: Path) -> dict[str, str]:
    hashes = {name: bytes_digest((model_path / name).read_bytes()) for name in MODEL_HASHES}
    if hashes != MODEL_HASHES:
        raise ValueError("RDFQ_MODEL_HASH_MISMATCH")
    return hashes


def _unit(value: np.ndarray) -> np.ndarray:
    result = np.asarray(value, dtype=np.float64)
    norm = float(np.linalg.norm(result))
    if not np.isfinite(result).all() or norm <= 1e-8:
        raise ValueError("RDFQ_NONFINITE_AXIS")
    return result / norm


def dimension_separation(
    rows: list[dict[str, str]], vectors: np.ndarray, dimension: str
) -> tuple[FocusDimension, dict[str, Any]]:
    selected = [(row, vectors[index]) for index, row in enumerate(rows) if row["family"] == "semantic" and row["dimension"] == dimension]
    groups = {kind: [(row, vector) for row, vector in selected if row["kind"] == kind] for kind in ("positive", "negative", "neutral")}
    if tuple(len(groups[kind]) for kind in groups) != (16, 16, 16):
        raise ValueError("RDFQ_SEMANTIC_ANCHOR_COUNT_MISMATCH")
    positive = np.asarray([item[1] for item in groups["positive"]], dtype=np.float64)
    negative = np.asarray([item[1] for item in groups["negative"]], dtype=np.float64)
    neutral = np.asarray([item[1] for item in groups["neutral"]], dtype=np.float64)
    d_positive, d_negative, d_neutral = (
        _unit(value.mean(axis=0)) for value in (positive, negative, neutral)
    )
    axis = _unit(d_positive - d_negative)
    correct_positive = positive @ axis
    correct_negative = -(negative @ axis)
    neutral_confusion = np.abs(neutral @ axis)
    correct_floor = float(min(correct_positive.min(), correct_negative.min()))
    confusion_ceiling = float(neutral_confusion.max())
    gap = correct_floor - confusion_ceiling
    all_scores = np.concatenate((correct_positive, correct_negative, neutral_confusion))
    median = float(np.median(all_scores))
    temperature = max(1e-6, float(np.median(np.abs(all_scores - median))))
    threshold = (correct_floor + confusion_ceiling) / 2.0
    passed = bool(gap >= 1e-4)
    base = FocusDimension(
        dimension, "rdfq-focus/1", f"Natural-language focus for {dimension}",
        tuple(item[0]["anchor_id"] for item in groups["positive"]),
        tuple(item[0]["anchor_id"] for item in groups["negative"]),
        tuple(item[0]["anchor_id"] for item in groups["neutral"]),
        bytes_digest(np.asarray(d_positive, dtype="<f4").tobytes()),
        bytes_digest(np.asarray(d_negative, dtype="<f4").tobytes()),
        bytes_digest(np.asarray(d_neutral, dtype="<f4").tobytes()),
        temperature, threshold, gap, "explicit-unary", "",
    )
    value = replace(base, dimension_sha256=digest(("rdfq-focus-dimension/1", base.payload())))
    metrics = {
        "dimension": dimension,
        "passed": passed,
        "correct_positive_floor": float(correct_positive.min()),
        "correct_negative_floor": float(correct_negative.min()),
        "neutral_confusion_ceiling": confusion_ceiling,
        "separation_gap": gap,
        "required_gap": 1e-4,
        "temperature": temperature,
        "threshold": threshold,
        "dimension_sha256": value.dimension_sha256,
    }
    return value, metrics


def build_rdfq_profile(
    model_path: str | Path,
    anchor_path: str | Path,
    calibration_path: str | Path,
    preflight_path: str | Path,
    artifact_dir: str | Path,
) -> dict[str, Any]:
    del calibration_path, preflight_path  # Fail-fast: unopened unless anchor separation passes.
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("RDFQ_ARTIFACT_DIRECTORY_EXISTS")
    destination.mkdir(parents=True)
    model = Path(model_path).resolve()
    hashes = _model_hashes(model)
    anchor_bytes = Path(anchor_path).read_bytes()
    anchor_value = json.loads(anchor_bytes)
    rows = anchor_value.get("rows", [])
    if anchor_value.get("schema") != "rdfq-anchor-corpus/1" or len(rows) != ANCHOR_COUNT:
        raise ValueError("RDFQ_ANCHOR_MANIFEST_INVALID")
    if len({item["anchor_id"] for item in rows}) != ANCHOR_COUNT:
        raise ValueError("RDFQ_ANCHOR_ID_DUPLICATE")

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    encoder = MiniLMEncoder(model)
    vectors = encoder.encode_sentences([item["text"] for item in rows])
    vector_blob = np.asarray(vectors, dtype="<f4").tobytes(order="C")
    vector_path = destination / "anchor-vectors.f32"
    vector_path.write_bytes(vector_blob)
    dimensions, scorecard = [], []
    for aliases in CONCEPTS:
        dimension, metrics = dimension_separation(rows, vectors, aliases[0])
        dimensions.append(dimension)
        scorecard.append(metrics)

    from .rdfq_verify import verify_anchor_separation

    verification = verify_anchor_separation(rows, vector_blob, tuple(scorecard))
    failed = tuple(item["dimension"] for item in scorecard if not item["passed"])
    counterexamples = tuple(item for item in scorecard if not item["passed"])
    _write(destination / "focus-dimensions.json", tuple(dimensions))
    _write(destination / "anchor-separation.json", scorecard)
    _write(destination / "counterexamples.json", counterexamples)
    _write(destination / "model-hashes.json", hashes)
    _write(destination / "verification.json", verification)
    classification = CLASSIFICATIONS["pass"] if not failed else CLASSIFICATIONS["semantic"]
    stage = "anchor_separation_passed" if not failed else "anchor_separation_failed"
    first_failed = None if not failed else "anchor and profile reconstruction"
    base = RDFQResult(
        "RDFQ-1", classification, stage, first_failed, len(rows),
        len(CONCEPTS) - len(failed), len(CONCEPTS), failed, len(counterexamples),
        tuple(sorted(hashes.items())), bytes_digest(anchor_bytes), bytes_digest(vector_blob),
        bool(verification["verified"]), 0, 0, False,
        time.monotonic() - started, int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), "",
    )
    result = replace(base, result_sha256=digest(("rdfq-result/1", base.payload())))
    _write(destination / "result.json", result)
    return plain(result)


def freeze_rdfq(profile_dir: str | Path, model_path: str | Path, artifact_dir: str | Path):
    del model_path, artifact_dir
    result = json.loads((Path(profile_dir) / "result.json").read_text())
    if result["classification"] != CLASSIFICATIONS["pass"]:
        raise ValueError("RDFQ_PROFILE_NOT_QUALIFIED_BLIND_PANEL_MUST_REMAIN_UNOPENED")
    raise NotImplementedError("RDFQ_FREEZE_REQUIRES_PASSED_PROFILE")


def qualify_rdfq(sealed_dir: str | Path, panel: str | Path, artifact_dir: str | Path):
    del sealed_dir, panel, artifact_dir
    raise ValueError("RDFQ_BLIND_QUALIFICATION_NOT_AUTHORIZED")
