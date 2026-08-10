from __future__ import annotations

import hashlib
from pathlib import Path

from parasite_g2_18.compiler import commit_paragraph, compile_paragraph
from parasite_g2_18.contracts import ParagraphRequest
from parasite_g2_18.field import lookup


def request(text: str, *, source: str = "s1", tenant: str = "t1", reality: str = "r1") -> ParagraphRequest:
    return ParagraphRequest(tenant, reality, source, hashlib.sha256(text.encode()).hexdigest(), text)


def test_source_faithful_compile_and_opaque_fallback():
    compiled = compile_paragraph(request("The archive opened. This sentence has no forced relation."))
    assert compiled.disposition == "accept"
    assert compiled.exact_text.startswith("The archive")
    assert compiled.records
    assert all(item.start < item.end for item in compiled.records)


def test_relation_direction_and_context():
    compiled = compile_paragraph(request("claim amber supports claim birch. The gate is not open."))
    assert compiled.direct_relations[0].operator == "supports"
    assert compiled.direct_relations[0].ports[0][0] == "evidence"
    assert any(item.polarity == "negative" for item in compiled.records)


def test_atomic_commit_merge_restart_and_isolation(tmp_path: Path):
    first, receipt = commit_paragraph(tmp_path, request("The archive opened.", source="one"), repository_root=Path.cwd())
    assert receipt is not None and first.disposition == "accept"
    second, receipt2 = commit_paragraph(tmp_path, request("The gate is not open.", source="two"), repository_root=Path.cwd())
    assert receipt2 is not None and second.disposition == "accept"
    loaded = lookup(tmp_path, "t1", "r1", source_id="one")
    assert loaded.disposition == "candidate"
    assert lookup(tmp_path, "other", "r1").disposition == "unknown"


def test_invalid_hash_writes_nothing(tmp_path: Path):
    bad = ParagraphRequest("t1", "r1", "bad", "0" * 64, "The archive opened.")
    compiled, receipt = commit_paragraph(tmp_path, bad, repository_root=Path.cwd())
    assert compiled.disposition == "quarantine"
    assert receipt is None
