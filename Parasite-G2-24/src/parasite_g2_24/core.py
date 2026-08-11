from __future__ import annotations

import hashlib
import math
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from parasite.integrity import mumbrane_from_g1, verify_representation_agreement

from ltm.adapters import from_g1
from ltm_r2.codec import make_program
from ltm_r2.schemas import MumbraneVectorBundle
from topology_g1.schemas import NodeKind, Provenance, TopologyNode, ValidityInterval

_ABBREVIATIONS = {"mr.", "mrs.", "ms.", "dr.", "prof.", "e.g.", "i.e.", "etc.", "fig.", "no.", "vs."}
_CLOSERS = "\"'”’)]}"
_TOKEN = re.compile(r"[\w'-]+", re.UNICODE)


def digest(value: object) -> str:
    return hashlib.sha256(repr(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class Document:
    source_id: str
    document_id: str
    tenant_id: str
    reality_id: str
    scope_key: str
    exact_bytes: bytes
    valid_from: int | None = None
    valid_to: int | None = None

    @property
    def text(self) -> str:
        return self.exact_bytes.decode("utf-8", errors="strict")

    @property
    def source_hash(self) -> str:
        return hashlib.sha256(self.exact_bytes).hexdigest()


@dataclass(frozen=True, slots=True)
class Sentence:
    sentence_id: str
    source_id: str
    document_id: str
    paragraph_index: int
    sentence_index: int
    byte_start: int
    byte_end: int
    character_start: int
    character_end: int
    exact_text: str


@dataclass(frozen=True, slots=True)
class Geometry:
    sentence_id: str
    vector: tuple[float, ...]
    vector_hash: str
    complete: bool


@dataclass(frozen=True, slots=True)
class Compilation:
    source_hash: str
    sentences: tuple[Sentence, ...]
    geometries: tuple[Geometry, ...]
    transaction_hash: str
    encoder_batches: int


def _byte_offsets(text: str) -> tuple[int, ...]:
    offsets = [0]
    for char in text:
        offsets.append(offsets[-1] + len(char.encode("utf-8")))
    return tuple(offsets)


def _boundary(text: str, index: int) -> bool:
    if text[index] not in ".!?":
        return False
    if text[index] == ".":
        if 0 < index < len(text) - 1 and text[index - 1].isdigit() and text[index + 1].isdigit():
            return False
        word = re.search(r"[A-Za-z.]+$", text[max(0, index - 16) : index + 1])
        if word and word.group(0).lower() in _ABBREVIATIONS:
            return False
    cursor = index + 1
    while cursor < len(text) and text[cursor] in _CLOSERS:
        cursor += 1
    return cursor == len(text) or text[cursor].isspace()


def sentences(document: Document) -> tuple[Sentence, ...]:
    """Deterministic UTF-8 sentence segmentation; source remains authoritative."""
    text = document.text
    offsets = _byte_offsets(text)
    rows: list[tuple[int, int, int]] = []
    paragraph = -1
    for match in re.finditer(r"\S(?:.*?\S)?(?=(?:\r?\n){2,}|\Z)", text, re.DOTALL):
        paragraph += 1
        start = match.start()
        end = match.end()
        for index in range(start, end):
            if _boundary(text, index):
                stop = index + 1
                while stop < end and text[stop] in _CLOSERS:
                    stop += 1
                left, right = start, stop
                while left < right and text[left].isspace(): left += 1
                while right > left and text[right - 1].isspace(): right -= 1
                if left < right: rows.append((paragraph, left, right))
                start = stop
        left, right = start, end
        while left < right and text[left].isspace(): left += 1
        while right > left and text[right - 1].isspace(): right -= 1
        if left < right: rows.append((paragraph, left, right))
    return tuple(Sentence(
        digest((document.source_hash, offsets[start], offsets[end])), document.source_id, document.document_id,
        paragraph, index, offsets[start], offsets[end], start, end, text[start:end]
    ) for index, (paragraph, start, end) in enumerate(rows))


class MiniLM:
    """Frozen one-pass-per-batch geometry producer."""
    def __init__(self, repository_root: Path) -> None:
        import torch

        from topology_g211.encoder import OnePassMiniLM, assert_model_hashes

        path = Path(os.environ.get("G224_MODEL_ROOT", repository_root / ".models" / "all-MiniLM-L6-v2"))
        if not (path / "model.safetensors").exists(): path = Path("/Users/rishi/work/ltm/.models/all-MiniLM-L6-v2")
        self.encoder = OnePassMiniLM(path)
        self.encoder.eval()
        for parameter in self.encoder.parameters(): parameter.requires_grad = False
        self.model_hashes = assert_model_hashes(path)
        self.parameter_count = sum(parameter.numel() for parameter in self.encoder.parameters())
        self.trainable_parameters = 0
        torch.set_num_threads(min(4, max(1, torch.get_num_threads())))

    def _count(self, text: str) -> int:
        return len(self.encoder.tokenizer(text, add_special_tokens=True, truncation=False)["input_ids"])

    def encode(self, values: tuple[Sentence, ...], batch_size: int = 64) -> tuple[tuple[Geometry, ...], int]:
        import torch
        eligible = [row for row in values if self._count(row.exact_text) <= 128]
        vectors: dict[str, tuple[float, ...]] = {}
        forwards = 0
        for start in range(0, len(eligible), batch_size):
            rows = eligible[start:start + batch_size]
            tokens = self.encoder.tokenizer([row.exact_text for row in rows], padding=True, truncation=False, return_offsets_mapping=True, return_tensors="pt")
            offsets = tokens.pop("offset_mapping")
            mask = tokens["attention_mask"]
            extra = {key: value for key, value in tokens.items() if key not in {"input_ids", "attention_mask"}}
            with torch.no_grad(): states = self.encoder(tokens["input_ids"], mask, **extra)
            forwards += 1
            for index, row in enumerate(rows):
                usable = mask[index].bool() & offsets[index].ne(0).any(dim=1)
                vector = tuple(float(value) for value in states[index][usable].mean(0))
                length = math.sqrt(sum(value * value for value in vector))
                vectors[row.sentence_id] = tuple(value / length for value in vector) if length else vector
        geometry = tuple(Geometry(row.sentence_id, vectors.get(row.sentence_id, ()), digest(vectors.get(row.sentence_id, ())), row.sentence_id in vectors) for row in values)
        return geometry, forwards


class SentenceCompiler:
    def __init__(self, root: Path, model: MiniLM | None = None) -> None:
        self.model = model or MiniLM(root)

    def compile_many(self, documents: tuple[Document, ...]) -> tuple[tuple[Compilation, ...], int]:
        prepared = tuple((document, sentences(document)) for document in documents)
        all_rows = tuple(row for _document, rows in prepared for row in rows)
        geometry, forwards = self.model.encode(all_rows)
        geometry_by_id = {row.sentence_id: row for row in geometry}
        return tuple(Compilation(document.source_hash, rows, tuple(geometry_by_id[row.sentence_id] for row in rows), digest((document.source_hash, rows, tuple(geometry_by_id[row.sentence_id] for row in rows))), 0) for document, rows in prepared), forwards


def materialize(document: Document, compilation: Compilation):
    validity = ValidityInterval(document.valid_from, document.valid_to)
    nodes = tuple(TopologyNode(row.sentence_id, 2, NodeKind.OBSERVATION, (("text", row.exact_text),), document.scope_key, validity, (Provenance(document.source_id, row.byte_start, row.byte_end, document.source_hash),)) for row in compilation.sentences)
    fieldir, archive = from_g1(nodes, ())
    base = mumbrane_from_g1(nodes, (), ((document.source_id, document.text),))
    verify_representation_agreement(nodes, (), base, fieldir, archive)
    geometry = {row.sentence_id: row for row in compilation.geometries}
    vectors, bundles, units = [], [], []
    for unit in base.units:
        row = geometry[unit.unit_id]
        bundle = None
        if row.complete:
            index = len(vectors); vectors.append(row.vector); bundle = len(bundles); bundles.append(MumbraneVectorBundle(index, None, None, None, None))
        units.append(replace(unit, vector_bundle_index=bundle))
    program = make_program(tuple(units), base.ports, base.coordinates, tuple(bundles), tuple(vectors), base.symbols, base.source_archive)
    if program.ports or len(program.units) != len(nodes): raise ValueError("G224_INVALID_SENTENCE_PROGRAM")
    return nodes, fieldir, archive, program


class VectorRetriever:
    """Exact blocked cosine retrieval; vectors are routing-only."""
    def __init__(self, sentence_rows: tuple[Sentence, ...], geometry: tuple[Geometry, ...]) -> None:
        import torch
        self.sentences = sentence_rows
        self.by_id = {row.sentence_id: row for row in sentence_rows}
        self.vector = {row.sentence_id: row.vector for row in geometry if row.complete}
        self.ids = tuple(sorted(self.vector))
        self.matrix = torch.tensor([self.vector[key] for key in self.ids], dtype=torch.float32) if self.ids else torch.empty((0, 0))

    def retrieve(self, queries: tuple[Geometry, ...], *, anchors: int = 8, limit: int = 16) -> tuple[tuple[str, ...], ...]:
        import torch
        if not self.ids: return tuple(() for _ in queries)
        query_matrix = torch.tensor([row.vector for row in queries], dtype=torch.float32)
        scores = query_matrix @ self.matrix.T
        positions = torch.topk(scores, min(anchors, len(self.ids)), dim=1, sorted=True).indices.tolist()
        ordered_by_document: dict[str, list[Sentence]] = {}
        for sentence in self.sentences:
            ordered_by_document.setdefault(sentence.document_id, []).append(sentence)
        for rows in ordered_by_document.values():
            rows.sort(key=lambda row: row.sentence_index)
        position_by_id = {
            row.sentence_id: (row.document_id, index)
            for document_id, rows in ordered_by_document.items()
            for index, row in enumerate(rows)
        }
        results = []
        for row in positions:
            selected: list[str] = []
            for position in row:
                anchor = self.ids[position]
                document_id, index = position_by_id[anchor]
                document_rows = ordered_by_document[document_id]
                for candidate in (anchor, document_rows[index - 1].sentence_id if index else None, document_rows[index + 1].sentence_id if index + 1 < len(document_rows) else None):
                    if candidate and candidate not in selected and len(selected) < limit: selected.append(candidate)
            results.append(tuple(selected))
        return tuple(results)
