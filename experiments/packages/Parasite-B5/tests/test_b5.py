from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "experiments/packages/Parasite-B5" / "src"))

from parasite_b5 import runner
from parasite_b5.contracts import BookFactor, BookField, BookMumbrane, BookQuestion, digest
from parasite_b5.core import build_fixture, route, solve
from parasite_b5.evaluator import score
from parasite_b5.worker import run


def test_development_fixture_has_frozen_size_and_question_panel():
    field, questions = build_fixture()
    assert len(field.mumbranes) + len(field.factors) == 10_000
    assert len(questions) == 1_200
    assert {row.category for row in questions} == {"direct", "depth-1-3", "depth-4-10", "depth-11-20", "contradiction-scope-time", "unanswerable"}


def test_minimap_frontier_matches_full_depth_twenty():
    field, questions = build_fixture()
    question = next(row for row in questions if row.category == "depth-11-20" and row.expected_depth == 20)
    full = solve(field, question)
    selected = solve(field, question, frontier=route(field, question))
    assert full.disposition == selected.disposition == "true"
    assert selected.sweeps >= 20


def test_unknown_and_inconsistent_remain_separate():
    field, questions = build_fixture()
    contradiction = next(row for row in questions if row.category == "contradiction-scope-time")
    unknown = next(row for row in questions if row.category == "unanswerable")
    assert solve(field, contradiction, frontier=route(field, contradiction)).disposition == "inconsistent"
    assert solve(field, unknown, frontier=route(field, unknown)).disposition == "unknown"


def test_b5_refuses_unverified_g2_report(tmp_path):
    report = tmp_path / "g2.json"
    report.write_text(json.dumps({"classification": "G2.22-S", "adoption_authorized": False}))
    with pytest.raises(RuntimeError, match="B5_G2_22_NOT_AUTHORIZED"):
        runner.authorize(tmp_path / "workspace", report)


def test_independent_evaluator_replays_state_and_certificates(tmp_path):
    field, questions = build_fixture()
    selected = [questions[0], next(row for row in questions if row.expected_depth == 20), next(row for row in questions if row.category == "unanswerable")]
    field_path = tmp_path / "field.json"
    public_path = tmp_path / "public.jsonl"
    gold_path = tmp_path / "gold.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    field_path.write_text(json.dumps(asdict(field)))
    public_path.write_text("\n".join(json.dumps({key: value for key, value in asdict(row).items() if key != "expected"}) for row in selected) + "\n")
    gold_path.write_text("\n".join(json.dumps(asdict(row)) for row in selected) + "\n")
    run(field_path, public_path, predictions)
    metrics = score(predictions, gold_path, field_path)
    assert metrics["full_state_agreement"] == 1.0
    assert metrics["coverage_certificate_validity"] == 1.0
    assert metrics["proof_certificate_validity"] == 1.0


def test_negative_premise_is_distinct_from_inactive():
    mumbranes = (BookMumbrane("premise", "section", "Premise is false", "fact", "book"), BookMumbrane("answer", "section", "Answer", "claim", "book"))
    factors = (BookFactor("factor", "section", ("premise",), "answer", 1, (-1,)),)
    field_hash = digest([mumbranes, factors, (), ("premise",), "b5", "textbook"])
    field = BookField(mumbranes, factors, (), ("premise",), field_hash)
    question = BookQuestion("q", "answer", "direct", "true", 1)
    assert solve(field, question, frontier=route(field, question)).disposition == "true"
