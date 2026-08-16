from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from parasite_v1.contracts import RootProgram, SourceEnvelope, SourceSpan, digest
from parasite_v1.field import FieldStore

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V4 = Path(__file__).resolve().parents[1] / "config" / "root-v4.json"


@dataclass
class Segment:
    segment: SourceSpan
    inbound: tuple[SourceSpan, ...]
    outbound: tuple[SourceSpan, ...]
    context: tuple[SourceSpan, ...]
    confidence: float = 1.0
    directional_evidence_eligible: bool = True


@dataclass
class Compilation:
    segments: tuple[Segment, ...]
    arrays: dict[str, np.ndarray]
    compiler_sha256: str = "1" * 64
    evidence_sha256: str = "2" * 64
    disposition: str = "compiled"


def compilation(text: str, *, outbound: bool = True) -> Compilation:
    span = SourceSpan(0, len(text), 0, len(text.encode()), text)
    vector = np.zeros(384, dtype=np.float32)
    vector[0] = 1.0
    slots = np.zeros((1, 8, 384), dtype=np.float32)
    slots[0, 0] = vector
    masks = np.zeros((1, 8), dtype=np.uint8)
    masks[0, 0] = 1
    return Compilation(
        (Segment(span, (span,), (span,) if outbound else (), ()),),
        {
            "content": vector[None, :], "inbound": slots,
            "outbound": slots if outbound else np.zeros_like(slots),
            "context": np.zeros_like(slots), "inbound_mask": masks,
            "outbound_mask": masks if outbound else np.zeros_like(masks),
            "context_mask": np.zeros_like(masks),
        },
    )


def source(source_id: str, text: str, *, tier: str = "weight", session: str | None = None):
    return SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id=source_id,
        tier=tier, text=text, session_id=session,
    )


def test_append_preserves_parent_and_open_slots(tmp_path) -> None:
    store = FieldStore(tmp_path)
    store.init(RootProgram.load(ROOT))
    first = store.publish(source("first", "alpha"), compilation("alpha"), idempotency_key="one")
    parent = Path(tmp_path / "generations" / first.generation_sha256 / "manifest.json").read_bytes()
    second = store.publish(source("second", "beta"), compilation("beta"), idempotency_key="two")
    assert second.parent_generation_sha256 == first.generation_sha256
    assert Path(tmp_path / "generations" / first.generation_sha256 / "manifest.json").read_bytes() == parent
    generation, rows = store.pin(None)
    assert generation == second.generation_sha256
    assert len(rows) == 2 and all(row.outbound.shape == (1, 384) for row in rows)
    assert store.verify()["verified"]


def test_session_isolation_retraction_and_idempotency(tmp_path) -> None:
    store = FieldStore(tmp_path)
    store.init(RootProgram.load(ROOT))
    request = source("session-source", "private", tier="secondary", session="a")
    receipt = store.publish(request, compilation("private"), idempotency_key="session-write")
    assert store.publish(request, compilation("private"), idempotency_key="session-write") == receipt
    assert len(store.pin("a")[1]) == 1
    assert len(store.pin("b")[1]) == 0
    store.retract("session-source", idempotency_key="retract")
    assert len(store.pin("a")[1]) == 0
    assert digest(request.source_bytes) == request.source_sha256


def test_turn_reservation_is_idempotent_for_interrupted_turns(tmp_path) -> None:
    store = FieldStore(tmp_path)
    store.init(RootProgram.load(ROOT))
    assert store.reserve_turn(
        turn_id="turn:1", tenant_id="local", reality_id="default", session_id="a", prompt="Question?"
    ) is None
    resumed = store.reserve_turn(
        turn_id="turn:1", tenant_id="local", reality_id="default", session_id="a", prompt="Question?"
    )
    assert resumed is not None and resumed["status"] == "reserved"
    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        store.reserve_turn(
            turn_id="turn:1", tenant_id="local", reality_id="default", session_id="a", prompt="Changed?"
        )


def test_v4_generation_pin_checkpoint_and_field_limit(tmp_path) -> None:
    store = FieldStore(tmp_path)
    store.init(RootProgram.load(ROOT_V4))
    first = store.publish(source("first", "alpha"), compilation("alpha"), idempotency_key="v4:1")
    second = store.publish(source("second", "beta"), compilation("beta"), idempotency_key="v4:2")
    store.retract("first", idempotency_key="v4:retract")
    assert len(store.pin(None)[1]) == 1
    assert len(store.pin(None, second.generation_sha256)[1]) == 2
    store.reserve_turn(
        turn_id="frontier", tenant_id="local", reality_id="default", session_id="a", prompt="Q?",
    )
    state = {"generation_sha256": first.generation_sha256, "iteration": 1}
    store.store_frontier_checkpoint("frontier", 1, state, {"energy": -1.0})
    assert store.frontier_checkpoints("frontier")[0]["state"] == state
    for index in range(2, 34):
        text = f"item-{index}"
        store.publish(
            source(f"item:{index}", text), compilation(text), idempotency_key=f"v4:item:{index}",
        )
    with pytest.raises(ValueError, match="FIELD_LIMIT_EXCEEDED"):
        store.pin(None)


@pytest.mark.parametrize(
    "point", ("after_artifact_stage", "after_source_row", "after_pointer_swap")
)
def test_crash_points_keep_previous_generation(tmp_path, point) -> None:
    def fail(current: str) -> None:
        if current == point:
            raise RuntimeError("injected-crash")

    store = FieldStore(tmp_path, fault_hook=fail)
    store.init(RootProgram.load(ROOT))
    parent = store.active_generation
    with pytest.raises(RuntimeError, match="injected-crash"):
        store.publish(source("crash", "alpha"), compilation("alpha"), idempotency_key="crash")
    assert store.active_generation == parent
    assert store.inspect()["active_sources"] == 0
    store.close()
    reopened = FieldStore(tmp_path)
    assert reopened.active_generation == parent and reopened.verify()["verified"]
    reopened.close()


def test_stale_parent_is_rejected(tmp_path) -> None:
    store = FieldStore(tmp_path)
    store.init(RootProgram.load(ROOT))
    with pytest.raises(ValueError, match="PARENT_STALE"):
        store.publish(
            source("stale", "alpha"), compilation("alpha"), idempotency_key="stale",
            expected_parent="0" * 64,
        )
