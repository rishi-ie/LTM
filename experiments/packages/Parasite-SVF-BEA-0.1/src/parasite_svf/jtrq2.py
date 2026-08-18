"""JTRQ-2 pairwise explicit-entity binding qualification."""

from __future__ import annotations

import json
import math
import os
import resource
import time
import unicodedata
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import bytes_digest, digest, plain
from .jtrq import (
    BGETokenEncoder,
    TokenPrototypeSpan,
    _bank_energy,
    _dtw,
    _install_socket_guard,
    _write,
)
from .odq import CONCEPTS
from .rdfq2 import model_manifest

EXPERIMENT = "JTRQ-2"
THRESHOLDS = tuple(index / 100 for index in range(50, 100))
MARGINS = tuple(index / 100 for index in range(1, 26))
TAU = 0.01
CLASSIFICATIONS = {
    "pass": "JTRQ-2-A — PAIRWISE ENTITY BINDING PASS",
    "semantic": "JTRQ-2-B — PAIRWISE ENTITY BINDING FAILURE",
    "integrity": "JTRQ-2-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "JTRQ-2-D — EXECUTION INCOMPLETE",
}


@dataclass(frozen=True, slots=True)
class CandidateBinding:
    left_text: str
    right_text: str
    left_tokens: tuple[int, ...]
    right_tokens: tuple[int, ...]
    left_entity_probability: float
    right_entity_probability: float
    contextual_alignment: float
    identical_wordpieces: bool
    score: float


@dataclass(frozen=True, slots=True)
class BindingTrace:
    row_id: str
    expected_same: bool
    expected_entity: str | None
    candidates: tuple[CandidateBinding, ...]
    selected_text: str | None
    selected_score: float
    runner_up_score: float
    margin: float
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class JTRQ2Result:
    experiment_id: str
    classification: str
    first_failed_gate: str | None
    optimization_cases: int
    calibration_cases: int
    qualification_cases: int
    optimization_accuracy: float
    calibration_accuracy: float
    qualification_accuracy: float
    accepted_precision: float
    accepted_coverage: float
    threshold: float | None
    margin: float | None
    verifier_agreement: bool
    counterexample_count: int
    request_time_model_calls: int
    network_calls: int
    elapsed_seconds: float
    peak_rss_bytes: int
    result_sha256: str

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("result_sha256")
        return value


NAMES = {
    "optimization": (
        "Olivia Stone", "Liam Wood", "Sophia Young", "Noah White",
        "Mia Harris", "Ethan Martin", "Ava Thompson", "Lucas Moore",
    ),
    "calibration": ("Chloe Allen", "Mason Scott", "Lily Baker", "Owen Hill"),
    "qualification": ("Zoe Adams", "Ryan Bell", "Nora Cook", "Caleb Ward"),
}
DISTRACTORS = {
    "optimization": ("Orion", "Atlas"),
    "calibration": ("Helios", "Titan"),
    "qualification": ("Lyra", "Vega"),
}


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _pair_rows(partition: str, per_category: int) -> list[dict[str, Any]]:
    names = NAMES[partition]
    distractors = DISTRACTORS[partition]
    qualifiers = (
        "current", "verified", "formal", "sealed", "primary", "latest",
        "official", "audited", "active", "certified", "documented",
    )
    rows = []
    for category in ("same_varied", "same_scaffold", "different_scaffold", "shared_distractor"):
        for index in range(per_category):
            left_name = names[index % len(names)]
            right_name = left_name if category.startswith("same") else names[(index + 1) % len(names)]
            left_concept = CONCEPTS[index % 12][index % 2]
            right_concept = CONCEPTS[(index * 5 + 3) % 12][(index + 1) % 2]
            qualifier = qualifiers[(index + len(category)) % len(qualifiers)]
            if category == "same_varied":
                left = f"{left_name} is {left_concept}."
                right = f"The {qualifier} {right_concept} designation belongs to {right_name}."
            elif category in {"same_scaffold", "different_scaffold"}:
                left = f"According to the {qualifier} register, {left_name} is {left_concept}."
                right = f"According to the {qualifier} register, {right_name} is {right_concept}."
            else:
                marker = distractors[index % len(distractors)]
                left = f"The {qualifier} {marker} record reports that {left_name} is {left_concept}."
                right = f"The {qualifier} {marker} record reports that {right_name} is {right_concept}."
            expected_same = left_name == right_name
            rows.append({
                "row_id": f"jtrq2-{partition}-{category}-{index:03d}",
                "partition": partition,
                "category": category,
                "left": left,
                "right": right,
                "expected_same": expected_same,
                "expected_entity": left_name if expected_same else None,
            })
    assert len({(item["left"], item["right"]) for item in rows}) == len(rows)
    return rows


def write_data(optimization: str | Path, calibration: str | Path, qualification: str | Path):
    paths = tuple(Path(item) for item in (optimization, calibration, qualification))
    if any(path.exists() for path in paths):
        raise FileExistsError("JTRQ2_ARTIFACT_EXISTS")
    values = (
        {"schema": "jtrq2-binding/1", "rows": _pair_rows("optimization", 60)},
        {"schema": "jtrq2-binding/1", "rows": _pair_rows("calibration", 30)},
        {"schema": "jtrq2-binding/1", "rows": _pair_rows("qualification", 30)},
    )
    for path, value in zip(paths, values, strict=True):
        _write(path, value)
    return {
        "optimization_cases": 240, "calibration_cases": 120, "qualification_cases": 120,
        "hashes": tuple((path.name, bytes_digest(path.read_bytes())) for path in paths),
    }


class PairEncoder(BGETokenEncoder):
    def encode(self, texts: list[str], batch_size: int = 32):
        output = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            encoded = self.tokenizer(
                batch, padding=True, truncation=False, return_offsets_mapping=True,
                return_special_tokens_mask=True, return_tensors="pt",
            )
            if encoded["input_ids"].shape[1] > 34:
                raise ValueError("JTRQ2_SENTENCE_TOKEN_LIMIT")
            offsets = encoded.pop("offset_mapping").cpu().numpy()
            special = encoded.pop("special_tokens_mask").cpu().numpy()
            with self.torch.no_grad():
                states = self.model(**encoded, return_dict=True).last_hidden_state
            values = states.detach().cpu().numpy().astype(np.float64)
            ids = encoded["input_ids"].cpu().numpy()
            mask = encoded["attention_mask"].cpu().numpy()
            for local, text in enumerate(batch):
                keep = [index for index, (left, right) in enumerate(offsets[local])
                        if mask[local, index] and not special[local, index] and right > left]
                token_values = values[local, keep]
                token_values /= np.linalg.norm(token_values, axis=1, keepdims=True)
                output.append({
                    "text": text,
                    "ids": tuple(int(ids[local, index]) for index in keep),
                    "offsets": tuple(tuple(int(value) for value in offsets[local, index]) for index in keep),
                    "vectors": token_values,
                })
        return output


def _spans(sentence):
    rows = []
    for start in range(len(sentence["ids"])):
        for count in range(1, 5):
            end = start + count
            if end > len(sentence["ids"]):
                continue
            left, right = sentence["offsets"][start][0], sentence["offsets"][end - 1][1]
            surface = sentence["text"][left:right]
            if not any(character.isalnum() for character in surface):
                continue
            rows.append({
                "surface": surface,
                "normalized": _normalized(surface),
                "ids": sentence["ids"][start:end],
                "vectors": sentence["vectors"][start:end],
            })
    return rows


def _prototype_sequences(profile_dir: Path):
    records = tuple(TokenPrototypeSpan(**item) for item in json.loads(
        (profile_dir / "anchor-spans.json").read_text()
    ))
    blob = (profile_dir / "anchor-token-vectors.f32").read_bytes()
    matrix = np.frombuffer(blob, dtype="<f4").reshape(-1, 1024)
    selected = [item for item in records if item.family == "role" and item.dimension == "entity"]
    sequences, kinds = [], []
    for item in selected:
        sequences.append(matrix[item.vector_start : item.vector_start + item.vector_count].astype(np.float64))
        kinds.append(item.kind)
    return sequences, tuple(kinds)


def _entity_probability(span, prototypes, kinds):
    distance = np.asarray([_dtw(span["vectors"], prototype)[0] for prototype in prototypes])[None, :]
    labels = {"positive": 0, "contrast": 1, "neutral": 2}
    groups = tuple(np.asarray([index for index, kind in enumerate(kinds) if labels[kind] == label])
                   for label in range(3))
    energy = _bank_energy(distance, groups, TAU)[0]
    logits = -energy / TAU
    probability = np.exp(logits - logits.max())
    probability /= probability.sum()
    return float(probability[0])


def _trace(row, left, right, prototypes, kinds):
    candidates = []
    left_spans, right_spans = _spans(left), _spans(right)
    left_probability, right_probability = {}, {}
    for left_index, left_span in enumerate(left_spans):
        for right_index, right_span in enumerate(right_spans):
            if left_span["normalized"] != right_span["normalized"]:
                continue
            if left_index not in left_probability:
                left_probability[left_index] = _entity_probability(left_span, prototypes, kinds)
            if right_index not in right_probability:
                right_probability[right_index] = _entity_probability(right_span, prototypes, kinds)
            distance = _dtw(left_span["vectors"], right_span["vectors"])[0]
            alignment = math.exp(-distance / 0.1)
            identical = left_span["ids"] == right_span["ids"]
            role = math.sqrt(left_probability[left_index] * right_probability[right_index])
            score = min(1.0, 0.50 * role + 0.45 * alignment + (0.05 if identical else 0.0))
            candidates.append(CandidateBinding(
                left_span["surface"], right_span["surface"], left_span["ids"], right_span["ids"],
                left_probability[left_index], right_probability[right_index], alignment,
                identical, score,
            ))
    candidates.sort(key=lambda item: (-item.score, len(item.left_tokens) + len(item.right_tokens),
                                      item.left_text.casefold(), item.right_text.casefold()))
    best = candidates[0].score if candidates else 0.0
    runner = candidates[1].score if len(candidates) > 1 else 0.0
    base = BindingTrace(
        row["row_id"], bool(row["expected_same"]), row["expected_entity"], tuple(candidates),
        candidates[0].left_text if candidates else None, best, runner, best - runner, "",
    )
    return replace(base, trace_sha256=digest(("jtrq2-binding-trace/1", asdict(base))))


def _decisions(traces, threshold, margin):
    output = []
    for trace in traces:
        accepted = trace.selected_score >= threshold and trace.margin >= margin
        correct = (
            accepted and trace.expected_same
            and _normalized(trace.selected_text or "") == _normalized(trace.expected_entity or "")
        ) or (not accepted and not trace.expected_same)
        output.append((accepted, correct))
    return output


def _select(optimization, calibration):
    candidates = []
    for threshold in THRESHOLDS:
        for margin in MARGINS:
            rows = _decisions(optimization, threshold, margin) + _decisions(calibration, threshold, margin)
            if all(correct for _, correct in rows):
                candidates.append((threshold, margin))
    return min(candidates, key=lambda item: (-item[1], -item[0])) if candidates else None


def _load(path, count):
    blob = Path(path).read_bytes()
    value = json.loads(blob)
    if value.get("schema") != "jtrq2-binding/1" or len(value.get("rows", ())) != count:
        raise ValueError("JTRQ2_DATA_INVALID")
    return value["rows"], bytes_digest(blob)


def qualify(
    model_path: str | Path, jtrq1_profile: str | Path, optimization_path: str | Path,
    calibration_path: str | Path, qualification_path: str | Path, artifact_dir: str | Path,
):
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("JTRQ2_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    profile = Path(jtrq1_profile)
    prior = json.loads((profile / "result.json").read_text())
    if prior["result_sha256"] != "9cb4212b7e7fda302f901edbf8185942affb29161eb0f8b1e5fea0d919a140f8":
        raise ValueError("JTRQ2_JTRQ1_RESULT_MISMATCH")
    optimization, optimization_sha = _load(optimization_path, 240)
    calibration, calibration_sha = _load(calibration_path, 120)
    qualification, qualification_sha = _load(qualification_path, 120)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    _install_socket_guard()
    manifest = model_manifest(model_path)
    encoder = PairEncoder(model_path)
    rows = optimization + calibration + qualification
    encoded = encoder.encode([text for row in rows for text in (row["left"], row["right"])])
    prototypes, kinds = _prototype_sequences(profile)
    traces = [_trace(row, encoded[index * 2], encoded[index * 2 + 1], prototypes, kinds)
              for index, row in enumerate(rows)]
    opt, cal, qual = traces[:240], traces[240:360], traces[360:]
    configuration = _select(opt, cal)
    if configuration is None:
        threshold = margin = None
        opt_decisions = _decisions(opt, 1.0, 1.0)
        cal_decisions = _decisions(cal, 1.0, 1.0)
        qual_decisions = _decisions(qual, 1.0, 1.0)
    else:
        threshold, margin = configuration
        opt_decisions = _decisions(opt, threshold, margin)
        cal_decisions = _decisions(cal, threshold, margin)
        qual_decisions = _decisions(qual, threshold, margin)
    all_decisions = opt_decisions + cal_decisions + qual_decisions
    accepted = [item for item in all_decisions if item[0]]
    expected_positive = sum(trace.expected_same for trace in traces)
    accepted_correct = sum(correct for accepted, correct in all_decisions if accepted)
    precision = accepted_correct / len(accepted) if accepted else 1.0
    coverage = accepted_correct / expected_positive if expected_positive else 1.0
    accuracies = tuple(sum(correct for _, correct in split) / len(split)
                       for split in (opt_decisions, cal_decisions, qual_decisions))
    from .jtrq2_verify import verify
    verification = verify(tuple(traces), threshold, margin, tuple(all_decisions))
    passed = configuration is not None and accuracies == (1.0, 1.0, 1.0) and verification["verified"]
    counterexamples = tuple(
        {"trace": plain(trace), "decision": decision}
        for trace, decision in zip(traces, all_decisions, strict=True) if not decision[1]
    )
    _write(destination / "traces.json", tuple(traces))
    _write(destination / "verification.json", verification)
    _write(destination / "counterexamples.json", counterexamples)
    _write(destination / "manifests.json", {
        "model": manifest["manifest_sha256"], "jtrq1": prior["result_sha256"],
        "optimization": optimization_sha, "calibration": calibration_sha,
        "qualification": qualification_sha,
    })
    base = JTRQ2Result(
        EXPERIMENT, CLASSIFICATIONS["pass"] if passed else CLASSIFICATIONS["semantic"],
        None if passed else "pairwise entity-binding accuracy and coverage",
        240, 120, 120, *accuracies, precision, coverage, threshold, margin,
        bool(verification["verified"]), len(counterexamples), 0, 0,
        time.monotonic() - started, int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), "",
    )
    result = replace(base, result_sha256=digest(("jtrq2-result/1", base.payload())))
    _write(destination / "result.json", result)
    return plain(result)
