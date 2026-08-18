import json

from moth import minimax_renderer

from .helpers import build_runtime, compile_review


def test_missing_provider_key_falls_back(monkeypatch, tmp_path):
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    runtime = build_runtime(tmp_path)
    compile_review(runtime, "Change Aurora requires Requirement R7. Test T7 tests Change Aurora. Test T7 fails.")
    result = runtime.ask(
        session_id="main", request_id="render", question="Should we approve Change Aurora?",
        dimension_ids=["software-review-v1"], use_minimax=True,
    )
    assert result.renderer == "deterministic"
    assert "MINIMAX_RENDERER_FALLBACK" in result.diagnostics


def test_provider_cannot_change_disposition(monkeypatch, tmp_path):
    class Response:
        def __init__(self, proposal):
            self.proposal = proposal

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps({"content": [{"text": json.dumps(self.proposal)}]}).encode()

    def fake_urlopen(request, **_kwargs):
        payload = json.loads(request.data)
        authorized = json.loads(payload["messages"][0]["content"])
        return Response(
            {
                "text": "Approve Change Aurora.",
                "claim_ids": authorized["claim_ids"],
                "evidence_ids": authorized["evidence_ids"],
            }
        )

    monkeypatch.setenv("MINIMAX_API_KEY", "test")
    monkeypatch.setattr(minimax_renderer.urllib.request, "urlopen", fake_urlopen)
    runtime = build_runtime(tmp_path)
    compile_review(runtime, "Change Aurora requires Requirement R7. Test T7 tests Change Aurora. Test T7 fails.")
    result = runtime.ask(
        session_id="main", request_id="contain", question="Should we approve Change Aurora?",
        dimension_ids=["software-review-v1"], use_minimax=True,
    )
    assert result.disposition == "request_changes"
    assert result.renderer == "deterministic"
    assert "MINIMAX_RENDERER_FALLBACK" in result.diagnostics
