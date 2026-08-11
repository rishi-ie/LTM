from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from parasite_g2_23.attention import shuffled_geometries
from parasite_g2_23.compiler import SentenceCompiler
from parasite_g2_23.contracts import SentenceGeometry, SourceDocument
from parasite_g2_23.dependency import classify_dependency
from parasite_g2_23.mumbrane import materialize
from parasite_g2_23.segment import compile_occurrences
from parasite_g2_23.store import SentenceFieldStore


class FakeAttention:
    parameter_count = 22_713_216
    trainable_parameters = 0

    def encode(self, sentences, batch_size=64):
        rows = tuple(
            SentenceGeometry(row.sentence_id, "fake", (float(index + 1), 1.0), hashlib.sha256(str(index).encode()).hexdigest(), len(row.exact_text) < 200)
            for index, row in enumerate(sentences)
        )
        return rows, (len(rows) + batch_size - 1) // batch_size


def document(text: str) -> SourceDocument:
    return SourceDocument("source", "document", "tenant", "reality", "scope", text.encode())


def test_exact_utf8_offsets_and_sentence_ids() -> None:
    value = document('Dr. Rao measured 3.14 units. “Café is ready!”\r\n\r\n• First item\r\n• Second item')
    rows = compile_occurrences(value)
    assert [row.exact_text for row in rows] == [
        "Dr. Rao measured 3.14 units.", '“Café is ready!”', "• First item", "• Second item",
    ]
    for row in rows:
        assert value.exact_bytes[row.byte_start : row.byte_end].decode() == row.exact_text
    assert compile_occurrences(value) == rows


def test_open_closed_is_conservative() -> None:
    rows = compile_occurrences(document("The rotor is stable. However, it remains warm."))
    assert classify_dependency(rows[0]).state == "closed"
    second = classify_dependency(rows[1])
    assert second.state == "open"
    assert {"pronoun", "discourse_continuation"}.issubset(second.reason_codes)


def test_one_content_mumbrane_per_sentence_and_no_ports() -> None:
    source = document("Alpha is stable. Beta is ready.")
    compilation = SentenceCompiler(Path.cwd(), attention=FakeAttention()).compile(source)
    nodes, fieldir, _archive, program = materialize(source, compilation)
    assert len(nodes) == len(fieldir.atoms) == len(program.units) == 2
    assert not program.ports
    assert len(program.vectors) == 2
    assert all(unit.port_count == 0 for unit in program.units)


def test_long_sentence_preserved_without_geometry_authority() -> None:
    text = " ".join(["token"] * 80) + "."
    source = document(text)
    compilation = SentenceCompiler(Path.cwd(), attention=FakeAttention()).compile(source)
    assert compilation.sentences[0].exact_text == text
    assert not compilation.geometries[0].complete


def test_atomic_interruption_leaves_previous_generation(tmp_path: Path) -> None:
    compiler = SentenceCompiler(Path.cwd(), attention=FakeAttention())
    first = document("The first record is stable.")
    second = document("The second record is stable.")
    store = SentenceFieldStore(tmp_path)
    first_hash = store.commit(first, compiler.compile(first))
    assert store.read()["generation_hash"] == first_hash
    store.commit(second, compiler.compile(second), interrupt=True)
    assert store.read()["generation_hash"] == first_hash


def test_vector_shuffle_changes_binding_not_content() -> None:
    source = document("One sentence. Two sentence.")
    compiled = SentenceCompiler(Path.cwd(), attention=FakeAttention()).compile(source)
    shuffled = shuffled_geometries(compiled.geometries)
    assert [row.sentence_id for row in shuffled] == [row.sentence_id for row in compiled.geometries]
    assert shuffled[0].vector == compiled.geometries[1].vector


def test_invalid_utf8_fails_closed() -> None:
    with pytest.raises(UnicodeDecodeError):
        _ = document("valid").__class__("s", "d", "t", "r", "scope", b"\xff").text
