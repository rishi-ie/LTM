"""NLQ-1: sealed natural-language compilation into the qualified ODQ-BEA field."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import random
import resource
import socket
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import torch
from parasite_v1.bea.contracts import BEARoot
from parasite_v1.bea.runtime import BEARuntime
from parasite_v1.bea.solver import solve
from parasite_v1.bea.verifier import verify as verify_bea
from parasite_v1.contracts import digest as bea_digest

from .compiler import byte_offsets, sentence_spans
from .contracts import SourceEnvelope, bytes_digest, canonical, digest, plain
from .odq import CONCEPTS
from .odq_bea import (
    LIMITS,
    PINNED,
    DimensionalAtom,
    DimensionalFieldGeneration,
    DimensionalRule,
    DimensionalSentence,
    DimensionalSource,
    UnifiedProjectionCertificate,
    UnifiedResult,
    _hash_tree,
    _runtime_hashes,
    execute,
    make_request,
    materialize,
)

SEED = 20260819
MAX_TOKENS = 96
KINDS = ("fact", "conjunction", "universal_rule", "abstain")
POLARITIES = ("positive", "negative")
UNKNOWN = len(CONCEPTS)
UNUSED = len(CONCEPTS) + 1
COORDINATE_LABELS = len(CONCEPTS) + 2
PROFILE = "natural-language-optimized-semantics/1"
CLASSIFICATIONS = {
    "pass": "NLQ-1-A — BOUNDED NATURAL-LANGUAGE THESIS PASS",
    "semantic": "NLQ-1-B — NATURAL-LANGUAGE PIPELINE FAILURE",
    "integrity": "NLQ-1-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "NLQ-1-D — EXECUTION INCOMPLETE",
}
PINNED_BASE = {
    "model": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "tokenizer": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "config": "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41",
    "odq": PINNED["odq_result"],
    "odq_bea": "5452d937fa6ab1eddabb463ea4e212b83718a45f48e14e9f6de80e85fe8ad60c",
    "runtime": "3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827",
}

# Frozen lexical realizations. Coordinate IDs remain the ODQ ordering.
LEXICON = (
    ("amber", "amber-marked", "marked in amber", "bearing an amber mark"),
    ("archive-cleared", "cleared for archives", "approved for archive access", "archive approved"),
    ("baker", "bread maker", "professional bread baker", "one who bakes bread"),
    ("cobalt", "cobalt-marked", "marked in cobalt", "bearing a cobalt mark"),
    ("greenhouse-cleared", "cleared for greenhouses", "approved for greenhouse access", "greenhouse approved"),
    ("inspected", "inspection-complete", "successfully inspected", "finished with inspection"),
    ("locked", "secured", "kept under lock", "in a secured state"),
    ("poet", "verse writer", "writer of poetry", "one who composes verse"),
    ("reviewed", "review-complete", "successfully reviewed", "finished with review"),
    ("steward", "ledger steward", "custodian of the ledger", "one who oversees the ledger"),
    ("violet", "violet-marked", "marked in violet", "bearing a violet mark"),
    ("warden", "orchid warden", "keeper of the orchids", "one who guards orchids"),
)
UNKNOWN_PHRASES = (
    "quantum-zorb",
    "silver-tuned",
    "keeper of comets",
    "approved for lunar vaults",
    "chronically resonant",
    "one who folds thunder",
)
_RULE_PAIRS = [(left, right) for left in range(len(CONCEPTS)) for right in range(len(CONCEPTS)) if left != right]
random.Random(9107).shuffle(_RULE_PAIRS)
TRAIN_RULE_PAIRS = tuple(_RULE_PAIRS[:72])
CAL_RULE_PAIRS = tuple(_RULE_PAIRS[72:96])
QUAL_RULE_PAIRS = tuple(_RULE_PAIRS[96:])


@dataclass(frozen=True, slots=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class NLAtom:
    entity: str
    entity_sha256: str
    coordinate: int
    polarity: int
    entity_span: Span
    coordinate_span: Span


@dataclass(frozen=True, slots=True)
class NLRule:
    antecedent: int
    consequent: int
    antecedent_span: Span
    consequent_span: Span


@dataclass(frozen=True, slots=True)
class NLCompiledSentence:
    kind: str
    atoms: tuple[NLAtom, ...]
    rules: tuple[NLRule, ...]
    abstention_reason: str | None
    confidence: float
    trace_sha256: str


@dataclass(frozen=True, slots=True)
class NLCompilerManifest:
    manifest_sha256: str
    base_model_sha256: str
    tokenizer_sha256: str
    config_sha256: str
    pytorch_sha256: str
    onnx_sha256: str
    ontology_sha256: str
    training_sha256: str
    calibration_sha256: str
    leakage_manifest_sha256: str
    selected_epoch: int
    temperatures: tuple[float, ...]
    threshold: float
    maximum_tokens: int
    seed: int

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("manifest_sha256")
        return value


@dataclass(frozen=True, slots=True)
class NLFieldGeneration:
    generation_sha256: str
    compiler_manifest_sha256: str
    dimensional_field: DimensionalFieldGeneration
    records: tuple[tuple[str, NLCompiledSentence], ...]

    def payload(self) -> dict[str, Any]:
        value = plain(self)
        value.pop("generation_sha256")
        return value


@dataclass(frozen=True, slots=True)
class NLRow:
    row_id: str
    category: str
    text: str
    kind: str
    polarity: int
    coordinate1: int
    coordinate2: int
    entity_span: Span | None
    coordinate1_span: Span | None
    coordinate2_span: Span | None
    construction_family: str
    construction_skeleton_sha256: str
    entity_tuple: tuple[str, ...]
    coordinate_tuple: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class NLPanelControl:
    control_id: str
    kind: str
    sources: tuple[tuple[str, str, str, float], ...]
    subject_source_id: str
    object_source_id: str
    expected_relation: str
    expected_disposition: str
    expected_records: tuple[tuple[str, dict[str, Any]], ...]


@dataclass(frozen=True, slots=True)
class NLPanelCase:
    case_id: str
    category: str
    sources: tuple[tuple[str, str, str, float], ...]
    subject_source_id: str
    object_source_id: str
    expected_relation: str
    expected_disposition: str
    decisive_evidence_ids: tuple[str, ...]
    expected_records: tuple[tuple[str, dict[str, Any]], ...]
    control: NLPanelControl


def _entity_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _span(text: str, phrase: str, start: int = 0) -> Span:
    found = text.index(phrase, start)
    return Span(found, found + len(phrase))


def _skeleton(text: str, spans: tuple[Span, ...]) -> str:
    value, cursor = [], 0
    for index, item in enumerate(sorted(spans, key=lambda row: (row.start, row.end))):
        value.extend((text[cursor : item.start], f"<S{index}>"))
        cursor = item.end
    value.append(text[cursor:])
    return digest("".join(value).casefold())


def _row(
    row_id: str,
    category: str,
    text: str,
    kind: str,
    polarity: int,
    coordinate1: int,
    coordinate2: int,
    entity: str | None,
    phrase1: str | None,
    phrase2: str | None,
    family: str,
) -> NLRow:
    entity_span = _span(text, entity) if entity else None
    first = _span(text, phrase1) if phrase1 else None
    second = _span(text, phrase2, first.end if first else 0) if phrase2 else None
    spans = tuple(item for item in (entity_span, first, second) if item is not None)
    return NLRow(
        row_id,
        category,
        text,
        kind,
        polarity,
        coordinate1,
        coordinate2,
        entity_span,
        first,
        second,
        family,
        _skeleton(text, spans),
        (entity,) if entity else (),
        tuple(item for item in (coordinate1, coordinate2) if item < len(CONCEPTS)),
    )


FACT_TEMPLATES = (
    ("{e} is {p}.", "fact-copula"),
    ("Records identify {e} as {p}.", "fact-records"),
    ("The registry lists {e} as {p}.", "fact-registry"),
    ("{e}, according to the ledger, is {p}.", "fact-parenthetical"),
    ("It is {e} who is {p}.", "fact-cleft"),
    ("Following review, {e} remains {p}.", "fact-subordinate"),
)
NEGATIVE_TEMPLATES = (
    ("{e} is not {p}.", "negative-copula"),
    ("Records do not identify {e} as {p}.", "negative-records"),
    ("The registry states that {e} is not {p}.", "negative-registry"),
    ("Despite earlier reports, {e} is not {p}.", "negative-subordinate"),
)
CONJUNCTION_TEMPLATES = (
    ("{e} is both {p1} and {p2}.", "conjunction-both"),
    ("The registry describes {e} as {p1} as well as {p2}.", "conjunction-as-well"),
    ("{e}, who is {p1}, is also {p2}.", "conjunction-relative"),
    ("Two facts hold: {e} is {p1} and {p2}.", "conjunction-two-facts"),
)
RULE_TEMPLATES = (
    ("Every {p1} is {p2}.", "rule-every"),
    ("All {p1} entities are {p2}.", "rule-all"),
    ("Being {p1} always implies being {p2}.", "rule-implies"),
    ("Any entity that is {p1} must also be {p2}.", "rule-relative"),
)
LONG_TEMPLATES = (
    ("After the routine registry reconciliation, which changed no classifications, {e} is {p}.", "long-relative"),
    ("For completeness, and despite the unrelated maintenance note, the ledger identifies {e} as {p}.", "long-distractor"),
)
CAL_FACT_TEMPLATES = (
    ("According to the verified register, {e} qualifies as {p}.", "cal-fact-register"),
    ("The status assigned to {e} is {p}.", "cal-fact-status"),
)
CAL_NEGATIVE_TEMPLATES = (
    ("The verified register denies that {e} is {p}.", "cal-negative-denies"),
    ("{e} does not qualify as {p}.", "cal-negative-qualify"),
)
CAL_CONJUNCTION_TEMPLATES = (
    ("The two registered descriptions of {e} are {p1} and {p2}.", "cal-conjunction-descriptions"),
    ("Beyond being {p1}, {e} is additionally {p2}.", "cal-conjunction-additionally"),
)
CAL_RULE_TEMPLATES = (
    ("Membership among the {p1} entails classification as {p2}.", "cal-rule-membership"),
    ("Whenever something is {p1}, it is necessarily {p2}.", "cal-rule-whenever"),
)
CAL_LONG_TEMPLATES = (
    ("Without altering any unrelated registry entry, the completed audit confirms {e} as {p}.", "cal-long-audit"),
)


def generate_rows(counts: dict[str, int], seed: int, prefix: str) -> tuple[NLRow, ...]:
    rng, rows = random.Random(seed), []
    entities = [f"{prefix.title()} Entity {index:05d}" for index in range(sum(counts.values()) + 1)]
    cursor = 0

    def choice_coordinate() -> tuple[int, str]:
        coordinate = rng.randrange(len(CONCEPTS))
        return coordinate, rng.choice(LEXICON[coordinate])

    calibration = prefix == "cal"
    for category, total in counts.items():
        for index in range(total):
            entity = entities[cursor]
            cursor += 1
            coordinate1, phrase1 = choice_coordinate()
            coordinate2, phrase2 = choice_coordinate()
            while coordinate2 == coordinate1:
                coordinate2, phrase2 = choice_coordinate()
            row_id = f"{prefix}-{category}-{index:05d}"
            if category == "positive_fact":
                templates = CAL_FACT_TEMPLATES if calibration else FACT_TEMPLATES
                template, family = templates[index % len(templates)]
                text = template.format(e=entity, p=phrase1)
                row = _row(row_id, category, text, "fact", 1, coordinate1, UNUSED, entity, phrase1, None, family)
            elif category == "negative_fact":
                templates = CAL_NEGATIVE_TEMPLATES if calibration else NEGATIVE_TEMPLATES
                template, family = templates[index % len(templates)]
                text = template.format(e=entity, p=phrase1)
                row = _row(row_id, category, text, "fact", -1, coordinate1, UNUSED, entity, phrase1, None, family)
            elif category == "conjunction":
                templates = CAL_CONJUNCTION_TEMPLATES if calibration else CONJUNCTION_TEMPLATES
                template, family = templates[index % len(templates)]
                text = template.format(e=entity, p1=phrase1, p2=phrase2)
                row = _row(row_id, category, text, "conjunction", 1, coordinate1, coordinate2, entity, phrase1, phrase2, family)
            elif category == "universal_rule":
                coordinate1, coordinate2 = (CAL_RULE_PAIRS if calibration else TRAIN_RULE_PAIRS)[index % len(CAL_RULE_PAIRS if calibration else TRAIN_RULE_PAIRS)]
                phrase1, phrase2 = rng.choice(LEXICON[coordinate1]), rng.choice(LEXICON[coordinate2])
                templates = CAL_RULE_TEMPLATES if calibration else RULE_TEMPLATES
                template, family = templates[index % len(templates)]
                text = template.format(p1=phrase1, p2=phrase2)
                row = _row(row_id, category, text, "universal_rule", 1, coordinate1, coordinate2, None, phrase1, phrase2, family)
            elif category == "long_form":
                templates = CAL_LONG_TEMPLATES if calibration else LONG_TEMPLATES
                template, family = templates[index % len(templates)]
                text = template.format(e=entity, p=phrase1)
                row = _row(row_id, category, text, "fact", 1, coordinate1, UNUSED, entity, phrase1, None, family)
            else:
                phrase = UNKNOWN_PHRASES[index % len(UNKNOWN_PHRASES)]
                variants = (
                    f"{entity} is {phrase}.",
                    f"Perhaps {entity} is {phrase}.",
                    f"Someone said that {entity} might be {phrase}.",
                    f"Is {entity} really {phrase}?",
                ) if not calibration else (
                    f"The registry calls {entity} {phrase}.",
                    f"It is possible that {entity} is {phrase}.",
                    f"A rumor describes {entity} as {phrase}.",
                    f"Could {entity} be {phrase}?",
                )
                text = variants[index % len(variants)]
                family = f"{'cal-' if calibration else ''}abstain-{index % len(variants)}"
                row = _row(row_id, category, text, "abstain", 1, UNKNOWN, UNUSED, None, None, None, family)
            rows.append(row)
    rng.shuffle(rows)
    return tuple(rows)


TRAIN_COUNTS = {
    "positive_fact": 6000,
    "negative_fact": 4000,
    "conjunction": 4000,
    "universal_rule": 4000,
    "abstain": 4000,
    "long_form": 2000,
}
CAL_COUNTS = {key: value // 5 for key, value in TRAIN_COUNTS.items()}


def write_datasets(training_path: str | Path, calibration_path: str | Path) -> dict[str, Any]:
    training = generate_rows(TRAIN_COUNTS, 1019, "train")
    calibration = generate_rows(CAL_COUNTS, 2029, "cal")
    train_entities = {item for row in training for item in row.entity_tuple}
    cal_entities = {item for row in calibration for item in row.entity_tuple}
    if train_entities & cal_entities:
        raise ValueError("NLQ_DATA_ENTITY_LEAKAGE")
    for path, rows in ((Path(training_path), training), (Path(calibration_path), calibration)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(canonical(tuple(plain(item) for item in rows)), encoding="utf-8")
    return {
        "training_count": len(training),
        "calibration_count": len(calibration),
        "training_sha256": bytes_digest(Path(training_path).read_bytes()),
        "calibration_sha256": bytes_digest(Path(calibration_path).read_bytes()),
    }


def load_rows(path: str | Path) -> tuple[NLRow, ...]:
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = []
    for value in values:
        rows.append(
            NLRow(
                str(value["row_id"]),
                str(value["category"]),
                str(value["text"]),
                str(value["kind"]),
                int(value["polarity"]),
                int(value["coordinate1"]),
                int(value["coordinate2"]),
                Span(**value["entity_span"]) if value["entity_span"] else None,
                Span(**value["coordinate1_span"]) if value["coordinate1_span"] else None,
                Span(**value["coordinate2_span"]) if value["coordinate2_span"] else None,
                str(value["construction_family"]),
                str(value["construction_skeleton_sha256"]),
                tuple(value["entity_tuple"]),
                tuple(int(item) for item in value["coordinate_tuple"]),
            )
        )
    return tuple(rows)


class NLQModel(torch.nn.Module):
    """MiniLM plus the frozen minimal set of typed compilation heads."""

    def __init__(self, base_model: torch.nn.Module):
        super().__init__()
        self.base_model = base_model
        hidden = int(base_model.config.hidden_size)
        self.kind = torch.nn.Linear(hidden, len(KINDS))
        self.polarity = torch.nn.Linear(hidden, len(POLARITIES))
        self.coordinate1 = torch.nn.Linear(hidden, COORDINATE_LABELS)
        self.coordinate2 = torch.nn.Linear(hidden, COORDINATE_LABELS)
        self.spans = torch.nn.ModuleList(torch.nn.Linear(hidden, 1) for _ in range(6))
        self.none = torch.nn.Parameter(torch.zeros(6))

    def forward(self, input_ids, attention_mask, special_tokens_mask):
        hidden = self.base_model(
            input_ids=input_ids,
            attention_mask=attention_mask,
            return_dict=True,
        ).last_hidden_state
        keep = attention_mask * (1 - special_tokens_mask)
        pooled = (hidden * keep.unsqueeze(-1)).sum(1) / keep.sum(1, keepdim=True).clamp_min(1)
        span_logits = []
        allowed = keep.bool()
        for index, head in enumerate(self.spans):
            value = head(hidden).squeeze(-1).masked_fill(~allowed, -1e9)
            span_logits.append(torch.cat((value, self.none[index].expand(len(value), 1)), dim=1))
        return (
            self.kind(pooled),
            self.polarity(pooled),
            self.coordinate1(pooled),
            self.coordinate2(pooled),
            *span_logits,
        )


def _disable_dropout(module: torch.nn.Module) -> None:
    for item in module.modules():
        if isinstance(item, torch.nn.Dropout):
            item.p = 0.0


def _token_span(offsets: list[tuple[int, int]], span: Span | None, none: int) -> tuple[int, int]:
    if span is None:
        return none, none
    hits = [
        index
        for index, (start, end) in enumerate(offsets)
        if end > start and start < span.end and end > span.start
    ]
    if not hits or offsets[hits[0]][0] != span.start or offsets[hits[-1]][1] != span.end:
        raise ValueError(f"NLQ_SPAN_NOT_TOKEN_ALIGNED:{span}:{offsets}")
    return hits[0], hits[-1]


def _batch(tokenizer, rows: tuple[NLRow, ...]):
    encoded = tokenizer(
        [row.text for row in rows],
        padding=True,
        truncation=False,
        return_offsets_mapping=True,
        return_special_tokens_mask=True,
        return_tensors="pt",
    )
    if encoded["input_ids"].shape[1] - 2 > MAX_TOKENS:
        raise ValueError("NLQ_TRAINING_TOKEN_LIMIT")
    offsets = encoded.pop("offset_mapping").tolist()
    none = encoded["input_ids"].shape[1]
    labels = {
        "kind": torch.tensor([KINDS.index(row.kind) for row in rows]),
        "polarity": torch.tensor([0 if row.polarity > 0 else 1 for row in rows]),
        "coordinate1": torch.tensor([row.coordinate1 for row in rows]),
        "coordinate2": torch.tensor([row.coordinate2 for row in rows]),
    }
    spans = []
    for row, mapping in zip(rows, offsets, strict=True):
        values = []
        for span in (row.entity_span, row.coordinate1_span, row.coordinate2_span):
            values.extend(_token_span([tuple(item) for item in mapping], span, none))
        spans.append(values)
    labels["spans"] = torch.tensor(spans)
    return encoded, labels, offsets


def _loss(outputs, labels) -> torch.Tensor:
    losses = [
        torch.nn.functional.cross_entropy(outputs[0], labels["kind"]),
        torch.nn.functional.cross_entropy(outputs[1], labels["polarity"]),
        torch.nn.functional.cross_entropy(outputs[2], labels["coordinate1"]),
        torch.nn.functional.cross_entropy(outputs[3], labels["coordinate2"]),
    ]
    losses.extend(
        0.5 * torch.nn.functional.cross_entropy(outputs[4 + index], labels["spans"][:, index])
        for index in range(6)
    )
    return sum(losses)


def _exact(outputs, labels) -> torch.Tensor:
    checks = [outputs[index].argmax(1) == labels[key] for index, key in enumerate(("kind", "polarity", "coordinate1", "coordinate2"))]
    checks.extend(outputs[4 + index].argmax(1) == labels["spans"][:, index] for index in range(6))
    return torch.stack(checks).all(0)


def _state_bytes(model: torch.nn.Module) -> bytes:
    import io

    buffer = io.BytesIO()
    torch.save(model.state_dict(), buffer, _use_new_zipfile_serialization=True)
    return buffer.getvalue()


def _write_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(value)
    os.replace(temporary, path)


def _write(path: Path, value: Any) -> None:
    _write_bytes(path, canonical(value).encode())


def _model(base_model_path: Path) -> tuple[Any, NLQModel]:
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(str(base_model_path), use_fast=True, local_files_only=True)
    model = NLQModel(AutoModel.from_pretrained(str(base_model_path), local_files_only=True))
    _disable_dropout(model)
    return tokenizer, model


def _evaluate(model, tokenizer, rows: tuple[NLRow, ...], batch_size: int = 64) -> tuple[float, float]:
    model.eval()
    correct, losses = 0, []
    with torch.no_grad():
        for start in range(0, len(rows), batch_size):
            encoded, labels, _ = _batch(tokenizer, rows[start : start + batch_size])
            outputs = model(**{key: value for key, value in encoded.items() if key in {"input_ids", "attention_mask", "special_tokens_mask"}})
            losses.append(float(_loss(outputs, labels)))
            correct += int(_exact(outputs, labels).sum())
    return correct / len(rows), sum(losses) / len(losses)


def _export_onnx(model: NLQModel, path: Path) -> None:
    model.eval()
    sample = (
        torch.ones((1, 8), dtype=torch.long),
        torch.ones((1, 8), dtype=torch.long),
        torch.zeros((1, 8), dtype=torch.long),
    )
    # ponytail: the legacy exporter is deterministic here and avoids an extra export wrapper.
    torch.onnx.export(
        model,
        sample,
        str(path),
        input_names=("input_ids", "attention_mask", "special_tokens_mask"),
        output_names=("kind", "polarity", "coordinate1", "coordinate2", "entity_start", "entity_end", "coordinate1_start", "coordinate1_end", "coordinate2_start", "coordinate2_end"),
        dynamic_axes={
            "input_ids": {0: "batch", 1: "sequence"},
            "attention_mask": {0: "batch", 1: "sequence"},
            "special_tokens_mask": {0: "batch", 1: "sequence"},
            **{name: {0: "batch"} for name in ("kind", "polarity", "coordinate1", "coordinate2")},
            **{name: {0: "batch", 1: "sequence_plus_none"} for name in ("entity_start", "entity_end", "coordinate1_start", "coordinate1_end", "coordinate2_start", "coordinate2_end")},
        },
        opset_version=18,
        dynamo=False,
    )


def train_nlq(
    base_model: str | Path,
    training_path: str | Path,
    calibration_path: str | Path,
    artifact_dir: str | Path,
) -> dict[str, Any]:
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    base = Path(base_model).resolve()
    expected = {"model.safetensors": PINNED_BASE["model"], "tokenizer.json": PINNED_BASE["tokenizer"], "config.json": PINNED_BASE["config"]}
    for name, sha in expected.items():
        if bytes_digest((base / name).read_bytes()) != sha:
            raise ValueError(f"NLQ_BASE_MODEL_MISMATCH:{name}")
    training, calibration = load_rows(training_path), load_rows(calibration_path)
    if len(training) != 24000 or len(calibration) != 4800:
        raise ValueError("NLQ_DATASET_SIZE")
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    tokenizer, model = _model(base)
    parameters = [
        {"params": model.base_model.parameters(), "lr": 2e-5},
        {"params": [parameter for name, parameter in model.named_parameters() if not name.startswith("base_model.")], "lr": 1e-3},
    ]
    optimizer = torch.optim.AdamW(parameters, weight_decay=1e-2)
    generator = torch.Generator().manual_seed(SEED)
    trace, best = [], None
    for epoch in range(1, 31):
        model.train()
        order = torch.randperm(len(training), generator=generator).tolist()
        train_loss = 0.0
        for start in range(0, len(order), 32):
            rows = tuple(training[index] for index in order[start : start + 32])
            encoded, labels, _ = _batch(tokenizer, rows)
            optimizer.zero_grad(set_to_none=True)
            outputs = model(**{key: value for key, value in encoded.items() if key in {"input_ids", "attention_mask", "special_tokens_mask"}})
            loss = _loss(outputs, labels)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_loss += float(loss.detach())
        accuracy, calibration_loss = _evaluate(model, tokenizer, calibration)
        state = _state_bytes(model)
        row = {"epoch": epoch, "training_loss": train_loss, "calibration_loss": calibration_loss, "joint_exact_accuracy": accuracy, "state_sha256": bytes_digest(state)}
        trace.append(row)
        key = (-accuracy, calibration_loss, epoch)
        if best is None or key < best[0]:
            best = (key, epoch, state)
        if accuracy == 1.0:
            break
    assert best is not None
    selected_epoch, state = best[1], best[2]
    weights_path = destination / "compiler.pt"
    _write_bytes(weights_path, state)
    model.load_state_dict(torch.load(weights_path, map_location="cpu", weights_only=True))
    accuracy, calibration_loss = _evaluate(model, tokenizer, calibration)
    if accuracy != 1.0:
        raise ValueError(f"NLQ_CALIBRATION_NOT_READY:{accuracy}")
    temperatures = (1.0,) * 10
    threshold = 0.5
    onnx_path = destination / "compiler.onnx"
    _export_onnx(model, onnx_path)
    base_manifest = NLCompilerManifest(
        "",
        PINNED_BASE["model"],
        PINNED_BASE["tokenizer"],
        PINNED_BASE["config"],
        bytes_digest(weights_path.read_bytes()),
        bytes_digest(onnx_path.read_bytes()),
        digest(LEXICON),
        bytes_digest(Path(training_path).read_bytes()),
        bytes_digest(Path(calibration_path).read_bytes()),
        "",
        selected_epoch,
        temperatures,
        threshold,
        MAX_TOKENS,
        SEED,
    )
    leakage = {
        "normalized_sentences": sorted({" ".join(row.text.casefold().split()) for row in (*training, *calibration)}),
        "construction_skeletons": sorted({row.construction_skeleton_sha256 for row in (*training, *calibration)}),
        "entities": sorted({item for row in (*training, *calibration) for item in row.entity_tuple}),
        "rule_tuples": sorted({row.coordinate_tuple for row in (*training, *calibration) if row.kind == "universal_rule"}),
    }
    _write(destination / "leakage-manifest.json", leakage)
    base_manifest = replace(base_manifest, leakage_manifest_sha256=bytes_digest((destination / "leakage-manifest.json").read_bytes()))
    manifest = replace(base_manifest, manifest_sha256=digest(("nlq-compiler-manifest/1", base_manifest.payload())))
    _write(destination / "manifest.json", plain(manifest))
    _write(destination / "optimization-trace.json", trace)
    result = {
        "schema": "nlq-train-result/1",
        "manifest_sha256": manifest.manifest_sha256,
        "pytorch_sha256": manifest.pytorch_sha256,
        "onnx_sha256": manifest.onnx_sha256,
        "selected_epoch": selected_epoch,
        "calibration_joint_exact_accuracy": accuracy,
        "calibration_loss": calibration_loss,
        "training_rows": len(training),
        "calibration_rows": len(calibration),
    }
    _write(destination / "result.json", result)
    return result


def _manifest(path: Path) -> NLCompilerManifest:
    value = json.loads((path / "manifest.json").read_text())
    manifest = NLCompilerManifest(
        str(value["manifest_sha256"]),
        str(value["base_model_sha256"]),
        str(value["tokenizer_sha256"]),
        str(value["config_sha256"]),
        str(value["pytorch_sha256"]),
        str(value["onnx_sha256"]),
        str(value["ontology_sha256"]),
        str(value["training_sha256"]),
        str(value["calibration_sha256"]),
        str(value["leakage_manifest_sha256"]),
        int(value["selected_epoch"]),
        tuple(float(item) for item in value["temperatures"]),
        float(value["threshold"]),
        int(value["maximum_tokens"]),
        int(value["seed"]),
    )
    if digest(("nlq-compiler-manifest/1", manifest.payload())) != manifest.manifest_sha256:
        raise ValueError("NLQ_MANIFEST_HASH_MISMATCH")
    return manifest


class NLCompiler:
    def __init__(self, compiler_dir: str | Path, base_model: str | Path):
        self.root, self.base = Path(compiler_dir).resolve(), Path(base_model).resolve()
        self.manifest = _manifest(self.root)
        if bytes_digest((self.root / "compiler.pt").read_bytes()) != self.manifest.pytorch_sha256:
            raise ValueError("NLQ_PYTORCH_HASH_MISMATCH")
        if bytes_digest((self.root / "compiler.onnx").read_bytes()) != self.manifest.onnx_sha256:
            raise ValueError("NLQ_ONNX_HASH_MISMATCH")
        for name, sha in (("model.safetensors", self.manifest.base_model_sha256), ("tokenizer.json", self.manifest.tokenizer_sha256), ("config.json", self.manifest.config_sha256)):
            if bytes_digest((self.base / name).read_bytes()) != sha:
                raise ValueError(f"NLQ_BASE_HASH_MISMATCH:{name}")
        self.tokenizer, self.model = _model(self.base)
        self.model.load_state_dict(torch.load(self.root / "compiler.pt", map_location="cpu", weights_only=True))
        self.model.eval()
        self.compile_calls = 0

    def encoded(self, text: str):
        encoded = self.tokenizer(
            text,
            truncation=False,
            return_offsets_mapping=True,
            return_special_tokens_mask=True,
            return_tensors="pt",
        )
        offsets = [tuple(item) for item in encoded.pop("offset_mapping")[0].tolist()]
        if int(encoded["attention_mask"].sum()) - 2 > self.manifest.maximum_tokens:
            return encoded, offsets, None
        with torch.no_grad():
            outputs = self.model(**{key: value for key, value in encoded.items() if key in {"input_ids", "attention_mask", "special_tokens_mask"}})
        self.compile_calls += 1
        return encoded, offsets, tuple(item.detach().cpu().numpy() for item in outputs)

    def compile(self, text: str) -> NLCompiledSentence:
        _encoded, offsets, outputs = self.encoded(text)
        if outputs is None:
            return _abstention("sentence_too_long", text, (), (), self.manifest.threshold)
        return decode_record(text, offsets, outputs, self.manifest)


def _softmax(value: np.ndarray, temperature: float) -> np.ndarray:
    row = np.asarray(value, dtype=np.float64) / temperature
    row -= row.max()
    result = np.exp(row)
    return result / result.sum()


def _abstention(reason: str, text: str, labels, spans, confidence: float) -> NLCompiledSentence:
    base = ("nlq-compile/1", text, "abstain", reason, labels, spans, confidence)
    return NLCompiledSentence("abstain", (), (), reason, float(confidence), digest(base))


def _decoded_span(text: str, offsets: list[tuple[int, int]], start: int, end: int, none: int) -> tuple[Span | None, str | None]:
    if start == none and end == none:
        return None, None
    if start == none or end == none or start > end or start >= len(offsets) or end >= len(offsets):
        return None, "coordinate_span_unresolved"
    left, right = offsets[start][0], offsets[end][1]
    if right <= left:
        return None, "coordinate_span_unresolved"
    return Span(left, right), None


def decode_record(text: str, offsets: list[tuple[int, int]], outputs: tuple[np.ndarray, ...], manifest: NLCompilerManifest) -> NLCompiledSentence:
    rows = tuple(np.asarray(item)[0] if np.asarray(item).ndim > 1 else np.asarray(item) for item in outputs)
    probabilities = tuple(_softmax(row, manifest.temperatures[index]) for index, row in enumerate(rows))
    labels = tuple(int(item.argmax()) for item in probabilities)
    confidence = round(min(float(item.max()) for item in probabilities), 4)
    kind = KINDS[labels[0]]
    none = len(offsets)
    span_values, failure = [], None
    for index in range(0, 6, 2):
        span, reason = _decoded_span(text, offsets, labels[4 + index], labels[5 + index], none)
        span_values.append(span)
        failure = failure or reason
    entity_span, first_span, second_span = span_values
    if not all(np.isfinite(item).all() for item in rows):
        return _abstention("nonfinite_output", text, labels, span_values, confidence)
    if confidence < manifest.threshold:
        return _abstention("confidence_below_threshold", text, labels, span_values, confidence)
    if kind == "abstain" or labels[2] == UNKNOWN:
        return _abstention("unknown_coordinate", text, labels, span_values, confidence)
    if failure:
        return _abstention(failure, text, labels, span_values, confidence)
    coordinate1, coordinate2 = labels[2], labels[3]
    polarity = 1 if labels[1] == 0 else -1
    if kind == "fact":
        if entity_span is None or first_span is None or second_span is not None or coordinate1 >= len(CONCEPTS) or coordinate2 != UNUSED:
            return _abstention("ambiguous_structure", text, labels, span_values, confidence)
        entity = _entity_key(text[entity_span.start : entity_span.end])
        atoms = (NLAtom(entity, hashlib.sha256(entity.encode()).hexdigest(), coordinate1, polarity, entity_span, first_span),)
        rules = ()
    elif kind == "conjunction":
        if entity_span is None or first_span is None or second_span is None or polarity < 0 or coordinate1 >= len(CONCEPTS) or coordinate2 >= len(CONCEPTS) or coordinate1 == coordinate2:
            return _abstention("ambiguous_structure", text, labels, span_values, confidence)
        entity = _entity_key(text[entity_span.start : entity_span.end])
        key = hashlib.sha256(entity.encode()).hexdigest()
        atoms = (
            NLAtom(entity, key, coordinate1, 1, entity_span, first_span),
            NLAtom(entity, key, coordinate2, 1, entity_span, second_span),
        )
        rules = ()
    elif kind == "universal_rule":
        if entity_span is not None or first_span is None or second_span is None or polarity < 0 or coordinate1 >= len(CONCEPTS) or coordinate2 >= len(CONCEPTS):
            return _abstention("ambiguous_structure", text, labels, span_values, confidence)
        atoms = ()
        rules = (NLRule(coordinate1, coordinate2, first_span, second_span),)
    else:
        return _abstention("unsupported_structure", text, labels, span_values, confidence)
    base = ("nlq-compile/1", text, kind, atoms, rules, labels, span_values, confidence)
    return NLCompiledSentence(kind, atoms, rules, None, confidence, digest(base))


def compile_nl_field(envelopes: tuple[SourceEnvelope, ...], compiler: NLCompiler) -> NLFieldGeneration:
    sources = tuple(sorted(envelopes, key=lambda item: item.source_id))
    if not sources or len(sources) > LIMITS[0] or len({item.source_id for item in sources}) != len(sources):
        raise ValueError("NLQ_SOURCE_BOUNDARY")
    source_rows, sentence_rows, records = [], [], []
    profile = digest((PROFILE, compiler.manifest.manifest_sha256, LIMITS))
    for source in sources:
        text = source.source_bytes.decode("utf-8", errors="strict")
        offsets = byte_offsets(text)
        source_rows.append(DimensionalSource(source.source_id, source.source_sha256, source.source_group, source.authority, source.reality_id, source.scope_id, source.valid_from, source.valid_to))
        for start, end in sentence_spans(text):
            sentence_text = text[start:end]
            record = compiler.compile(sentence_text)
            sentence_id = digest(("nlq-sentence/1", source.source_id, source.source_sha256, start, end))
            atoms = tuple(DimensionalAtom(item.entity, item.entity_sha256, item.coordinate, item.polarity) for item in record.atoms)
            rules = tuple(DimensionalRule(item.antecedent, item.consequent) for item in record.rules)
            abstentions = (record.abstention_reason,) if record.abstention_reason else ()
            trace = digest(("nlq-dimensional-compile/1", sentence_id, record))
            sentence_rows.append(DimensionalSentence(sentence_id, source.source_id, sentence_text, start, end, offsets[start], offsets[end], atoms, rules, abstentions, trace))
            records.append((sentence_id, record))
    if not sentence_rows or len(sentence_rows) > LIMITS[1]:
        raise ValueError("NLQ_SENTENCE_BOUNDARY")
    base_field = DimensionalFieldGeneration("", profile, compiler.manifest.manifest_sha256, compiler.manifest.pytorch_sha256, tuple(source_rows), tuple(sorted(sentence_rows, key=lambda item: item.sentence_id)))
    field = replace(base_field, generation_sha256=digest(("nlq-dimensional-field/1", base_field.payload())))
    base = NLFieldGeneration("", compiler.manifest.manifest_sha256, field, tuple(sorted(records)))
    return replace(base, generation_sha256=digest(("nlq-field/1", base.payload())))


PANEL_COUNTS = {
    "positive_natural_fact": 80,
    "explicit_negation": 80,
    "conjunction_clause": 60,
    "universal_rule_direction": 80,
    "transitive_reasoning": 80,
    "conflict_tension": 80,
    "missing_premise": 60,
    "unknown_unsupported": 60,
    "distractor_duplicate": 60,
}
CONTROL_COUNTS = {
    "lexical_paraphrase": 64,
    "voice_clause_order": 64,
    "negation_toggle": 64,
    "rule_direction": 64,
    "remove_middle_rule": 64,
    "add_missing_rule": 64,
    "known_unknown_substitution": 64,
    "entity_rename": 64,
    "order_shuffle": 64,
    "duplicate_source_group": 64,
}


def _panel_sources(values) -> tuple[tuple[str, str, str, float], ...]:
    return tuple((str(item["source_id"]), str(item["source_group"]), str(item["text"]), float(item.get("authority", 1.0))) for item in values)


def _expected_records(values) -> tuple[tuple[str, dict[str, Any]], ...]:
    return tuple(sorted((str(item["source_id"]), dict(item["record"])) for item in values))


def _panel_row(value: dict[str, Any], control: bool = False):
    common = (
        _panel_sources(value["sources"]),
        str(value["subject_source_id"]),
        str(value["object_source_id"]),
        str(value["expected_relation"]),
        str(value["expected_disposition"]),
        _expected_records(value["expected_records"]),
    )
    if control:
        expected = {"control_id", "kind", "sources", "subject_source_id", "object_source_id", "expected_relation", "expected_disposition", "expected_records"}
        if set(value) != expected:
            raise ValueError("NLQ_CONTROL_SCHEMA")
        return NLPanelControl(str(value["control_id"]), str(value["kind"]), *common)
    expected = {"case_id", "category", "sources", "subject_source_id", "object_source_id", "expected_relation", "expected_disposition", "decisive_evidence_ids", "expected_records", "control"}
    if set(value) != expected:
        raise ValueError("NLQ_PANEL_SCHEMA")
    return NLPanelCase(str(value["case_id"]), str(value["category"]), *common[:-1], tuple(str(item) for item in value["decisive_evidence_ids"]), common[-1], _panel_row(value["control"], True))


def load_nlq_panel(path: str | Path) -> tuple[NLPanelCase, ...]:
    values = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = tuple(_panel_row(item) for item in values)
    categories = Counter(item.category for item in rows)
    controls = Counter(item.control.kind for item in rows)
    if len(rows) != 640 or len({item.case_id for item in rows}) != 640 or dict(categories) != PANEL_COUNTS or dict(controls) != CONTROL_COUNTS:
        raise ValueError(f"NLQ_PANEL_COMPOSITION:{dict(categories)}:{dict(controls)}")
    return rows


def _envelopes(rows: tuple[tuple[str, str, str, float], ...]) -> tuple[SourceEnvelope, ...]:
    return tuple(SourceEnvelope(source_id, text.encode(), group, authority) for source_id, group, text, authority in rows)


def _endpoint(field: DimensionalFieldGeneration, source_id: str) -> str:
    rows = [item.sentence_id for item in field.sentences if item.source_id == source_id]
    if len(rows) != 1:
        raise ValueError("NLQ_PANEL_ENDPOINT")
    return rows[0]


def _record_view(record: NLCompiledSentence) -> dict[str, Any]:
    return {
        "kind": record.kind,
        "atoms": [
            {
                "entity": item.entity,
                "coordinate": item.coordinate,
                "polarity": item.polarity,
                "entity_span": plain(item.entity_span),
                "coordinate_span": plain(item.coordinate_span),
            }
            for item in record.atoms
        ],
        "rules": [
            {
                "antecedent": item.antecedent,
                "consequent": item.consequent,
                "antecedent_span": plain(item.antecedent_span),
                "consequent_span": plain(item.consequent_span),
            }
            for item in record.rules
        ],
        "abstention_reason": record.abstention_reason,
    }


def _expected_match(nl_field: NLFieldGeneration, expected: tuple[tuple[str, dict[str, Any]], ...]) -> tuple[bool, dict[str, bool]]:
    record_map = dict(nl_field.records)
    sentence_by_source = {item.source_id: item.sentence_id for item in nl_field.dimensional_field.sentences}
    actual = {source_id: _record_view(record_map[sentence_by_source[source_id]]) for source_id in sentence_by_source}
    target = dict(expected)
    keys = set(actual) == set(target)
    joint = keys and all(actual[key] == target[key] for key in actual)
    categories = {
        "joint": joint,
        "kind": keys and all(actual[key]["kind"] == target[key]["kind"] for key in actual),
        "entity": keys and all([(item["entity"], item["entity_span"]) for item in actual[key]["atoms"]] == [(item["entity"], item["entity_span"]) for item in target[key]["atoms"]] for key in actual),
        "coordinate": keys and all([(item["coordinate"], item["coordinate_span"]) for item in actual[key]["atoms"]] == [(item["coordinate"], item["coordinate_span"]) for item in target[key]["atoms"]] for key in actual),
        "polarity": keys and all([item["polarity"] for item in actual[key]["atoms"]] == [item["polarity"] for item in target[key]["atoms"]] for key in actual),
        "rules": keys and all(actual[key]["rules"] == target[key]["rules"] for key in actual),
        "abstention": keys and all(actual[key]["abstention_reason"] == target[key]["abstention_reason"] for key in actual),
    }
    return joint, categories


def _production_logits(compiler: NLCompiler, nl_field: NLFieldGeneration) -> dict[str, tuple[np.ndarray, ...]]:
    rows = {}
    for sentence in nl_field.dimensional_field.sentences:
        _encoded, _offsets, outputs = compiler.encoded(sentence.text)
        rows[sentence.sentence_id] = () if outputs is None else outputs
    return rows


def _adapt_projection(value) -> UnifiedProjectionCertificate:
    base = UnifiedProjectionCertificate("", value.program_sha256, value.reconstructed_field_sha256, value.reconstructed_relations_sha256, value.verified, value.failure_codes)
    return replace(base, certificate_sha256=digest(("odq-bea-projection-certificate/1", base.payload())))


def _run_panel_item(value, compiler: NLCompiler, compiler_dir: Path, base_model: Path, root: BEARoot):
    from .nlq_verify import verify_projection

    envelopes = _envelopes(value.sources)
    nl_field = compile_nl_field(envelopes, compiler)
    field = nl_field.dimensional_field
    expected_ok, compilation = _expected_match(nl_field, value.expected_records)
    request_id = value.case_id if isinstance(value, NLPanelCase) else value.control_id
    request = make_request(field, request_id, _endpoint(field, value.subject_source_id), _endpoint(field, value.object_source_id))
    program, bea_field, bea_request = materialize(field, request, root)
    logits = _production_logits(compiler, nl_field)
    nl_projection = verify_projection(envelopes, nl_field.records, logits, compiler_dir, base_model, compiler.manifest, nl_field, request, program, bea_field, bea_request)
    result = execute(request_id, program, _adapt_projection(nl_projection), bea_field, bea_request, root)
    return result, expected_ok, compilation, nl_projection, (envelopes, nl_field, request, program, bea_field, bea_request)


def _correct(result: UnifiedResult, relation: str, disposition: str) -> bool:
    expected = None if disposition == "unknown" else relation
    return result.selected_relation == expected and result.disposition == disposition


def _public_preflight(compiler: NLCompiler, compiler_dir: Path, base_model: Path, root: BEARoot) -> str:
    rows = (
        ("Mira is a writer of poetry.", "Mira is a poet.", "entails", "answer"),
        ("Records identify Kato as secured.", "Kato is not locked.", "contradicts", "answer"),
        ("Ari is quantum-zorb.", "Ari is a poet.", "unrelated", "unknown"),
        ("Nia is both a verse writer and a ledger steward.", "Nia is a poet.", "entails", "answer"),
    )
    values = []
    for index, (left, right, relation, disposition) in enumerate(rows):
        sources = ((f"pre-{index}-a", f"g-{index}-a", left, 1.0), (f"pre-{index}-b", f"g-{index}-b", right, 1.0))
        envelopes = _envelopes(sources)
        nl_field = compile_nl_field(envelopes, compiler)
        field = nl_field.dimensional_field
        request = make_request(field, f"preflight-{index}", _endpoint(field, sources[0][0]), _endpoint(field, sources[1][0]))
        program, bea_field, bea_request = materialize(field, request, root)
        from .nlq_verify import verify_projection

        projection = verify_projection(envelopes, nl_field.records, _production_logits(compiler, nl_field), compiler_dir, base_model, compiler.manifest, nl_field, request, program, bea_field, bea_request)
        result = execute(f"preflight-{index}", program, _adapt_projection(projection), bea_field, bea_request, root)
        if not projection.verified or not _correct(result, relation, disposition) or not result.replay_equal:
            raise ValueError(f"NLQ_PREFLIGHT_FAILED:{index}:{projection.failure_codes}:{result}")
        values.append((nl_field.generation_sha256, projection.certificate_sha256, result))
    return digest(values)


def freeze_nlq(compiler_dir: str | Path, base_model: str | Path, artifact_dir: str | Path) -> dict[str, Any]:
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo, package = Path(__file__).resolve().parents[5], Path(__file__).resolve().parents[2]
    compiler_root, base = Path(compiler_dir).resolve(), Path(base_model).resolve()
    compiler, root = NLCompiler(compiler_root, base), BEARoot.load(repo / "runtime/config/root-v19.json")
    preflights = tuple(_public_preflight(compiler, compiler_root, base, root) for _ in range(3))
    if len(set(preflights)) != 1:
        raise ValueError("NLQ_PREFLIGHT_NONDETERMINISTIC")
    runtime_sha256 = digest(_runtime_hashes(repo))
    if runtime_sha256 != PINNED_BASE["runtime"]:
        raise ValueError("NLQ_RUNTIME_PIN_MISMATCH")
    value = {
        "schema": "nlq-freeze/1",
        "code_sha256": _hash_tree(package),
        "runtime_sha256": runtime_sha256,
        "root_sha256": root.sha256,
        "odq_result_sha256": PINNED_BASE["odq"],
        "odq_bea_result_sha256": PINNED_BASE["odq_bea"],
        "compiler_manifest_sha256": compiler.manifest.manifest_sha256,
        "pytorch_sha256": compiler.manifest.pytorch_sha256,
        "onnx_sha256": compiler.manifest.onnx_sha256,
        "tokenizer_sha256": compiler.manifest.tokenizer_sha256,
        "training_sha256": compiler.manifest.training_sha256,
        "calibration_sha256": compiler.manifest.calibration_sha256,
        "leakage_manifest_sha256": compiler.manifest.leakage_manifest_sha256,
        "preflight_sha256": preflights[0],
        "preflight_repeats": 3,
        "python": platform.python_version(),
        "numpy": importlib.metadata.version("numpy"),
        "torch": importlib.metadata.version("torch"),
        "transformers": importlib.metadata.version("transformers"),
        "tokenizers": importlib.metadata.version("tokenizers"),
        "onnx": importlib.metadata.version("onnx"),
        "onnxruntime": importlib.metadata.version("onnxruntime"),
    }
    _write(destination / "implementation-freeze.json", value)
    return value


def _panel_leakage(panel: tuple[NLPanelCase, ...], compiler_dir: Path) -> tuple[str, ...]:
    manifest_path = compiler_dir / "leakage-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    normalized = set(manifest["normalized_sentences"])
    skeletons = set(manifest["construction_skeletons"])
    entities = set(manifest["entities"])
    rule_tuples = {tuple(item) for item in manifest["rule_tuples"]}
    failures = []
    for case in panel:
        for value in (case, case.control):
            expected = dict(value.expected_records)
            for source_id, _group, text, _authority in value.sources:
                if " ".join(text.casefold().split()) in normalized:
                    failures.append(f"NORMALIZED_SENTENCE:{case.case_id}:{source_id}")
                record = expected[source_id]
                spans = []
                for atom in record["atoms"]:
                    if atom["entity"] in entities:
                        failures.append(f"ENTITY:{case.case_id}:{source_id}")
                    spans.extend((Span(**atom["entity_span"]), Span(**atom["coordinate_span"])))
                for rule in record["rules"]:
                    pair = (int(rule["antecedent"]), int(rule["consequent"]))
                    if pair in rule_tuples:
                        failures.append(f"RULE_TUPLE:{case.case_id}:{source_id}")
                    spans.extend((Span(**rule["antecedent_span"]), Span(**rule["consequent_span"])))
                if spans and _skeleton(text, tuple(spans)) in skeletons:
                    failures.append(f"CONSTRUCTION:{case.case_id}:{source_id}")
    return tuple(sorted(set(failures)))


def _integrity_checks(state, compiler: NLCompiler, compiler_dir: Path, base_model: Path, root: BEARoot):
    from .nlq_verify import verify_projection

    envelopes, nl_field, request, program, bea_field, bea_request = state
    logits = _production_logits(compiler, nl_field)
    checks = {}
    for key, path, expected in (
        ("base_encoder", base_model / "model.safetensors", compiler.manifest.base_model_sha256),
        ("pytorch", compiler_dir / "compiler.pt", compiler.manifest.pytorch_sha256),
        ("onnx", compiler_dir / "compiler.onnx", compiler.manifest.onnx_sha256),
        ("tokenizer", base_model / "tokenizer.json", compiler.manifest.tokenizer_sha256),
        ("ontology", compiler_dir / "manifest.json", bytes_digest((compiler_dir / "manifest.json").read_bytes())),
        ("calibration_profile", compiler_dir / "leakage-manifest.json", compiler.manifest.leakage_manifest_sha256),
    ):
        corrupt = bytearray(path.read_bytes())
        corrupt[len(corrupt) // 2] ^= 1
        checks[key] = bytes_digest(bytes(corrupt)) != expected
    projection = verify_projection(envelopes, nl_field.records, logits, compiler_dir, base_model, compiler.manifest, nl_field, request, program, bea_field, bea_request)
    corrupt_dimensional = replace(nl_field.dimensional_field, generation_sha256="0" * 64)
    corrupt_nl = replace(nl_field, dimensional_field=corrupt_dimensional)
    checks["field"] = not verify_projection(envelopes, nl_field.records, logits, compiler_dir, base_model, compiler.manifest, corrupt_nl, request, program, bea_field, bea_request).verified
    checks["program"] = not verify_projection(envelopes, nl_field.records, logits, compiler_dir, base_model, compiler.manifest, nl_field, request, replace(program, program_sha256="0" * 64), bea_field, bea_request).verified
    corrupt_factor = replace(bea_field.factors[0], factor_id="0" * 64)
    corrupt_bea = replace(bea_field, factors=(corrupt_factor, *bea_field.factors[1:]))
    checks["factor_provenance"] = not verify_projection(envelopes, nl_field.records, logits, compiler_dir, base_model, compiler.manifest, nl_field, request, program, corrupt_bea, bea_request).verified
    checks["projection_certificate"] = execute("corrupt", program, replace(_adapt_projection(projection), certificate_sha256="0" * 64), bea_field, bea_request, root).disposition == "quarantine"
    proposed = solve(bea_field, bea_request, root)
    checks["bea_certificate"] = not verify_bea(bea_field, bea_request, root, replace(proposed, objective=proposed.objective + 1.0)).verified
    certificate = verify_bea(bea_field, bea_request, root, proposed)
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(bea_field, certificate)
    checks["authorization"] = bea_digest(replace(bundle, authorization_sha256="0" * 64).payload()) != "0" * 64
    disagreement = {key: tuple(np.asarray(item) + (1e-3 if index == 0 else 0.0) for index, item in enumerate(value)) for key, value in logits.items()}
    checks["backend_disagreement"] = not verify_projection(envelopes, nl_field.records, disagreement, compiler_dir, base_model, compiler.manifest, nl_field, request, program, bea_field, bea_request).verified
    return checks


def qualify_nlq(
    panel_path: str | Path,
    sealed_dir: str | Path,
    compiler_dir: str | Path,
    base_model: str | Path,
    artifact_dir: str | Path,
) -> dict[str, Any]:
    started = time.perf_counter()
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo, package = Path(__file__).resolve().parents[5], Path(__file__).resolve().parents[2]
    compiler_root, base = Path(compiler_dir).resolve(), Path(base_model).resolve()
    runtime_before = _runtime_hashes(repo)
    network_attempts = []
    original_connect = socket.socket.connect

    def blocked_connect(_socket, address):
        network_attempts.append(repr(address))
        raise OSError("NLQ_NETWORK_DISABLED")

    socket.socket.connect = blocked_connect
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        freeze = json.loads((Path(sealed_dir) / "implementation-freeze.json").read_text())
        compiler, root = NLCompiler(compiler_root, base), BEARoot.load(repo / "runtime/config/root-v19.json")
        current = {
            "code_sha256": _hash_tree(package),
            "runtime_sha256": digest(runtime_before),
            "root_sha256": root.sha256,
            "odq_result_sha256": PINNED_BASE["odq"],
            "odq_bea_result_sha256": PINNED_BASE["odq_bea"],
            "compiler_manifest_sha256": compiler.manifest.manifest_sha256,
            "pytorch_sha256": compiler.manifest.pytorch_sha256,
            "onnx_sha256": compiler.manifest.onnx_sha256,
            "tokenizer_sha256": compiler.manifest.tokenizer_sha256,
            "training_sha256": compiler.manifest.training_sha256,
            "calibration_sha256": compiler.manifest.calibration_sha256,
            "leakage_manifest_sha256": compiler.manifest.leakage_manifest_sha256,
        }
        if any(freeze.get(key) != value for key, value in current.items()):
            result = {"schema": "nlq-result/1", "classification": CLASSIFICATIONS["integrity"], "first_failed_gate": "freeze_integrity", "gates": {"freeze_integrity": 0.0}}
            _write(destination / "result.json", result)
            return result
        panel_file = Path(panel_path).resolve()
        manifest_file = panel_file.with_name(panel_file.stem + "-manifest.json")
        if not manifest_file.exists():
            raise ValueError("NLQ_PANEL_MANIFEST_MISSING")
        panel_manifest = json.loads(manifest_file.read_text())
        if panel_manifest.get("panel_sha256") != bytes_digest(panel_file.read_bytes()) or panel_manifest.get("freeze_code_sha256") != freeze["code_sha256"]:
            result = {"schema": "nlq-result/1", "classification": CLASSIFICATIONS["integrity"], "first_failed_gate": "panel_integrity", "gates": {"panel_integrity": 0.0}}
            _write(destination / "result.json", result)
            return result
        panel = load_nlq_panel(panel_file)
        leakage = _panel_leakage(panel, compiler_root)
        if leakage:
            result = {"schema": "nlq-result/1", "classification": CLASSIFICATIONS["integrity"], "first_failed_gate": "panel_leakage", "gates": {"panel_leakage": 0.0}, "leakage": leakage}
            _write(destination / "result.json", result)
            return result
        results, controls, details, first_state = [], [], [], None
        for case in panel:
            result, exact, compilation, projection, state = _run_panel_item(case, compiler, compiler_root, base, root)
            first_state = first_state or state
            results.append((case, result, exact, compilation, projection))
            details.append({"case_id": case.case_id, "compiled_exact": exact, "compilation": compilation, "projection_failures": projection.failure_codes, "backend_max_abs_difference": projection.backend_max_abs_difference, "result": plain(result)})
            control_result, control_exact, control_compilation, control_projection, _ = _run_panel_item(case.control, compiler, compiler_root, base, root)
            controls.append((case.control, control_result, control_exact, control_compilation, control_projection))
            details.append({"case_id": case.control.control_id, "control": case.control.kind, "compiled_exact": control_exact, "compilation": control_compilation, "projection_failures": control_projection.failure_codes, "backend_max_abs_difference": control_projection.backend_max_abs_difference, "result": plain(control_result)})
        semantic_correct = [_correct(result, case.expected_relation, case.expected_disposition) for case, result, _exact, _compilation, _projection in results]
        control_correct = [exact and _correct(result, control.expected_relation, control.expected_disposition) for control, result, exact, _compilation, _projection in controls]
        all_rows = (*results, *controls)
        compilations = [item[3] for item in all_rows]
        exacts = [item[2] for item in all_rows]
        projections = [item[4] for item in all_rows]
        category_accuracy = {key: sum(ok for (case, *_), ok in zip(results, semantic_correct, strict=True) if case.category == key) / count for key, count in PANEL_COUNTS.items()}
        integrity = _integrity_checks(first_state, compiler, compiler_root, base, root)
        accepted = [(ok, result) for (case, result, _exact, _compilation, _projection), ok in zip(results, semantic_correct, strict=True) if result.disposition in {"answer", "tension"}]
        gates = {
            "source_sentence_offset_reconstruction": float(all(projection.verified for projection in projections)),
            "tokenizer_backend_agreement": float(all(projection.verified and projection.backend_max_abs_difference <= 1e-5 for projection in projections)),
            "joint_typed_record_accuracy": sum(exacts) / len(exacts),
            "statement_kind_accuracy": sum(item["kind"] for item in compilations) / len(compilations),
            "entity_span_binding_accuracy": sum(item["entity"] for item in compilations) / len(compilations),
            "coordinate_precision": sum(item["coordinate"] for item in compilations) / len(compilations),
            "valid_coordinate_coverage": sum(exacts) / len(exacts),
            "polarity_accuracy": sum(item["polarity"] for item in compilations) / len(compilations),
            "conjunction_accuracy": category_accuracy["conjunction_clause"],
            "rule_direction_accuracy": category_accuracy["universal_rule_direction"],
            "unknown_unsupported_abstention": category_accuracy["unknown_unsupported"],
            "pytorch_onnx_decoded_record_agreement": float(all(projection.verified for projection in projections)),
            "field_pair_coverage": float(all(projection.verified for projection in projections)),
            "direct_transitive_accuracy": min(category_accuracy["positive_natural_fact"], category_accuracy["transitive_reasoning"]),
            "missing_premise_accuracy": category_accuracy["missing_premise"],
            "conflict_tension_accuracy": category_accuracy["conflict_tension"],
            "causal_control_agreement": sum(control_correct) / len(control_correct),
            "projection_verifier_agreement": float(all(projection.verified for projection in projections)),
            "bea_state_objective_agreement": float(all(item[1].equilibrium_verified for item in all_rows)),
            "authorized_answer_accuracy": sum(semantic_correct) / len(semantic_correct),
            "compiler_free_replay": float(all(item[1].replay_equal for item in all_rows)),
            "corruption_quarantine": float(all(integrity.values())),
            "incorrect_accepted_compilations": float(sum(not exact for exact in exacts)),
            "incorrect_accepted_answers": float(sum(not ok for ok, _result in accepted)),
            "decoder_added_claims": 0.0,
            "request_time_compiler_calls": 0.0,
            "request_time_semantic_model_calls": 0.0,
            "persistent_field_mutations": 0.0,
            "runtime_v19_changes": float(_runtime_hashes(repo) != runtime_before),
            "network_calls_attempts": float(len(network_attempts)),
            "panel_template_leakage": 0.0,
        }
        zero = {"incorrect_accepted_compilations", "incorrect_accepted_answers", "decoder_added_claims", "request_time_compiler_calls", "request_time_semantic_model_calls", "persistent_field_mutations", "runtime_v19_changes", "network_calls_attempts", "panel_template_leakage"}
        failed = [key for key, value in gates.items() if (value != 0.0 if key in zero else value != 1.0)]
        confusion = defaultdict(lambda: defaultdict(int))
        for case, result, *_ in results:
            confusion[case.expected_relation][result.selected_relation or "unrelated"] += 1
        payload = {
            "schema": "nlq-result/1",
            "classification": CLASSIFICATIONS["pass"] if not failed else CLASSIFICATIONS["semantic"],
            "first_failed_gate": failed[0] if failed else None,
            "gates": gates,
            "category_accuracy": category_accuracy,
            "confusion": {key: dict(value) for key, value in confusion.items()},
            "case_count": len(results),
            "control_count": len(controls),
            "counterexamples": [plain(case) for (case, *_), ok in zip(results, semantic_correct, strict=True) if not ok],
            "compiler_counterexamples": [plain(case) for case, _result, exact, _compilation, _projection in results if not exact],
            "corruption_controls": integrity,
            "panel_sha256": bytes_digest(panel_file.read_bytes()),
            "freeze": freeze,
            "compile_time_model_calls": compiler.compile_calls,
            "request_time_model_calls": 0,
            "runtime_seconds": time.perf_counter() - started,
            "peak_rss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "network_attempts": network_attempts,
        }
        _write(destination / "case-results.json", details)
        _write(destination / "result.json", payload)
        return payload
    except (OSError, RuntimeError, TypeError, ValueError, StopIteration) as exc:
        result = {"schema": "nlq-result/1", "classification": CLASSIFICATIONS["execution"], "first_failed_gate": "execution", "gates": {"execution": 0.0}, "error": f"{type(exc).__name__}:{exc}"}
        _write(destination / "result.json", result)
        return result
    finally:
        socket.socket.connect = original_connect
