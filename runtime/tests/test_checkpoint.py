from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pytest
from test_runtime import ROOT_V13, response

from parasite_v1 import ParasiteRuntime, QueryRequest, SourceEnvelope
from parasite_v1.checkpoint import export_checkpoint
from parasite_v1.cli import EXIT_OK, main
from parasite_v1.field import FieldStore
from parasite_v1.panel import PanelData


def _encoder(texts: list[str]) -> np.ndarray:
    rows = []
    for text in texts:
        row = np.zeros(384, dtype=np.float32)
        matches = re.findall(r"node-(\d+)", text)
        row[int(matches[-1]) if matches else 100] = 1.0
        rows.append(row)
    return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)


def _response(tool: str, value: dict) -> dict:
    result = response(tool, value)
    result["model"] = "MiniMax-M2.7"
    return result


def _transport(payload, _key):
    tool = payload["tools"][0]["function"]["name"]
    body = json.loads(payload["messages"][1]["content"])
    if tool == "submit_prompt_semantics":
        return _response(tool, {
            "start_texts": ["node-0"], "goal_texts": ["node-2"],
            "assertion_texts": [], "preference_texts": [], "confidence": 0.99,
            "presentation": "brief", "answer_type": "entity", "intent": "grounded_question",
        })
    if tool == "submit_authorized_response":
        claims = body["result"]["claims"]
        return _response(tool, {
            "disposition": body["result"]["disposition"],
            "selections": [{
                "claim_id": claim["claim_id"], "realization_id": claim["realization_id"],
                "evidence_ids": claim["evidence_ids"],
            } for claim in claims],
            "disclose_tension": body["result"]["disposition"] == "tension",
        })
    relations = []
    for index, item in enumerate(body["segments"]):
        nodes = re.findall(r"node-\d+", item["text"])
        if len(nodes) >= 2:
            relations.append({
                "segment_id": f"s{index}", "from_text": nodes[0], "from_occurrence": 0,
                "to_text": nodes[1], "to_occurrence": 0, "relation_family": "conditional",
                "polarity": "positive", "modality": "conditional", "quotation": False,
            })
    return _response(tool, {"relations": relations})


def _workspace(path: Path, monkeypatch) -> tuple[Path, str]:
    monkeypatch.setenv("MINIMAX_API_KEY", "checkpoint-secret-fixture")
    runtime = ParasiteRuntime.open(
        path, encoder=_encoder, compiler_transport=_transport, decoder_transport=_transport,
    )
    runtime.init(ROOT_V13)
    for index in range(3):
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id=f"source:{index}", tier="weight",
            text=f"Evidence {index}\nWhen node-{index} occurs, node-{index + 1} follows.",
            document_anchor_text=f"Evidence {index}",
        ), idempotency_key=f"ingest:{index}")
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="session:source", tier="secondary",
        session_id="main", text="When node-8 occurs, node-9 follows.",
        authority=runtime.root.prior("secondary") if runtime.root is not None else 0.0,
    ), idempotency_key="session:source")
    prompt = "Given node-0, what reaches node-2?"
    answer = runtime.ask(QueryRequest("local", "default", "main", "checkpoint:one", prompt))
    assert answer.canonical.disposition == "answer"
    runtime.ask(QueryRequest("local", "default", "main", "checkpoint:two", prompt))
    runtime.retract("source:2", idempotency_key="retract:source:2")
    runtime.ask(QueryRequest("local", "default", "main", "checkpoint:after-retract", prompt))
    runtime.close()
    return path, answer.canonical.result_sha256


def test_checkpoint_exports_complete_relocatable_v13_workspace(tmp_path, monkeypatch) -> None:
    source, result_sha256 = _workspace(tmp_path / "source", monkeypatch)
    destination = tmp_path / "checkpoint"
    receipt = export_checkpoint(source, destination)
    assert receipt["disposition"] == "exported"
    assert receipt["verified"] and receipt["replay_agreement"] == 1.0
    assert receipt["api_key_artifact_matches"] == 0
    assert (destination / "checkpoint.json").is_file()
    assert not (destination / "writer.lock").exists()
    assert not (destination / "catalog.sqlite3-wal").exists()
    assert not (destination / "staging").exists()

    manifest = json.loads((destination / "checkpoint.json").read_text(encoding="utf-8"))
    assert manifest["root_revision"] == "parasite-root/vector-native-13"
    assert manifest["counts"]["generations"] >= 5
    assert manifest["counts"]["sessions"] == 1
    assert manifest["counts"]["observations"] > 0
    assert "compiler-cache" in manifest["included_directories"]
    assert "checkpoint-secret-fixture" not in (destination / "checkpoint.json").read_text()

    source_store = FieldStore(source)
    try:
        source_mumbrane_count = len(source_store.pin("main")[1])
    finally:
        source_store.close()
    store = FieldStore(destination)
    try:
        assert store.verify()["verified"]
        assert store.replay(result_sha256)["verified"]
        assert len(store.pin("main")[1]) == source_mumbrane_count
        assert len(store.connection.execute("SELECT * FROM generations").fetchall()) >= 5
    finally:
        store.close()
    panel = PanelData(destination, "main")
    try:
        assert panel.status()["verified"]
    finally:
        panel.close()

        def unavailable(*_args):
            raise AssertionError("provider called without a credential")

    monkeypatch.delenv("MINIMAX_API_KEY")
    runtime = ParasiteRuntime.open(
        destination, encoder=_encoder, compiler_transport=unavailable, decoder_transport=unavailable,
    )
    try:
        answer = runtime.ask(QueryRequest(
            "local", "default", "main", "checkpoint:fresh", "Given node-0, what reaches node-2?",
        ))
        assert answer.canonical.disposition == "clarification_required"
    finally:
        runtime.close()


def test_checkpoint_rejects_unsafe_destinations_secrets_and_partial_exports(tmp_path, monkeypatch) -> None:
    source, _ = _workspace(tmp_path / "source", monkeypatch)
    existing = tmp_path / "existing"
    existing.mkdir()
    with pytest.raises(ValueError, match="CHECKPOINT_DESTINATION_EXISTS"):
        export_checkpoint(source, existing)
    with pytest.raises(ValueError, match="CHECKPOINT_DESTINATION_INSIDE_WORKSPACE"):
        export_checkpoint(source, source / "nested")
    with pytest.raises(ValueError, match="CHECKPOINT_SOURCE_INVALID"):
        export_checkpoint(tmp_path / "missing", tmp_path / "missing-export")

    secret = source / "compiler-cache" / "secret.json"
    secret.write_text("checkpoint-secret-fixture", encoding="utf-8")
    destination = tmp_path / "secret-export"
    with pytest.raises(ValueError, match="CHECKPOINT_SECRET_DETECTED"):
        export_checkpoint(source, destination)
    assert not destination.exists()
    assert not tuple(tmp_path.glob(".secret-export.*"))
    secret.unlink()

    (source / "compiler-cache" / "forbidden-link").symlink_to(source / "roots")
    with pytest.raises(ValueError, match="CHECKPOINT_SYMLINK_FORBIDDEN"):
        export_checkpoint(source, tmp_path / "link-export")
    assert not (tmp_path / "link-export").exists()


def test_checkpoint_cli_explicit_workspace(tmp_path, monkeypatch, capsys) -> None:
    source, _ = _workspace(tmp_path / "source", monkeypatch)
    destination = tmp_path / "checkpoint"
    assert main([
        "--workspace", str(source), "checkpoint", "export", str(destination),
    ]) == EXIT_OK
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["checkpoint_path"] == str(destination)
    default_destination = tmp_path / "default-checkpoint"
    monkeypatch.setattr("parasite_v1.cli.DEFAULT_WORKSPACE", source)
    assert main(["checkpoint", "export", str(default_destination)]) == EXIT_OK
    assert json.loads(capsys.readouterr().out)["checkpoint_path"] == str(default_destination)
