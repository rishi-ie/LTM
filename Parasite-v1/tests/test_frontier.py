from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np

from parasite_v1.contracts import PromptBoundary, PromptMumbrane, RootProgram, SourceSpan, digest
from parasite_v1.field import LoadedMumbrane
from parasite_v1.frontier import (
    align_prompt_mumbranes,
    build_identity_index,
    optimize_frontier,
    verify_frontier_independent,
)

ROOT_V4 = Path(__file__).resolve().parents[1] / "config" / "root-v4.json"


def _vector(index: int) -> np.ndarray:
    value = np.zeros(384, dtype=np.float32)
    value[index] = 1.0
    return value


def _span(text: str) -> SourceSpan:
    return SourceSpan(0, len(text), 0, len(text.encode()), text)


def _chain(length: int) -> tuple[LoadedMumbrane, ...]:
    rows = []
    for index in range(length):
        text = f"If k{index} is present, k{index + 1} follows."
        rows.append(LoadedMumbrane(
            f"m{index:02d}", f"s{index:02d}", digest(text.encode()), "weight", None,
            _span(text), _vector(index), _vector(index)[None, :],
            _vector(index + 1)[None, :], np.zeros((0, 384), dtype=np.float32),
            1.0, 1.0, True, "positive", "conditional", "global", None, None,
            (_span(f"k{index}"),), (_span(f"k{index + 1}"),), (),
            ("conditional",), False, "none", (f"k{index}", f"k{index + 1}"),
            (), (), (f"k{index}",), (f"k{index + 1}",),
            (f"key{index}",), (f"key{index + 1}",),
        ))
    return tuple(rows)


def _prompt(target: int = 8) -> tuple[PromptBoundary, tuple[PromptMumbrane, ...]]:
    text = f"Given k0, what follows at k{target}?"
    start, goal = _span("Given k0"), _span(f"k{target}")
    boundary = PromptBoundary("turn", digest(text.encode()), text, (start,), (goal,), (),
                              "global", None, (), "brief", "c" * 64)
    rows = (
        PromptMumbrane("p0", "turn", "start", start, tuple(_vector(20)), 0.0, "c" * 64),
        PromptMumbrane("p1", "turn", "goal", goal, tuple(_vector(21)), 0.0, "c" * 64),
    )
    return boundary, rows


def test_v4_two_window_eight_hop_path_and_sparse_replay() -> None:
    root = RootProgram.load(ROOT_V4)
    mumbranes = _chain(8)
    boundary, raw = _prompt()
    rows = align_prompt_mumbranes(raw, mumbranes)
    index = build_identity_index(mumbranes)
    assert len(index.inbound) == len(index.outbound) == 8
    checkpoints = []
    proposal = optimize_frontier(
        root, boundary, "g" * 64, mumbranes, rows,
        checkpoint=lambda state, window: checkpoints.append((state, window)),
    )
    assert proposal.disposition == "candidate"
    assert proposal.selected_mumbrane_ids == tuple(f"m{item:02d}" for item in range(8))
    assert len(proposal.windows) == len(checkpoints) == 2
    resumed_events = []
    resumed = optimize_frontier(
        root, boundary, "g" * 64, mumbranes, rows,
        resumed=(checkpoints[0][0], (checkpoints[0][1],)),
        checkpoint=lambda state, window: resumed_events.append((state, window)),
    )
    assert resumed.selected_mumbrane_ids == proposal.selected_mumbrane_ids
    assert len(resumed_events) == 1
    oracle, result = verify_frontier_independent(
        proposal, root, boundary, "g" * 64, mumbranes, rows,
    )
    assert oracle.verified and result.disposition == "answer"
    assert result.selected_mumbranes == proposal.selected_mumbrane_ids


def test_v4_path_limit_and_unique_branch_fail_closed() -> None:
    root = RootProgram.load(ROOT_V4)
    boundary, raw = _prompt(9)
    nine = _chain(9)
    rows = align_prompt_mumbranes(raw, nine)
    limited = optimize_frontier(root, boundary, "g" * 64, nine, rows)
    assert limited.failure_codes == ("PATH_LIMIT_EXCEEDED",)
    branch = (*_chain(8), replace(_chain(8)[0], mumbrane_id="branch"))
    branch_boundary, branch_raw = _prompt()
    rows = align_prompt_mumbranes(branch_raw, branch)
    ambiguous = optimize_frontier(root, branch_boundary, "g" * 64, branch, rows)
    assert ambiguous.failure_codes == ("FRONTIER_BRANCHING_UNSUPPORTED",)
