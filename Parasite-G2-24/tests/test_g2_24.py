from __future__ import annotations

import hashlib
from pathlib import Path

from parasite_g2_24.core import (
    Compilation,
    Document,
    Geometry,
    SentenceCompiler,
    VectorRetriever,
    materialize,
    sentences,
)
from parasite_g2_24.store import FieldStore


class FakeMiniLM:
    parameter_count = 22_713_216
    trainable_parameters = 0
    def encode(self, rows, batch_size=64):
        return tuple(Geometry(row.sentence_id, (float(index + 1), 1.0), hashlib.sha256(str(index).encode()).hexdigest(), True) for index, row in enumerate(rows)), 1


def source(text: str) -> Document:
    return Document("source", "doc", "tenant", "reality", "scope", text.encode())


def test_exact_utf8_and_no_dependency_metadata() -> None:
    document = source('Dr. Rao measured 3.14 units. “Café is ready!”')
    rows = sentences(document)
    assert [row.exact_text for row in rows] == ["Dr. Rao measured 3.14 units.", '“Café is ready!”']
    assert all(document.exact_bytes[row.byte_start:row.byte_end].decode() == row.exact_text for row in rows)
    assert not hasattr(Compilation, "dependencies")


def test_one_zero_port_mumbrane_per_sentence() -> None:
    document = source("Alpha is stable. Beta is ready.")
    compilation, _ = SentenceCompiler(Path.cwd(), FakeMiniLM()).compile_many((document,))
    nodes, fieldir, _archive, program = materialize(document, compilation[0])
    assert len(nodes) == len(fieldir.atoms) == len(program.units) == 2
    assert not program.ports


def test_vector_retrieval_expands_adjacency() -> None:
    document = source("First statement. Second statement. Third statement.")
    rows = sentences(document)
    geometry = tuple(Geometry(row.sentence_id, (float(index), 1.0), str(index), True) for index, row in enumerate(rows))
    query = (Geometry("query", geometry[1].vector, "q", True),)
    result = VectorRetriever(rows, geometry).retrieve(query)
    assert rows[1].sentence_id in result[0]
    assert rows[0].sentence_id in result[0] and rows[2].sentence_id in result[0]


def test_interrupted_commit_keeps_previous_generation(tmp_path: Path) -> None:
    compiler = SentenceCompiler(Path.cwd(), FakeMiniLM())
    first, second = source("First record."), source("Second record.")
    first_compilation, _ = compiler.compile_many((first,))
    second_compilation, _ = compiler.compile_many((second,))
    store = FieldStore(tmp_path)
    store.commit(first, first_compilation[0])
    previous = store.active()["generation_hash"]
    store.commit(second, second_compilation[0], interrupt=True)
    assert store.active()["generation_hash"] == previous


def test_identical_bytes_remain_distinct_occurrences(tmp_path: Path) -> None:
    compiler = SentenceCompiler(Path.cwd(), FakeMiniLM())
    left = Document("left", "left", "tenant", "reality", "scope", b"Same text.")
    right = Document("right", "right", "tenant", "reality", "scope", b"Same text.")
    compiled, _ = compiler.compile_many((left, right))
    store = FieldStore(tmp_path)
    store.commit(left, compiled[0])
    store.commit(right, compiled[1])
    assert len(store.active()["documents"]) == 2
