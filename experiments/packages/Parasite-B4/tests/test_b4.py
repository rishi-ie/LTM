from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "experiments/packages/Parasite-B4" / "src"))

from parasite_b4.contracts import Factor, FolioQuery, Literal
from parasite_b4.evaluator import replay
from parasite_b4.fol import parse, supported_reason
from parasite_b4.runtime import compile_reality, solve


def test_signed_unknown_and_depth_twenty_replay():
    atoms = tuple(Literal(f"p{i}") for i in range(21))
    factors = tuple(Factor(f"f{i}", (atoms[i],), atoms[i + 1]) for i in range(20))
    reality = compile_reality("r", (atoms[0],), factors, "source")
    query = FolioQuery("q", "r", atoms[-1], "source")
    result = solve(reality, query)
    assert result.disposition == "true"
    assert result.sweeps == 20
    assert replay(reality, query, result)


def test_unknown_does_not_mean_false():
    reality = compile_reality("r", (Literal("known"),), (), "source")
    query = FolioQuery("q", "r", Literal("missing"), "source")
    result = solve(reality, query)
    assert result.disposition == "unknown"
    assert result.positive_activation == 0.0
    assert result.negative_activation == 0.0


def test_query_cannot_cross_reality():
    reality = compile_reality("r", (Literal("known"),), (), "source")
    query = FolioQuery("q", "other", Literal("known"), "source")
    assert solve(reality, query).disposition == "unknown"


def test_folio_parser_keeps_operator_syntax_separate_from_safe_runtime_fragment():
    formula = parse("∀x ((P(x) ∧ Q(x)) → ¬R(x))")
    assert formula.op == "forall"
    assert supported_reason(formula) is None
    assert supported_reason(parse("P(a) ⊕ Q(a)")) == "unsupported_xor"
