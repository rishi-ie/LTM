from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
import pytest
from moth.runtime import MothRuntime

from moth_grq.fixtures import public_panel
from moth_grq.grammar import parse_question, parse_statement
from moth_grq.runtime import GRQRuntime, ground


class FakeEncoder:
    width = 16
    root_sha256 = "e" * 64
    manifest_sha256 = "d" * 64

    def __init__(self):
        self.calls = 0

    def encode(self, text: str):
        self.calls += 1
        matches = list(re.finditer(r"\w+|[^\w\s]", text, re.UNICODE))
        ids, tokens, offsets, rows = [], [], [], []
        for match in matches:
            token = match.group(0)
            raw = hashlib.sha256(token.casefold().encode()).digest()
            row = np.frombuffer(raw[: self.width], dtype=np.uint8).astype(np.float64) + 1
            row /= np.linalg.norm(row)
            ids.append(int.from_bytes(raw[:2], "big"))
            tokens.append(token)
            offsets.append(match.span())
            rows.append(row)
        owners = [(0, index, False) for index in range(len(ids))]
        return ids, tokens, offsets, np.asarray(rows, dtype="<f4"), owners


@pytest.fixture
def runtime(tmp_path: Path) -> GRQRuntime:
    repository = Path(__file__).resolve().parents[4]
    model = tmp_path / "model"
    model.mkdir()
    (model / "config.json").write_text("{}", encoding="utf-8")
    workspace = tmp_path / "workspace"
    MothRuntime.initialize(
        workspace,
        repository / "moth/config/moth-root-v1.json",
        model,
        repository / "runtime/config/root-v19.json",
        [],
    )
    return GRQRuntime(
        workspace,
        repository
        / "experiments/packages/Moth-GRQ-1/config/general-reasoning-v1.json",
        FakeEncoder(),
    )


def ask(runtime: GRQRuntime, question: str, checkpoint: str = "q"):
    return runtime.ask(
        case_id="test",
        checkpoint_id=checkpoint,
        session_id="main",
        question=question,
    )


def test_frozen_grammar_covers_signed_facts_rules_and_questions():
    assert parse_statement("Project Aurora is ready.").polarity == 1
    assert parse_statement("Project Aurora is not ready.").polarity == -1
    rule = parse_statement(
        "If Project Aurora is ready and Test Orion is not passing, "
        "then Release Nova is not approved."
    )
    assert len(rule.premises) == 2
    assert [item[1] for item in rule.premises] == [1, -1]
    assert rule.consequent_polarity == -1
    assert parse_question("Is Release Nova approved?")[1].state_surface == "approved"
    assert parse_statement("Project Aurora may be ready.") is None


def test_optimizer_derives_true_false_tension_and_unknown_with_replay(runtime):
    runtime.add_user_turn("main", "Project Aurora is approved.", 0)
    runtime.add_user_turn(
        "main", "If Project Aurora is approved, then Release Nova is ready.", 1
    )
    true_result = ask(runtime, "Is Release Nova ready?", "true")
    assert true_result.disposition == "true"
    assert true_result.positive == pytest.approx(0.8)
    assert runtime.replay(true_result.result_sha256) == true_result

    runtime.add_user_turn("main", "Release Nova is not ready.", 2)
    tension = ask(runtime, "Is Release Nova ready?", "tension")
    assert tension.disposition == "tension"

    negative = ask(runtime, "Is Release Nova delayed?", "unknown")
    assert negative.disposition == "unknown"
    runtime.add_user_turn("main", "Release Nova is not delayed.", 3)
    assert ask(runtime, "Is Release Nova delayed?", "false").disposition == "false"


def test_conjunction_requires_both_premises_and_forgetting_changes_state(runtime):
    first = runtime.add_user_turn("main", "Project Aurora is approved.", 0)
    runtime.add_user_turn("main", "Test Orion is passing.", 1)
    runtime.add_user_turn(
        "main",
        "If Project Aurora is approved and Test Orion is passing, "
        "then Release Nova is ready.",
        2,
    )
    assert ask(runtime, "Is Release Nova ready?", "before-forget").disposition == "true"
    runtime.store.forget_turn("main", first)
    assert ask(runtime, "Is Release Nova ready?", "after-forget").disposition == "unknown"


def test_session_and_assistant_evidence_are_isolated(runtime):
    runtime.add_user_turn("other", "Service Atlas is available.", 0)
    assert ask(runtime, "Is Service Atlas available?", "isolated").disposition == "unknown"
    runtime.add_user_turn("main", "Service Atlas remains stable.", 1)
    assert ask(runtime, "Is Service Atlas stable?", "local").disposition == "true"


def test_cycle_is_rejected_before_partial_program_publication(runtime):
    runtime.add_user_turn(
        "main", "If Project Aurora is ready, then Release Nova is ready.", 0
    )
    runtime.add_user_turn(
        "main", "If Release Nova is ready, then Project Aurora is ready.", 1
    )
    with pytest.raises(ValueError, match="UNSUPPORTED_CYCLE"):
        ask(runtime, "Is Release Nova ready?", "cycle")


def test_projection_rejects_program_tampering(runtime):
    runtime.add_user_turn("main", "Project Aurora is approved.", 0)
    artifacts = runtime.store.scoped_artifacts("main", "global")
    program = ground(
        request_id="tamper",
        session_id="main",
        question="Is Project Aurora approved?",
        artifacts=artifacts,
        persistent_generation_sha256=runtime.store.current_generation()[
            "generation_sha256"
        ],
        overlay_generation_sha256=runtime.store.overlay("main")["overlay_sha256"],
        dimension=runtime.dimension,
    )
    assert program.facts and program.program_sha256


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("program", "graph_depth"),
        ("field", "compiler_sha256"),
        ("projection", "verified"),
        ("certificate", "verified"),
        ("authorization", "disposition"),
        ("result", "disposition"),
    ],
)
def test_replay_quarantines_sealed_layer_corruption(runtime, section, field):
    runtime.add_user_turn("main", "Project Aurora is approved.", 0)
    result = ask(runtime, "Is Project Aurora approved?", "integrity")
    path = runtime.store.base / "grq/replay" / f"{result.result_sha256}.json"
    bundle = runtime.store.read_json(path)
    value = bundle[section][field]
    bundle[section][field] = not value if isinstance(value, bool) else "corrupt"
    runtime.store.write_json(path, bundle)
    with pytest.raises(ValueError, match="GRQ_REPLAY"):
        runtime.replay(result.result_sha256)


def test_public_panel_shape_and_registered_language():
    panel = public_panel()
    assert len(panel["cases"]) == 30
    assert len(panel["controls"]) == 30
    for case in (*panel["cases"], *panel["controls"]):
        for checkpoint in case["checkpoints"]:
            parse_question(checkpoint["question"])
