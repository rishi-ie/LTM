from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from parasite_v1 import hotpot
from parasite_v1.benchmark import main
from parasite_v1.hotpot import LiveBudget, _score, prepare, run_profile


def _dataset(path: Path) -> None:
    rows = []
    for index in range(100):
        kind = "bridge" if index % 2 == 0 else "comparison"
        contexts = [[f"Title {index}-{item}", [
            f"Fact {index} {item} alpha.", f"Fact {index} {item} beta."
        ]] for item in range(10)]
        rows.append({
            "_id": f"case-{index}", "type": kind,
            "question": f"What is fact {index}?", "answer": f"Fact {index} 0 alpha",
            "context": contexts, "supporting_facts": [[f"Title {index}-0", 0]],
        })
    path.write_text(json.dumps(rows), encoding="utf-8")


def test_hotpot_prepare_blinds_gold_and_freezes_sample(tmp_path: Path) -> None:
    dataset = tmp_path / "hotpot.json"
    _dataset(dataset)
    report = prepare(tmp_path / "workspace", dataset)
    assert report["execution_status"] == "complete"
    blinded = json.loads((tmp_path / "workspace" / "hotpotqa-blinded.json").read_text())
    gold = json.loads((tmp_path / "workspace" / "hotpotqa-gold.json").read_text())
    oracle = json.loads((tmp_path / "workspace" / "hotpotqa-oracle-context.json").read_text())
    assert len(blinded["cases"]) == 100
    assert all("answer" not in case and "supporting_facts" not in case for case in blinded["cases"])
    assert len(gold["cases"]) == 100
    assert oracle["cases"]["case-0"] == ["Title 0-0"]
    assert all(len(case["contexts"]) == 10 for case in blinded["cases"])


def test_hotpot_score_reports_answer_and_support_metrics() -> None:
    record = [{"case_id": "x", "response": "The Answer", "predicted_support": [["T", 0]]}]
    gold = {"x": {"answer": "answer", "supporting_facts": [["T", 0]]}}
    score = _score(record, gold)
    assert score["answer_em"] == 1.0
    assert score["support_f1"] == 1.0
    assert score["joint_f1"] == 1.0


def test_live_budget_never_reuses_provider_responses(tmp_path: Path, monkeypatch) -> None:
    calls = []

    class Response(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.close()

    def urlopen(request, timeout):
        calls.append((request, timeout))
        return Response(b'{"model":"MiniMax-M3","choices":[]}')

    monkeypatch.setenv("MINIMAX_API_KEY", "test-key")
    monkeypatch.setattr(hotpot.urllib.request, "urlopen", urlopen)
    budget = LiveBudget(tmp_path, maximum=2, timeout_seconds=1)
    payload = {"model": "MiniMax-M3", "messages": []}
    budget.compiler_transport(payload, "ignored")
    budget.compiler_transport(payload, "ignored")
    assert len(calls) == budget.calls == 2
    assert not (tmp_path / "provider-cache").exists()


def test_hotpot_cli_requires_explicit_live_authorization(tmp_path: Path) -> None:
    code = main(["--workspace", str(tmp_path), "hotpotqa-live", "--phase", "run",
                 "--profile", "calibration"])
    assert code == 1


def test_hotpot_pilot_requires_sealed_calibration_gate(tmp_path: Path, monkeypatch) -> None:
    dataset = tmp_path / "hotpot.json"
    workspace = tmp_path / "workspace"
    _dataset(dataset)
    prepare(workspace, dataset)
    monkeypatch.setenv("MINIMAX_API_KEY", "test-key")
    report = run_profile(workspace, "pilot", authorize_cost=True)
    assert report["execution_status"] == "failed"
    assert report["failure_codes"] == ["PREFLIGHT_GATE_FAILED"]
