from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

from parasite_v1 import QueryRequest
from parasite_v1.cli import (
    EXIT_ABSTAIN,
    EXIT_OK,
    EXIT_USAGE,
    _bootstrap,
    _social_response,
    chat,
    main,
)
from parasite_v1.contracts import (
    CanonicalGroundedResult,
    RenderedResponse,
    RootProgram,
    RuntimeAnswer,
)
from parasite_v1.qualify import (
    compiler_mumbrane,
    conversation_v2,
    conversation_v3,
    faults,
    offline,
    prepare,
    python_capability_live,
    quick,
    replay,
)

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"


class FakeRuntime:
    root = RootProgram.load(ROOT)

    def init(self, *_):
        return {"disposition": "initialized"}

    def ask(self, request: QueryRequest) -> RuntimeAnswer:
        result = CanonicalGroundedResult(
            "clarification_required", (), (), "PROMPT_TARGET_MISSING", (), (),
            0.0, 0.0, self.root.sha256, "g" * 64, request.prompt, "t" * 64,
            "o" * 64, "r" * 64,
        )
        response = RenderedResponse(
            result.disposition, result.abstention_reason or "", "canonical-fallback/1", (), (),
        )
        return RuntimeAnswer(result, response, result.generation_sha256, ())

    def close(self):
        return None


def test_cli_main_exit_codes(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(
        "parasite_v1.cli.ParasiteRuntime.open", lambda *_: FakeRuntime(),
    )
    assert main([
        "--workspace", str(tmp_path), "init", "--root", str(ROOT),
    ]) == EXIT_OK
    assert json.loads(capsys.readouterr().out)["disposition"] == "initialized"
    assert main([
        "--workspace", str(tmp_path), "ask", "--session", "s", "--request-id", "q",
        "--text", "Where?",
    ]) == EXIT_ABSTAIN
    assert main(["--workspace", str(tmp_path)]) == EXIT_USAGE


def test_module_help_subprocess() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "parasite_v1", "--help"],
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0
    assert "parasite-v1" in completed.stdout


def test_social_turns_are_deterministic_and_not_factual() -> None:
    assert _social_response("Hello!") == "Hello. What would you like to reason about?"
    assert _social_response("Who are you?").startswith("I'm Parasite v1")
    assert _social_response("What is the capital of France?") is None


def test_repository_launcher_is_executable() -> None:
    launcher = Path(__file__).resolve().parents[2] / "Parasite"
    completed = subprocess.run(
        [str(launcher), "--help"], check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0
    assert "parasite-v1" in completed.stdout


def test_chat_uses_plain_text_and_recovers_from_turn_failure() -> None:
    class RecoveringRuntime(FakeRuntime):
        calls = 0

        def ask(self, request: QueryRequest):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("COMPILER_UNAVAILABLE")
            return super().ask(request)

    lines = iter(("What is supported?", "Hello", "/exit"))
    output, diagnostics = io.StringIO(), io.StringIO()
    assert chat(
        RecoveringRuntime(), "main", input_fn=lambda _: next(lines),
        output=output, diagnostics=diagnostics,
    ) == EXIT_OK
    assert "Parasite> I couldn't complete that turn. [COMPILER_UNAVAILABLE]" in output.getvalue()
    assert "Parasite> Hello." in output.getvalue()
    assert "Parasite v1" in diagnostics.getvalue()


def test_bootstrap_atomically_publishes_and_refuses_partial_workspace(
    tmp_path, monkeypatch
) -> None:
    class BootstrapRuntime:
        def __init__(self, workspace: Path):
            self.workspace = workspace
            self.root = type("Root", (), {
                "tenant_id": "local", "reality_id": "default",
                "prior": staticmethod(lambda _tier: 1.0),
            })()

        def init(self, *_):
            (self.workspace / "roots").mkdir(parents=True)
            (self.workspace / "roots/root.json").write_text("{}", encoding="utf-8")
            (self.workspace / "catalog.sqlite3").write_bytes(b"fixture")

        def verify(self):
            return {"verified": True}

        def ingest(self, *_args, **_kwargs):
            return None

        def close(self):
            return None

    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    monkeypatch.setattr(
        "parasite_v1.cli.ParasiteRuntime.open", lambda workspace: BootstrapRuntime(workspace),
    )
    workspace = tmp_path / "new-workspace"
    _bootstrap(workspace)
    assert (workspace / "catalog.sqlite3").is_file()
    partial = tmp_path / "partial"
    partial.mkdir()
    try:
        _bootstrap(partial)
    except ValueError as exc:
        assert str(exc) == "WORKSPACE_PARTIAL_INITIALIZATION"
    else:
        raise AssertionError("partial workspace was accepted")


def test_offline_qualification_pipeline(tmp_path) -> None:
    assert prepare(tmp_path)["root_sha256"]
    fast = quick(tmp_path)
    assert fast["passed"] and fast["overall_status"] == "unverified_live"
    assert set(fast["components"]) == {"compiler", "decoder", "field", "optimizer", "runtime"}
    assert offline(tmp_path)["passed"]
    report = offline(tmp_path)
    assert report["metrics"]["optimizer_oracle_agreement"] == 1.0
    assert report["metrics"]["accepted_energy_increases"] == 0.0
    assert {item["status"] for item in report["cases"]} == {"working"}
    assert faults(tmp_path)["passed"]
    replay_report = replay(tmp_path)
    assert replay_report["passed"] and replay_report["replay_agreement"] == 1.0


def test_compiler_mumbrane_requires_explicit_live_authorization(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    report = compiler_mumbrane(tmp_path, authorize_cost=False)
    assert not report["passed"]
    assert report["execution_status"] == "failed"
    assert report["failure_codes"] == ["LIVE_COST_AUTHORIZATION_REQUIRED"]


def test_conversation_v2_requires_explicit_live_authorization(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    report = conversation_v2(tmp_path, authorize_cost=False)
    assert not report["passed"]
    assert report["failure_codes"] == ["LIVE_COST_AUTHORIZATION_REQUIRED"]


def test_conversation_v3_requires_explicit_live_authorization(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    report = conversation_v3(tmp_path, authorize_cost=False)
    assert not report["passed"]
    assert report["failure_codes"] == ["LIVE_COST_AUTHORIZATION_REQUIRED"]


def test_python_capability_requires_explicit_live_authorization(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    report = python_capability_live(tmp_path, authorize_cost=False)
    assert not report["passed"]
    assert report["execution_status"] == "failed"
    assert report["failure_codes"] == ["LIVE_COST_AUTHORIZATION_REQUIRED"]
