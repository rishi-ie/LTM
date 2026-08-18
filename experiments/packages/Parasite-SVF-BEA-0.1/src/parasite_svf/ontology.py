"""Frozen prototype-vector ontology kernels."""

from __future__ import annotations

import re
from dataclasses import replace

import numpy as np

from .compiler import MiniLMEncoder
from .contracts import OntologyProfile, PrototypeExample, bytes_digest, digest
from .fixtures import SEMANTIC_RELATIONS, TEMPORAL_RELATIONS

ISO_DATE = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")


def _normalize(value: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(value, axis=-1, keepdims=True)
    if np.any(norm <= 1e-8) or not np.isfinite(value).all():
        raise ValueError("SVF_KERNEL_VECTOR_INVALID")
    return value / norm


def pair_features(subject: np.ndarray, object_: np.ndarray, question: np.ndarray) -> np.ndarray:
    combined = _normalize(subject + object_)
    feature = np.concatenate(
        (subject * object_, np.abs(subject - object_), object_ - subject, question * combined),
        axis=-1,
    )
    if feature.shape[-1] != 1536:
        raise ValueError("SVF_PAIR_FEATURE_DIMENSION_INVALID")
    return _normalize(feature)


def build_profile(
    examples: tuple[PrototypeExample, ...],
    profile_id: str,
    *,
    encoder: MiniLMEncoder,
) -> tuple[OntologyProfile, bytes, np.ndarray]:
    relations = SEMANTIC_RELATIONS if profile_id == "semantic-consistency-v1" else TEMPORAL_RELATIONS
    selected = tuple(item for item in examples if item.relation in relations)
    if {item.relation for item in selected} != set(relations):
        raise ValueError("SVF_PROFILE_EXEMPLARS_INCOMPLETE")
    if any(sum(item.relation == relation for item in selected) != 16 for relation in relations):
        raise ValueError("SVF_PROFILE_EXEMPLAR_COUNT_INVALID")
    texts = [text for item in selected for text in (item.subject, item.object, item.question)]
    encoded = encoder.encode_sentences(texts)
    cursor = 0
    grouped: dict[str, list[np.ndarray]] = {relation: [] for relation in relations}
    for item in selected:
        grouped[item.relation].append(pair_features(encoded[cursor], encoded[cursor + 1], encoded[cursor + 2]))
        cursor += 3
    prototypes = np.asarray(
        [_normalize(np.mean(grouped[relation], axis=0)) for relation in relations], dtype="<f4"
    )
    blob = prototypes.tobytes(order="C")
    profile = OntologyProfile(
        profile_id,
        "",
        relations,
        bytes_digest(blob),
        digest(selected),
    )
    profile = replace(profile, profile_sha256=digest(("svf-profile/1", profile.payload())))
    return profile, blob, prototypes.astype(np.float64)


def _exact_relation(profile_id: str, subject: str, object_: str) -> str | None:
    if profile_id == "semantic-consistency-v1":
        left = " ".join(subject.casefold().split())
        right = " ".join(object_.casefold().split())
        return "same_meaning" if left == right else None
    left_dates = ISO_DATE.findall(subject)
    right_dates = ISO_DATE.findall(object_)
    if len(left_dates) != 1 or len(right_dates) != 1:
        return None
    if left_dates[0] < right_dates[0]:
        return "before"
    if left_dates[0] > right_dates[0]:
        return "after"
    return "same_time"


def classify(
    profile: OntologyProfile,
    prototypes: np.ndarray,
    subject: str,
    object_: str,
    question: str,
    *,
    encoder: MiniLMEncoder,
) -> dict[str, object]:
    encoded = encoder.encode_sentences([subject, object_, question])
    feature = pair_features(encoded[0], encoded[1], encoded[2])
    logits = np.asarray([float(feature @ row) / profile.temperature for row in prototypes])
    shifted = logits - np.max(logits)
    probabilities = np.exp(shifted) / np.exp(shifted).sum()
    exact = _exact_relation(profile.profile_id, subject, object_)
    selected = exact or profile.relations[int(np.argmax(probabilities))]
    confidence = 1.0 if exact else float(np.max(probabilities))
    accepted = confidence >= profile.threshold
    return {
        "selected": selected,
        "confidence": confidence,
        "accepted": accepted,
        "exact_override": exact,
        "probabilities": {
            relation: float(probability)
            for relation, probability in zip(profile.relations, probabilities, strict=True)
        },
        "feature_sha256": bytes_digest(np.asarray(feature, dtype="<f4").tobytes()),
    }
