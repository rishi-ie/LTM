from __future__ import annotations

import json
import queue
import threading
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

from test_runtime import ROOT, encoder, response, transport

from parasite_v1 import ParasiteRuntime, QueryRequest, SourceEnvelope
from parasite_v1.panel import PanelData, make_server


def _workspace(path: Path, monkeypatch) -> str:
    monkeypatch.setenv("MINIMAX_API_KEY", "panel-secret-fixture")
    runtime = ParasiteRuntime.open(
        path, encoder=encoder, compiler_transport=transport,
        decoder_transport=lambda *_: response("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT)
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="panel-source",
        tier="weight", text="A leads B.",
    ), idempotency_key="panel:ingest")
    answer = runtime.ask(QueryRequest(
        "local", "default", "main", "panel:request", "A to B?",
    ))
    runtime.close()
    return answer.canonical.result_sha256


def test_panel_read_model_is_allowlisted_and_tracks_requests(tmp_path, monkeypatch) -> None:
    result_sha256 = _workspace(tmp_path, monkeypatch)
    panel = PanelData(tmp_path, "main")
    try:
        status = panel.status()
        assert status["verified"] and status["mumbrane_count"] == 1
        field = panel.field({"request_id": ["panel:request"], "limit": ["10"]})
        assert field["total"] == 1
        assert "content" not in field["mumbranes"][0]
        assert field["mumbranes"][0]["vector_dimensions"]["content"] == 384
        request = panel.request("panel:request")
        assert request["result_sha256"] == result_sha256
        source = panel.source("panel-source")
        assert source["text"] == "A leads B."
        assert "panel-secret-fixture" not in json.dumps((status, field, request, source))
    finally:
        panel.close()


def test_panel_http_is_loopback_read_only_and_returns_security_headers(
    tmp_path, monkeypatch
) -> None:
    _workspace(tmp_path, monkeypatch)
    ready: queue.Queue = queue.Queue()

    def run() -> None:
        server, data = make_server(tmp_path, "main", 0)
        ready.put(server)
        try:
            server.serve_forever()
        finally:
            server.server_close()
            data.close()

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    server = ready.get(timeout=5)
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urllib.request.urlopen(f"{base}/", timeout=5) as response_value:
            assert "Parasite v1 Control Panel" in response_value.read().decode()
            assert response_value.headers["X-Frame-Options"] == "DENY"
        with urllib.request.urlopen(f"{base}/api/status", timeout=5) as response_value:
            assert json.load(response_value)["revision"] == "parasite-panel/1"
        bodies = []
        for path in (
            "/api/field?limit=10",
            "/api/requests",
            f"/api/requests/{quote('panel:request')}",
            "/api/sources/panel-source",
        ):
            with urllib.request.urlopen(base + path, timeout=5) as response_value:
                bodies.append(response_value.read().decode())
        assert all("panel-secret-fixture" not in body for body in bodies)
        assert json.loads(bodies[0])["total"] == 1
        assert json.loads(bodies[2])["request_id"] == "panel:request"
        assert json.loads(bodies[3])["source"]["source_id"] == "panel-source"
        try:
            urllib.request.urlopen(f"{base}/api/unknown", timeout=5)
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
            assert json.load(exc)["error"] == "PANEL_ROUTE_NOT_FOUND"
        else:
            raise AssertionError("unknown panel route was accepted")
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"{base}/api/status", data=b"{}", method="POST",
            ), timeout=5)
        except urllib.error.HTTPError as exc:
            assert exc.code == 501
        else:
            raise AssertionError("panel accepted a mutation request")
    finally:
        server.shutdown()
        thread.join(timeout=5)
