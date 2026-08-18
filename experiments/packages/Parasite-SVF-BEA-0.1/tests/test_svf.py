from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from parasite_svf.compiler import byte_offsets, compile_field, owner_window, sentence_spans, windows
from parasite_svf.contracts import SemanticVectorRoot, SourceEnvelope
from parasite_svf.fixtures import fixture_manifest, kernel_cases, prototype_examples
from parasite_svf.store import SVFStore


class FakeEncoder:
    def tokenize(self, text: str):
        offsets = [(index, index + 1) for index, value in enumerate(text) if not value.isspace()]
        return list(range(1, len(offsets) + 1)), offsets

    def encode_token_windows(self, token_ids, rows):
        result = []
        for start, end in rows:
            values = np.zeros((end - start, 384), dtype="<f4")
            for row, index in enumerate(range(start, end)):
                values[row, index % 384] = 1.0
            result.append(values)
        return result


def root() -> SemanticVectorRoot:
    return SemanticVectorRoot(
        encoder_manifest_sha256="a" * 64,
        tokenizer_sha256="b" * 64,
        execution_profile_sha256="c" * 64,
        ontology_registry_sha256="d" * 64,
        bea_root_sha256="e" * 64,
    )


def test_fixture_freeze_counts():
    assert len(prototype_examples()) == 128
    assert len(kernel_cases()) == 64
    assert fixture_manifest()["sentence_count"] == 64


def test_offsets_segmentation_windows_and_owner():
    text = "Café opens.\n\nSecond sentence!"
    offsets = byte_offsets(text)
    assert offsets[-1] == len(text.encode())
    assert len(sentence_spans(text)) == 2
    rows = windows(700)
    assert rows == ((0, 254), (192, 446), (384, 638), (576, 700))
    assert all(any(left <= index < right for left, right in rows) for index in range(700))
    assert [owner_window(index, rows) for index in range(700)] == [
        owner_window(index, rows) for index in range(700)
    ]


def test_frozen_window_width_reserves_two_special_tokens():
    rows = windows(255)
    assert rows == ((0, 254), (192, 255))
    assert all(end - start + 2 <= 256 for start, end in rows)


def test_compilation_is_stable_and_ontology_neutral():
    source = SourceEnvelope("source", b"First fact. Second fact.", "group")
    left = compile_field((source,), root(), encoder=FakeEncoder())
    right = compile_field((source,), root(), encoder=FakeEncoder())
    assert left == right
    assert len(left[0].sentences) == 2
    assert not hasattr(left[0], "relations")
    assert not hasattr(left[0], "factors")


def test_store_failure_does_not_change_active_generation(tmp_path):
    source = SourceEnvelope("source", b"First fact. Second fact.", "group")
    field, token_blob, sentence_blob, report = compile_field(
        (source,), root(), encoder=FakeEncoder()
    )
    store = SVFStore(tmp_path)
    store.publish(field, token_blob, sentence_blob, report, (source,))
    active = store.active_hash
    replacement = replace(field, parent_sha256=active, generation_sha256="f" * 64)
    with pytest.raises(OSError, match="INJECTED"):
        store.publish(
            replacement,
            token_blob,
            sentence_blob,
            report,
            (source,),
            fail_after="manifest",
        )
    assert store.active_hash == active


def test_limits_fail_closed():
    sources = tuple(SourceEnvelope(f"s{index}", b"A fact.", f"g{index}") for index in range(9))
    with pytest.raises(ValueError, match="DOCUMENT_LIMIT"):
        compile_field(sources, root(), encoder=FakeEncoder())
