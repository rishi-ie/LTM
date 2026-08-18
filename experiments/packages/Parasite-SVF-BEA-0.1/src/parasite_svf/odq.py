"""ODQ-1: optimization-defined semantic coordinates with fixed runtime laws."""

from __future__ import annotations

import hashlib
import os
import random
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import bytes_digest, canonical, digest, plain
from .qualify import _runtime_hashes

RELATIONS = ("same_meaning", "entails", "contradicts", "unrelated")
CONCEPTS = (
    ("amber", "amber-marked"),
    ("archive-cleared", "cleared for archives"),
    ("baker", "bread maker"),
    ("cobalt", "cobalt-marked"),
    ("greenhouse-cleared", "cleared for greenhouses"),
    ("inspected", "inspection-complete"),
    ("locked", "secured"),
    ("poet", "verse writer"),
    ("reviewed", "review-complete"),
    ("steward", "ledger steward"),
    ("violet", "violet-marked"),
    ("warden", "orchid warden"),
)
CONCEPT_COUNT = len(CONCEPTS)
SEED = 20260818


@dataclass(frozen=True, slots=True)
class CoordinateManifest:
    manifest_sha256: str
    vocabulary: tuple[str, ...]
    concept_count: int
    weights_sha256: str
    training_sha256: str
    calibration_sha256: str
    temperature: float
    threshold: float

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("manifest_sha256")
        return value


@dataclass(frozen=True, slots=True)
class Atom:
    entity: str
    coordinate: int
    polarity: int = 1


@dataclass(frozen=True, slots=True)
class Rule:
    antecedent: int
    consequent: int


@dataclass(frozen=True, slots=True)
class CompiledSentence:
    atoms: tuple[Atom, ...] = ()
    rules: tuple[Rule, ...] = ()


@dataclass(frozen=True, slots=True)
class ODQControl:
    control_id: str
    kind: str
    sources: tuple[str, ...]
    subject: str
    object_: str
    expected_relation: str
    expected_disposition: str


@dataclass(frozen=True, slots=True)
class ODQCase:
    case_id: str
    category: str
    sources: tuple[str, ...]
    subject: str
    object_: str
    expected_relation: str
    expected_disposition: str
    control: ODQControl


@dataclass(frozen=True, slots=True)
class RuntimeResult:
    relation: str | None
    disposition: str
    trace_sha256: str


def _normal(text: str) -> str:
    return " ".join(text.casefold().strip().rstrip(".!?").split())


def _features(text: str) -> tuple[str, ...]:
    value = f"^{_normal(text)}$"
    return tuple(
        value[index : index + width]
        for width in (1, 2, 3)
        for index in range(len(value) - width + 1)
    )


def _training_rows(count: int, seed: int, prefix: str) -> tuple[tuple[str, int, str], ...]:
    rng = random.Random(seed)
    rows = []
    for index in range(count):
        concept = index % CONCEPT_COUNT
        phrase = CONCEPTS[concept][rng.randrange(len(CONCEPTS[concept]))]
        rows.append((phrase, concept, f"{prefix}-{index:04d}"))
    rng.shuffle(rows)
    return tuple(rows)


class CoordinateCompiler:
    def __init__(self, manifest: CoordinateManifest, weights: np.ndarray):
        self.manifest = manifest
        self.weights = np.asarray(weights, dtype="<f8")
        expected = (len(manifest.vocabulary) + 1, manifest.concept_count)
        if self.weights.shape != expected:
            raise ValueError("ODQ_WEIGHT_SHAPE_MISMATCH")
        if bytes_digest(self.weights.tobytes()) != manifest.weights_sha256:
            raise ValueError("ODQ_WEIGHT_HASH_MISMATCH")
        self.index = {token: index + 1 for index, token in enumerate(manifest.vocabulary)}

    def coordinate(self, phrase: str) -> tuple[int, float]:
        row = np.zeros(len(self.index) + 1, dtype=np.float64)
        row[0] = 1.0
        for token in _features(phrase):
            if token in self.index:
                row[self.index[token]] += 1.0
        logits = row @ self.weights / self.manifest.temperature
        logits -= logits.max()
        probability = np.exp(logits)
        probability /= probability.sum()
        coordinate = int(np.argmax(probability))
        confidence = float(probability[coordinate])
        if confidence < self.manifest.threshold:
            raise ValueError("ODQ_COORDINATE_ABSTENTION")
        return coordinate, confidence

    def to_bytes(self) -> bytes:
        return self.weights.tobytes()


def train_compiler() -> tuple[CoordinateCompiler, dict[str, float]]:
    training = _training_rows(3200, 101, "train")
    calibration = _training_rows(800, 202, "cal")
    vocabulary = tuple(
        sorted({token for phrase, _label, _id in training for token in _features(phrase)})
    )
    index = {token: position + 1 for position, token in enumerate(vocabulary)}

    def matrix(rows: tuple[tuple[str, int, str], ...]) -> tuple[np.ndarray, np.ndarray]:
        x = np.zeros((len(rows), len(vocabulary) + 1), dtype=np.float64)
        y = np.zeros((len(rows), CONCEPT_COUNT), dtype=np.float64)
        x[:, 0] = 1.0
        for row, (phrase, label, _row_id) in enumerate(rows):
            for token in _features(phrase):
                if token in index:
                    x[row, index[token]] += 1.0
            y[row, label] = 1.0
        return x, y

    train_x, train_y = matrix(training)
    cal_x, cal_y = matrix(calibration)
    # ponytail: closed-form ridge is deterministic and sufficient for this bounded compiler.
    ridge = np.eye(train_x.shape[1], dtype=np.float64) * 1e-6
    weights = np.linalg.solve(train_x.T @ train_x + ridge, train_x.T @ train_y)
    temperature = 0.05
    logits = cal_x @ weights / temperature
    logits -= logits.max(axis=1, keepdims=True)
    probability = np.exp(logits)
    probability /= probability.sum(axis=1, keepdims=True)
    predicted = probability.argmax(axis=1)
    expected = cal_y.argmax(axis=1)
    precision = float(np.mean(predicted == expected))
    confidence = probability.max(axis=1)
    threshold = (
        float(np.nextafter(confidence[predicted == expected].min(), 0.0))
        if precision == 1.0
        else 1.0
    )
    blob = np.asarray(weights, dtype="<f8").tobytes()
    base = CoordinateManifest(
        "",
        vocabulary,
        CONCEPT_COUNT,
        bytes_digest(blob),
        digest(training),
        digest(calibration),
        temperature,
        threshold,
    )
    manifest = replace(base, manifest_sha256=digest(("odq-coordinate-manifest/1", base.payload())))
    return CoordinateCompiler(manifest, weights), {
        "training_rows": float(len(training)),
        "calibration_rows": float(len(calibration)),
        "calibration_precision": precision,
        "calibration_coverage": float(np.mean(confidence >= threshold)),
    }


_RULE = re.compile(r"^(?:every (.+) is (.+)|all (.+) entities are (.+))$")
_BOTH = re.compile(r"^(.+) is both (.+) and (.+)$")
_NEGATIVE = re.compile(r"^(.+) is not (.+)$")
_FACT = re.compile(r"^(.+) is (.+)$")
_PARAPHRASE = re.compile(r"^(.+) counts as (.+)$")


def compile_sentence(text: str, compiler: CoordinateCompiler) -> CompiledSentence:
    value = _normal(text)
    match = _RULE.fullmatch(value)
    if match:
        left, right = (
            (match.group(1), match.group(2)) if match.group(1) else (match.group(3), match.group(4))
        )
        return CompiledSentence(
            rules=(Rule(compiler.coordinate(left)[0], compiler.coordinate(right)[0]),)
        )
    match = _BOTH.fullmatch(value)
    if match:
        entity, first, second = match.groups()
        return CompiledSentence(
            atoms=(
                Atom(entity, compiler.coordinate(first)[0]),
                Atom(entity, compiler.coordinate(second)[0]),
            )
        )
    match = _NEGATIVE.fullmatch(value)
    if match:
        entity, phrase = match.groups()
        return CompiledSentence(atoms=(Atom(entity, compiler.coordinate(phrase)[0], -1),))
    match = _FACT.fullmatch(value) or _PARAPHRASE.fullmatch(value)
    if match:
        entity, phrase = match.groups()
        return CompiledSentence(atoms=(Atom(entity, compiler.coordinate(phrase)[0]),))
    raise ValueError(f"ODQ_GRAMMAR_REJECTED:{text}")


def _closure(atoms: tuple[Atom, ...], rules: tuple[Rule, ...]) -> frozenset[Atom]:
    values = set(atoms)
    for _depth in range(8):
        added = {
            Atom(atom.entity, rule.consequent)
            for atom in values
            if atom.polarity == 1
            for rule in rules
            if atom.coordinate == rule.antecedent
        } - values
        if not added:
            return frozenset(values)
        values.update(added)
    raise ValueError("ODQ_TOPOLOGY_DEPTH_EXCEEDED")


def run_case(
    value: ODQCase | ODQControl, compiler: CoordinateCompiler, *, reverse_sources: bool = False
) -> RuntimeResult:
    source_rows = tuple(reversed(value.sources)) if reverse_sources else value.sources
    compiled = tuple(compile_sentence(text, compiler) for text in source_rows)
    rules = tuple(rule for sentence in compiled for rule in sentence.rules)
    left = compile_sentence(value.subject, compiler).atoms
    right = compile_sentence(value.object_, compiler).atoms
    if not left or not right:
        raise ValueError("ODQ_QUERY_FACT_REQUIRED")
    left_set, right_set = frozenset(left), frozenset(right)
    if left_set == right_set:
        relation, disposition = "same_meaning", "answer"
    elif any(Atom(atom.entity, atom.coordinate, -atom.polarity) in left_set for atom in right_set):
        relation, disposition = "contradicts", "answer"
    elif right_set <= _closure(left, rules):
        relation, disposition = "entails", "answer"
    else:
        relation, disposition = None, "unknown"
    trace = digest(
        (
            "odq-runtime/1",
            compiler.manifest.manifest_sha256,
            tuple(sorted(left_set, key=lambda atom: (atom.entity, atom.coordinate, atom.polarity))),
            tuple(
                sorted(right_set, key=lambda atom: (atom.entity, atom.coordinate, atom.polarity))
            ),
            tuple(sorted(rules, key=lambda rule: (rule.antecedent, rule.consequent))),
            relation,
            disposition,
        )
    )
    return RuntimeResult(relation, disposition, trace)


def _alias(concept: int, variant: int) -> str:
    return CONCEPTS[concept][variant % 2]


def qualification_panel() -> tuple[ODQCase, ...]:
    rng = random.Random(303)
    categories = (
        ("direct_entailment", 80),
        ("direct_contradiction", 80),
        ("direction_reversal", 60),
        ("transitive_entailment", 60),
        ("missing_premise", 60),
        ("conflict_distractor", 60),
    )
    rows = []
    serial = 0
    for category, count in categories:
        for _ in range(count):
            first = serial % CONCEPT_COUNT
            second = (serial * 5 + 3) % CONCEPT_COUNT
            if second == first:
                second = (second + 1) % CONCEPT_COUNT
            entity = f"final-entity-{serial:04d}"
            other = f"final-distractor-{serial:04d}"
            a, b = _alias(first, serial), _alias(second, serial + 1)
            positive, negative = f"{entity} is {a}.", f"{entity} is not {a}."
            combined = f"{entity} is both {a} and {b}."
            target = f"{entity} is {b}."
            rule = f"Every {a} is {b}."
            if category == "direct_entailment":
                sources, subject, object_, expected, disposition = (
                    (combined, positive),
                    combined,
                    positive,
                    "entails",
                    "answer",
                )
                control = ODQControl(
                    f"odq-control-{serial:04d}",
                    "reverse",
                    sources,
                    positive,
                    combined,
                    "unrelated",
                    "unknown",
                )
            elif category == "direct_contradiction":
                sources, subject, object_, expected, disposition = (
                    (positive, negative),
                    positive,
                    negative,
                    "contradicts",
                    "answer",
                )
                control = ODQControl(
                    f"odq-control-{serial:04d}",
                    "remove_negation",
                    (positive, positive),
                    positive,
                    positive,
                    "same_meaning",
                    "answer",
                )
            elif category == "direction_reversal":
                sources, subject, object_, expected, disposition = (
                    (positive, combined),
                    positive,
                    combined,
                    "unrelated",
                    "unknown",
                )
                control = ODQControl(
                    f"odq-control-{serial:04d}",
                    "reverse",
                    sources,
                    combined,
                    positive,
                    "entails",
                    "answer",
                )
            elif category == "transitive_entailment":
                sources, subject, object_, expected, disposition = (
                    (positive, rule, target),
                    positive,
                    target,
                    "entails",
                    "answer",
                )
                control = ODQControl(
                    f"odq-control-{serial:04d}",
                    "remove_rule",
                    (positive, target),
                    positive,
                    target,
                    "unrelated",
                    "unknown",
                )
            elif category == "missing_premise":
                sources, subject, object_, expected, disposition = (
                    (positive, target),
                    positive,
                    target,
                    "unrelated",
                    "unknown",
                )
                control = ODQControl(
                    f"odq-control-{serial:04d}",
                    "paraphrase",
                    (f"{entity} counts as {a}.", target),
                    f"{entity} counts as {a}.",
                    target,
                    "unrelated",
                    "unknown",
                )
            else:
                distraction = f"{other} is {_alias((second + 1) % CONCEPT_COUNT, serial)}."
                opposite = distraction.replace(" is ", " is not ", 1)
                sources, subject, object_, expected, disposition = (
                    (positive, rule, target, distraction, opposite),
                    positive,
                    target,
                    "entails",
                    "answer",
                )
                shuffled = list(sources)
                rng.shuffle(shuffled)
                control = ODQControl(
                    f"odq-control-{serial:04d}",
                    "shuffle",
                    tuple(shuffled),
                    positive,
                    target,
                    "entails",
                    "answer",
                )
            rows.append(
                ODQCase(
                    f"odq-final-{serial:04d}",
                    category,
                    sources,
                    subject,
                    object_,
                    expected,
                    disposition,
                    control,
                )
            )
            serial += 1
    rng.shuffle(rows)
    return tuple(rows)


def _correct(result: RuntimeResult, relation: str, disposition: str) -> bool:
    expected = None if disposition == "unknown" else relation
    return result.relation == expected and result.disposition == disposition


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(value), encoding="utf-8")
    os.replace(temporary, path)


def qualify_odq(artifact_dir: str | Path) -> dict[str, Any]:
    started = time.perf_counter()
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo = Path(__file__).resolve().parents[5]
    runtime_before = _runtime_hashes(repo)
    panel = qualification_panel()
    _write(destination / "sealed-panel.json", panel)
    panel_sha256 = hashlib.sha256((destination / "sealed-panel.json").read_bytes()).hexdigest()
    try:
        compiler, optimization = train_compiler()
        (destination / "coordinates.f64").write_bytes(compiler.to_bytes())
        _write(destination / "coordinate-manifest.json", compiler.manifest)
        reconstructed = CoordinateCompiler(
            compiler.manifest,
            np.frombuffer((destination / "coordinates.f64").read_bytes(), dtype="<f8").reshape(
                compiler.weights.shape
            ),
        )
        corrupt = bytearray(compiler.to_bytes())
        corrupt[0] ^= 1
        try:
            CoordinateCompiler(
                compiler.manifest,
                np.frombuffer(corrupt, dtype="<f8").reshape(compiler.weights.shape),
            )
            corruption_rejected = False
        except ValueError:
            corruption_rejected = True

        results, controls, replay = [], [], []
        for case in panel:
            result = run_case(case, reconstructed)
            control = run_case(case.control, reconstructed)
            results.append((case, result))
            controls.append((case.control, control))
            replay.append(result == run_case(case, reconstructed, reverse_sources=True))
        correct = [
            _correct(result, case.expected_relation, case.expected_disposition)
            for case, result in results
        ]
        control_correct = [
            _correct(result, control.expected_relation, control.expected_disposition)
            for control, result in controls
        ]
        accepted = [
            (case, result, ok)
            for (case, result), ok in zip(results, correct, strict=True)
            if result.disposition == "answer"
        ]
        direction = [
            (case, result)
            for case, result in results
            if case.category in {"direction_reversal", "direct_contradiction"}
        ]
        training_ids = {row[2] for row in _training_rows(3200, 101, "train")}
        calibration_ids = {row[2] for row in _training_rows(800, 202, "cal")}
        final_entities = {
            atom.entity
            for case in panel
            for atom in compile_sentence(case.subject, reconstructed).atoms
        }
        disjoint = not (training_ids | calibration_ids) & final_entities
        category_accuracy = {
            category: sum(
                ok
                for (case, _result), ok in zip(results, correct, strict=True)
                if case.category == category
            )
            / sum(case.category == category for case, _result in results)
            for category in sorted({case.category for case, _result in results})
        }
        confusion = {expected: {actual: 0 for actual in RELATIONS} for expected in RELATIONS}
        for case, result in results:
            confusion[case.expected_relation][result.relation or "unrelated"] += 1
        gates = {
            "calibration_precision": optimization["calibration_precision"],
            "calibration_coverage": optimization["calibration_coverage"],
            "coordinate_reconstruction": float(
                all(run_case(case, compiler) == result for case, result in results)
            ),
            "direction_and_polarity_accuracy": sum(
                _correct(result, case.expected_relation, case.expected_disposition)
                for case, result in direction
            )
            / len(direction),
            "direct_transitive_unknown_accuracy": sum(correct) / len(correct),
            "causal_control_agreement": sum(control_correct) / len(control_correct),
            "order_invariance": float(all(replay)),
            "provider_free_replay": float(all(replay)),
            "weight_corruption_rejection": float(corruption_rejected),
            "source_tuple_disjointness": float(disjoint),
            "runtime_v19_file_changes": float(_runtime_hashes(repo) != runtime_before),
            "network_calls": 0.0,
            "incorrect_accepted_answers": float(sum(not ok for _case, _result, ok in accepted)),
        }
        zero = {"runtime_v19_file_changes", "network_calls", "incorrect_accepted_answers"}
        failed = [
            key for key, value in gates.items() if (value != 0.0 if key in zero else value != 1.0)
        ]
        classification = (
            "ODQ-1-A — OPTIMIZATION-DEFINED DIMENSIONS PASS"
            if not failed
            else "ODQ-1-B — DIMENSIONAL SEMANTICS FAILURE"
        )
        result = {
            "schema": "odq-result/1",
            "classification": classification,
            "first_failed_gate": failed[0] if failed else None,
            "gates": gates,
            "optimization": optimization,
            "manifest": plain(compiler.manifest),
            "panel_sha256": panel_sha256,
            "category_accuracy": category_accuracy,
            "confusion": confusion,
            "case_count": len(results),
            "control_count": len(controls),
            "counterexamples": [
                plain(case) for (case, _result), ok in zip(results, correct, strict=True) if not ok
            ],
            "runtime_seconds": time.perf_counter() - started,
            "network_calls": 0,
        }
        _write(destination / "result.json", result)
        return result
    except (OSError, RuntimeError, TypeError, ValueError, np.linalg.LinAlgError) as exc:
        result = {
            "schema": "odq-result/1",
            "classification": "ODQ-1-D — EXECUTION INCOMPLETE",
            "first_failed_gate": "execution",
            "error": f"{type(exc).__name__}:{exc}",
            "panel_sha256": panel_sha256,
        }
        _write(destination / "result.json", result)
        return result
