import numpy as np

from moth.compiler import byte_offset, compile_source
from moth.contracts import SourceEnvelope

from .helpers import FakeEncoder


def test_utf8_offsets_and_vector_bytes_are_deterministic():
    text = "Change Ångström is proposed. Test T7 passes."
    source = SourceEnvelope("s", "primary", "global", "s", "x", text, 1.0)
    first, blob1 = compile_source(source, FakeEncoder())
    second, blob2 = compile_source(source, FakeEncoder())
    assert blob1 == blob2
    assert first.artifact_sha256 == second.artifact_sha256
    assert first.sentences[0].byte_end == byte_offset(text, first.sentences[0].char_end)
    assert np.frombuffer(blob1, dtype="<f4").size == first.vector_rows * first.vector_width


def test_long_sentence_is_opaque():
    text = " ".join(f"word{i}" for i in range(40)) + "."
    source = SourceEnvelope("s", "primary", "global", "s", "x", text, 1.0)
    artifact, _blob = compile_source(source, FakeEncoder(), maximum_executable_tokens=32)
    assert artifact.sentences[0].executable is False
    assert len(artifact.tokens) == 41
