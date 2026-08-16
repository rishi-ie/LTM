from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

from parasite_v1 import hotpot, musique
from parasite_v1.musique import ROOT_V16, prepare


def _dataset(path: Path) -> None:
    rows = []
    for depth in (2, 3, 4):
        for item in range(4):
            paragraphs = [{"idx": index, "title": f"Title {depth}-{item}-{index}",
                           "paragraph_text": f"Entity {depth}-{item}-{index} leads to Result {index}."}
                          for index in range(depth)]
            rows.append({"id": f"{depth}hop1__{item}_{depth}", "answerable": True,
                         "question": f"Who follows Entity {depth}-{item}-0?", "answer": f"Result {depth - 1}",
                         "answer_aliases": [], "paragraphs": paragraphs,
                         "question_decomposition": [
                             {"paragraph_support_idx": index, "id": index, "question": "", "answer": ""}
                             for index in range(depth)
                         ]})
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def _single_dataset(path: Path) -> None:
    row = {"id": "2hop__481349_302087", "answerable": True,
           "question": "Which company owns the manufacturer of Learjet 60?",
           "answer": "Bombardier Inc.", "answer_aliases": ["Bombardier"],
           "paragraphs": [
               {"idx": 5, "title": "List of Bombardier CRJ operators",
                "paragraph_text": "Bombardier Aerospace is the aerospace division of Bombardier Inc."},
               {"idx": 10, "title": "Learjet 60",
                "paragraph_text": "The Learjet 60 is manufactured by Bombardier Aerospace."},
           ],
           "question_decomposition": [
               {"paragraph_support_idx": 10, "id": 481349, "question": "", "answer": "Bombardier Aerospace"},
               {"paragraph_support_idx": 5, "id": 302087, "question": "", "answer": "Bombardier Inc."},
           ]}
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")


def test_musique_prepare_blinds_answers_and_selects_four_per_depth(tmp_path: Path) -> None:
    dataset = tmp_path / "musique.jsonl"
    _dataset(dataset)
    report = prepare(tmp_path / "workspace", dataset)
    blinded = json.loads((tmp_path / "workspace" / "musique-blinded.json").read_text())
    gold = json.loads((tmp_path / "workspace" / "musique-gold.json").read_text())
    assert report["case_count"] == 12
    assert [sum(item["hop_depth"] == depth for item in blinded["cases"]) for depth in (2, 3, 4)] == [4, 4, 4]
    assert all("answer" not in item and "question_decomposition" not in item for item in blinded["cases"])
    assert len(gold["cases"]) == 12


def test_musique_calibration_and_holdout_splits_are_disjoint(tmp_path: Path) -> None:
    dataset = tmp_path / "musique.jsonl"
    _dataset(dataset)
    calibration = tmp_path / "calibration"
    holdout = tmp_path / "holdout"
    prepare(calibration, dataset, ROOT_V16, profile="calibration-6")
    prepare(holdout, dataset, ROOT_V16, profile="holdout-6")
    left = json.loads((calibration / "musique-blinded.json").read_text())["cases"]
    right = json.loads((holdout / "musique-blinded.json").read_text())["cases"]
    assert {row["case_id"] for row in left}.isdisjoint(row["case_id"] for row in right)
    assert [sum(row["hop_depth"] == depth for row in left) for depth in (2, 3, 4)] == [2, 2, 2]
    assert [sum(row["hop_depth"] == depth for row in right) for depth in (2, 3, 4)] == [2, 2, 2]


def _calibration_records(workspace: Path) -> list[dict]:
    blinded = json.loads((workspace / "musique-blinded.json").read_text())["cases"]
    gold = json.loads((workspace / "musique-gold.json").read_text())["cases"]
    records = []
    for case in blinded:
        target = gold[case["case_id"]]
        depth = case["hop_depth"]
        source_ids = target["support_source_ids"]
        compatibility = [[0.0] * depth for _ in range(depth)]
        for index in range(depth - 1):
            compatibility[index][index + 1] = 1.0
        terminals = [f"bridge-{index}" for index in range(depth - 1)] + [target["answer"]]
        records.append({
            "case_id": case["case_id"], "hop_depth": depth, "terminal": True,
            "replay_verified": True, "selected_source_ids": source_ids,
            "answer": {"canonical": {"disposition": "answer", "claims": [{"text": target["answer"]}],
                                         "selected_mumbranes": [f"m{index}" for index in range(depth)]}},
            "reasoning_diagnosis": {
                "prompt_boundary": {"goal_mode": "open", "start_spans": [{"text": "start"}]},
                "raw_energy_inputs": {
                    "mumbrane_ids": [f"m{index}" for index in range(depth)],
                    "source_ids": source_ids, "terminal_texts": terminals,
                    "start_relevance": [1.0] + [0.0] * (depth - 1),
                    "goal_relevance": [0.0] * (depth - 1) + [1.0],
                    "context_relevance": [1.0] * depth,
                    "compatibility": compatibility,
                },
            },
        })
    return records


def test_musique_offline_calibration_selects_safe_scalar_config(tmp_path: Path) -> None:
    dataset = tmp_path / "musique.jsonl"
    workspace = tmp_path / "calibration"
    _dataset(dataset)
    prepare(workspace, dataset, ROOT_V16, profile="calibration-6")
    records = _calibration_records(workspace)
    (workspace / "musique-calibration-6.json").write_text(json.dumps({
        "execution_status": "complete", "records": records,
    }), encoding="utf-8")
    report = musique.calibrate(workspace, ROOT_V16)
    assert report["grid_size"] == 729
    assert report["eligible_cases"] == 6
    assert report["eligible_hop_depths"] == (2, 3, 4)
    assert report["selected_score"]["unsafe_counterfactuals"] == 0
    assert report["selected_score"]["optimizer_oracle_agreement"] == 6
    if report["candidate_root_path"]:
        assert Path(report["candidate_root_path"]).exists()


def test_musique_slice_is_append_only_and_finalizer_requires_all_cases(tmp_path: Path, monkeypatch) -> None:
    dataset = tmp_path / "musique.jsonl"
    _dataset(dataset)
    workspace = tmp_path / "workspace"
    prepare(workspace, dataset)
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    monkeypatch.setattr(musique, "_preflight", lambda root: {"passed": True, "model": root.model,
                                                               "response_id": "fixture", "usage": {}, "failure_codes": []})
    monkeypatch.setattr(musique, "_encoder", lambda _root: object())
    calls = []
    def fake_case(_workspace, case, _root, _encoder, _budget, *, full_field, root_path):
        calls.append(case["case_id"])
        return {"case_id": case["case_id"], "hop_depth": case["hop_depth"], "terminal": True,
                "source_receipts": [], "answer": None, "selected_source_ids": [],
                "replay_verified": True, "duration_ms": 1.0, "full_field": full_field}
    monkeypatch.setattr(musique, "_case", fake_case)
    first = musique.run(workspace, "gold-12", True, full_field=True, case_limit=1)
    assert first["execution_status"] == "in_progress"
    assert len(calls) == 1 and (workspace / "preflight.json").exists()
    musique.run(workspace, "gold-12", True, full_field=True, case_limit=1)
    assert len(calls) == 2 and calls[0] != calls[1]
    assert len(list((workspace / "attempts").rglob("*.json"))) == 2
    assert musique.finalize_run(workspace, "gold-12", full_field=True)["failure_codes"] == ["MUSIQUE_FINALIZE_INCOMPLETE"]


def test_musique_v16_uses_full_field_and_requires_open_goal_preflight(tmp_path: Path, monkeypatch) -> None:
    dataset = tmp_path / "musique.jsonl"
    _dataset(dataset)
    workspace = tmp_path / "workspace"
    prepare(workspace, dataset, ROOT_V16)
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    monkeypatch.setattr(musique, "_preflight", lambda root: {"passed": True, "model": root.model,
                                                               "response_id": "fixture", "usage": {}, "failure_codes": []})
    monkeypatch.setattr(musique, "_encoder", lambda _root: object())

    def fake_case(_workspace, case, root, _encoder, _budget, *, full_field, root_path):
        assert root_path == ROOT_V16 and root.revision.endswith("-16") and full_field
        return {"case_id": case["case_id"], "hop_depth": case["hop_depth"], "terminal": True,
                "source_receipts": [], "selected_source_ids": [], "replay_verified": True,
                "duration_ms": 1.0, "answer": {"canonical": {"disposition": "answer"}},
                "reasoning_diagnosis": {"timeline": ("prompt_compiled", "field_selected", "problem_built", "optimized", "verified", "completed"),
                                        "field_selection": {"mode": "full_field"},
                                        "field_mumbrane_ids": ("a", "b"), "problem_mumbrane_ids": ("a", "b"),
                                        "eligible_mumbrane_count": 2,
                                        "prompt_boundary": {"goal_mode": "open"},
                                        "optimizer_oracle_agreement": True}}

    monkeypatch.setattr(musique, "_case", fake_case)
    report = musique.run(workspace, "gold-12", True, case_limit=1, root_path=ROOT_V16)
    assert report["field_selection"] == "full_field"
    assert report["open_goal_preflight"]["passed"]
    assert (workspace / "open-goal-preflight.json").exists()


def test_musique_single_case_is_blinded_completed_scored_and_retries_transport(tmp_path: Path, monkeypatch) -> None:
    dataset = tmp_path / "musique.jsonl"
    workspace = tmp_path / "workspace"
    case_id = "2hop__481349_302087"
    _single_dataset(dataset)
    prepared = prepare(workspace, dataset, ROOT_V16, profile="single", case_id=case_id)
    blinded = json.loads((workspace / "musique-blinded.json").read_text())
    assert prepared["case_count"] == 1 and blinded["cases"][0]["case_id"] == case_id
    assert "answer" not in blinded["cases"][0] and "question_decomposition" not in blinded["cases"][0]

    monkeypatch.setenv("MINIMAX_API_KEY", "secret-key")
    monkeypatch.setattr(musique, "_preflight", lambda root: {"passed": True, "model": root.model,
                                                               "response_id": "response", "usage": {}, "failure_codes": []})
    monkeypatch.setattr(musique, "_encoder", lambda _root: object())
    gold = json.loads((workspace / "musique-gold.json").read_text())["cases"][case_id]

    def fake_case(_workspace, case, root, _encoder, _budget, *, full_field, root_path):
        assert root_path == ROOT_V16 and root.revision.endswith("-16") and full_field
        return {"case_id": case["case_id"], "hop_depth": 2, "terminal": True,
                "source_receipts": [{}, {}], "selected_source_ids": gold["support_source_ids"],
                "field_relations": [], "alias_artifact_sha256": None, "minimap_artifact_count": 0,
                "replay_verified": True, "duration_ms": 1.0,
                "answer": {"canonical": {"disposition": "answer", "claims": [{"text": "Bombardier Inc."}],
                                             "selected_mumbranes": ["m1", "m2"]}},
                "reasoning_diagnosis": {"timeline": ("prompt_compiled", "field_selected", "problem_built",
                                                            "optimized", "verified", "completed"),
                                        "field_selection": "full_field", "field_mumbrane_ids": ("m1", "m2"),
                                        "problem_mumbrane_ids": ("m1", "m2"), "eligible_mumbrane_count": 2,
                                        "prompt_boundary": {"goal_mode": "open",
                                                            "start_spans": [{"text": "Learjet 60"}]},
                                        "optimizer_oracle_agreement": True}}

    monkeypatch.setattr(musique, "_case", fake_case)
    run = musique.run(workspace, "single", True, root_path=ROOT_V16, case_id=case_id)
    measured = musique.evaluate(workspace, dataset, ROOT_V16, profile="single", case_id=case_id)
    assert run["execution_status"] == "complete"
    assert measured["passed"] and measured["answer_em"] == measured["support_f1"] == 1.0

    monkeypatch.setattr(hotpot.urllib.request, "urlopen",
                        lambda *_args, **_kwargs: (_ for _ in ()).throw(urllib.error.URLError("offline")))
    monkeypatch.setattr(hotpot.time, "sleep", lambda _seconds: None)
    budget = hotpot.LiveBudget(tmp_path / "transport", 2, root_path=ROOT_V16,
                               timeout_seconds=1, maximum_attempts=2)
    with pytest.raises(RuntimeError, match="PROVIDER_UNAVAILABLE"):
        budget.compiler_transport({"model": "MiniMax-M2.7"}, "fixture")
    assert len(budget.records) == 2
