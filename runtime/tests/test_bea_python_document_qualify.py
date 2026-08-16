from __future__ import annotations

import json

import pytest

from parasite_v1.bea import language_qualify
from parasite_v1.bea.python_document_qualify import PANELS, validate_fixture


def test_python_document_fixtures_have_frozen_hashes_and_exact_offsets():
    for kind in PANELS:
        document, gold = validate_fixture(kind)
        assert document
        assert gold["claims"]
        assert gold["questions"]
        for claim in gold["claims"]:
            quote = document[claim["start"] : claim["end"]]
            assert quote and quote == quote.strip()


def test_python_document_bad_hash_fails_before_provider_call(tmp_path, monkeypatch):
    document_path, gold_path = PANELS["primary"]
    bad_gold = json.loads(gold_path.read_text(encoding="utf-8"))
    bad_gold["document_sha256"] = "0" * 64
    replacement = tmp_path / "gold.json"
    replacement.write_text(json.dumps(bad_gold), encoding="utf-8")
    monkeypatch.setitem(PANELS, "primary", (document_path, replacement))
    with pytest.raises(ValueError, match="PYTHON_FIXTURE_HASH_MISMATCH"):
        validate_fixture("primary")


def test_python_panel_requires_explicit_cost_authorization(tmp_path):
    assert language_qualify.run(
        panel="python-document", repeats=3, artifact_dir=tmp_path,
    ) == {"status": "not_run", "reason": "COST_AUTHORIZATION_REQUIRED"}
    assert not tuple(tmp_path.iterdir())
