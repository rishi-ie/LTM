from __future__ import annotations

import json
from pathlib import Path

import pytest

from moth.runtime import MothRuntime
from moth.versions.registry import get_runtime_manifest, list_runtime_versions
from moth.versions.v1_1.runtime import MothRuntimeV11

from .helpers import FakeEncoder


class CountingFakeEncoder(FakeEncoder):
    def __init__(self):
        self.calls = 0

    def encode(self, text: str):
        self.calls += 1
        return super().encode(text)


def build_v11(tmp_path: Path) -> MothRuntimeV11:
    repository = Path(__file__).resolve().parents[1]
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("{}", encoding="utf-8")
    return MothRuntimeV11.initialize(
        tmp_path / "workspace",
        repository / "config" / "moth-root-v1.json",
        model,
        repository.parent / "runtime" / "config" / "root-v19.json",
        sorted((repository / "config" / "dimensions").glob("*.json")),
        CountingFakeEncoder(),
    )


def test_registry_and_version_pinned_workspace(tmp_path):
    assert list_runtime_versions() == ("moth-runtime/1.0", "moth-runtime/1.1")
    assert get_runtime_manifest("1.1")["default_dimension"] == "general-reasoning-v1"
    runtime = build_v11(tmp_path)
    descriptor = json.loads((runtime.base / "runtime.json").read_text("utf-8"))
    assert descriptor["runtime_id"] == "moth-runtime/1.1"
    assert runtime.active_dimension("main") == "general-reasoning-v1"
    assert runtime.verify() == (True, ())
    assert not MothRuntime(runtime.workspace).store.initialized
    with pytest.raises(ValueError, match="MOTH_1_1_WORKSPACE_NOT_INITIALIZED"):
        MothRuntimeV11(tmp_path / "legacy", FakeEncoder())


def test_grq_same_turn_reasoning_and_encoder_free_replay(tmp_path):
    runtime = build_v11(tmp_path)
    turn, answer = runtime.chat_turn(
        "main",
        "Project Aurora is approved. "
        "If Project Aurora is approved, then Release Nova is ready. "
        "Is Release Nova ready?",
        use_minimax=False,
    )
    assert turn and answer
    assert answer.disposition == "true"
    calls_after_compilation = runtime.grq.encoder_calls
    replayed = runtime.replay(answer.result_sha256)
    assert replayed.response_text == answer.response_text
    assert runtime.grq.encoder_calls == calls_after_compilation
    bundle = runtime.store.read_json(
        runtime.grq.artifact_base / "replay" / f"{answer.result_sha256}.json"
    )
    assert all(atom["predicate"] != "decision" for atom in bundle["field"]["atoms"])
    assert len(bundle["program"]["rules"]) == 1


def test_tension_unknown_and_assistant_non_evidence(tmp_path):
    runtime = build_v11(tmp_path)
    runtime.grq.add_user_turn("main", "Project Aurora is ready.", 0)
    runtime.grq.add_user_turn("main", "Project Aurora is not ready.", 1)
    tension = runtime.ask(
        session_id="main",
        request_id="tension",
        question="Is Project Aurora ready?",
        use_minimax=False,
    )
    assert tension.disposition == "tension"
    unknown = runtime.ask(
        session_id="other",
        request_id="unknown",
        question="Is Project Aurora ready?",
        use_minimax=False,
    )
    assert unknown.disposition == "unknown"
    assert runtime.store.overlay("other") is None


def test_additive_software_review_path(tmp_path):
    runtime = build_v11(tmp_path)
    runtime.compile(
        source_id="review",
        text=(
            "Change Aurora requires Requirement R7. "
            "Change Aurora satisfies Requirement R7. "
            "Test T7 tests Change Aurora. Test T7 passes."
        ),
        tier="primary",
        scope_id="global",
    )
    answer = runtime.ask(
        session_id="main",
        request_id="review",
        question="Should we approve Change Aurora?",
        dimension_id="software-review-v1",
        use_minimax=False,
    )
    assert answer.disposition == "approve"
    assert runtime.replay(answer.result_sha256).response_text == answer.response_text


def test_descriptor_corruption_is_rejected(tmp_path):
    runtime = build_v11(tmp_path)
    descriptor_path = runtime.base / "runtime.json"
    value = json.loads(descriptor_path.read_text("utf-8"))
    value["runtime_id"] = "moth-runtime/1.0"
    descriptor_path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ValueError, match="WORKSPACE_SHA256_MISMATCH"):
        MothRuntimeV11(runtime.workspace, FakeEncoder())
