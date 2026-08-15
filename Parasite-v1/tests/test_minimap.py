from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from parasite_v1.benchmark import ROOT_V7, _frontier_field, _frontier_prompt
from parasite_v1.contracts import RootProgram
from parasite_v1.frontier import align_prompt_mumbranes, optimize_frontier
from parasite_v1.minimap import MinimapFieldStore, build_minimap, execute_minimap


def _store(tmp_path: Path, count: int = 8) -> MinimapFieldStore:
    root = RootProgram.load(ROOT_V7)
    store = MinimapFieldStore(tmp_path, root)
    store.publish(_frontier_field(count, max(32, count + 1)))
    return store


def test_sparse_postings_select_only_the_request_minimap(tmp_path: Path) -> None:
    store = _store(tmp_path / "field")
    manifest = store.posting_manifest()
    assert manifest.inbound_blocks and manifest.outbound_blocks
    minimap = build_minimap(store, "key:k0", "key:k8")
    proposal, result, counters = execute_minimap(store, minimap)
    assert minimap.active_mumbrane_ids == tuple(f"m{index:03d}" for index in range(8))
    assert proposal.selected_mumbrane_ids == minimap.active_mumbrane_ids
    assert result.selected_mumbranes == minimap.active_mumbrane_ids
    assert counters.vector_loads == 8
    assert counters.vector_loads <= 32
    assert not minimap.exclusion_certificate.unresolved_exclusions


def test_sparse_sidecar_and_posting_corruption_fail_closed(tmp_path: Path) -> None:
    store = _store(tmp_path / "field")
    vector = next((tmp_path / "field" / "vectors").glob("*.npz"))
    vector.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="VECTOR_HASH_MISMATCH"):
        MinimapFieldStore(tmp_path / "field", store.root).open()

    store = _store(tmp_path / "postings")
    _, checksum = store.lookup("inbound", "key:k0")
    posting = tmp_path / "postings" / "postings" / "inbound" / f"{checksum}.json"
    posting.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="POSTING_BLOCK_CORRUPT"):
        store.lookup("inbound", "key:k0")


def test_active_window_and_parent_artifacts_are_immutable(tmp_path: Path) -> None:
    root = RootProgram.load(ROOT_V7)
    workspace = tmp_path / "field"
    store = MinimapFieldStore(workspace, root)
    first_generation = store.publish(_frontier_field(4, 32))
    first_manifest = workspace / "generations" / first_generation / "manifest.json"
    preserved = first_manifest.read_bytes()
    second_generation = store.publish(_frontier_field(5, 32), parent=first_generation)
    assert first_manifest.read_bytes() == preserved
    assert store.open(second_generation) == second_generation
    with pytest.raises(ValueError, match="ACTIVE_WINDOW_LIMIT_EXCEEDED"):
        store.load(tuple(f"m{index:03d}" for index in range(33)))


def test_v7_exact_identity_path_can_cross_mumbranes_from_one_source(tmp_path: Path) -> None:
    root = RootProgram.load(ROOT_V7)
    store = MinimapFieldStore(tmp_path / "one-source", root)
    store.publish(tuple(replace(item, source_id="one-source") for item in _frontier_field(8, 32)))
    minimap = build_minimap(store, "key:k0", "key:k8")
    proposal, result, _ = execute_minimap(store, minimap)
    assert proposal.selected_mumbrane_ids == minimap.active_mumbrane_ids
    assert result.disposition == "answer"


def test_terminal_frontier_checkpoint_resumes_without_a_ninth_window() -> None:
    root = RootProgram.load(ROOT_V7)
    field = _frontier_field(32, 32)
    prompt, raw_rows = _frontier_prompt(32)
    raw_rows = (
        replace(raw_rows[0], identity_text="k0", identity_key="key:k0"),
        replace(raw_rows[1], identity_text="k32", identity_key="key:k32"),
    )
    rows = align_prompt_mumbranes(raw_rows, field)
    sealed = []

    first = optimize_frontier(
        root, prompt, "g" * 64, field, rows,
        checkpoint=lambda state, window: sealed.append((state, window)),
    )
    assert first.disposition == "candidate"
    assert len(sealed) == 8

    state, _ = sealed[-1]
    resumed = optimize_frontier(
        root, prompt, "g" * 64, field, rows,
        resumed=(state, first.windows),
    )
    assert resumed.disposition == "candidate"
    assert resumed.selected_mumbrane_ids == first.selected_mumbrane_ids
