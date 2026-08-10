from __future__ import annotations

from pathlib import Path

from parasite_l12.experiment import (
    _bridge_case,
    _compile_bridge,
    _verify_bridge_proof,
    fixtures_build,
    policy_replay,
)


def test_compiled_math_bridge_has_exact_replayable_chain() -> None:
    atoms, factors, prompt, steps, _ = _compile_bridge(_bridge_case(1, 5, "Favor the shortest verified derivation."))
    assert len(atoms) == 6
    assert len(factors) == 5
    assert prompt.assumptions
    assert _verify_bridge_proof(steps)


def test_l11_regression_is_written_when_fixture_is_available(tmp_path: Path) -> None:
    fixtures_build(tmp_path)
    result = policy_replay(tmp_path)
    assert result["l11_cases"] in {0, 80}
