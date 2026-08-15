from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from parasite_v1 import ParasiteRuntime, QueryRequest, SourceEnvelope
from parasite_v1.observations import snapshot as observation_snapshot

ROOT = Path(__file__).resolve().parents[1] / "config" / "root-v1.json"
ROOT_V3 = Path(__file__).resolve().parents[1] / "config" / "root-v3.json"
ROOT_V4 = Path(__file__).resolve().parents[1] / "config" / "root-v4.json"
ROOT_V13 = Path(__file__).resolve().parents[1] / "config" / "root-v13.json"


def encoder(texts: list[str]) -> np.ndarray:
    rows = []
    for text in texts:
        value = np.zeros(384, dtype=np.float32)
        token = text.strip().strip(".?!").split()[-1]
        value[ord(token[0]) % 384] = 1.0
        rows.append(value)
    return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)


def response(tool: str, value: dict) -> dict:
    return {"model": "MiniMax-M3", "id": "fixture", "choices": [{"message": {
        "tool_calls": [{"function": {"name": tool, "arguments": json.dumps(value)}}]
    }}]}


def transport(payload, _key):
    tool = payload["tools"][0]["function"]["name"]
    text = json.loads(payload["messages"][1]["content"])["text"]
    if tool == "submit_prompt_boundary":
        return response(tool, {
            "start_spans": [{"start": 0, "end": 1, "text": "A"}],
            "goal_spans": [{"start": len(text) - 2, "end": len(text) - 1, "text": "D"}],
            "constraints": [], "scope_id": "global", "requested_time": None,
            "policy_ids": [], "presentation": "brief",
            "assertions": [], "preferences": [],
        })
    left, right = text[0], text[-2]
    return response(tool, {"segments": [{
        "segment": {"start": 0, "end": len(text), "text": text},
        "inbound": [{"start": 0, "end": 1, "text": left}],
        "outbound": [{"start": len(text) - 2, "end": len(text) - 1, "text": right}],
        "context": [], "polarity": "positive", "modality": "asserted",
        "confidence": 1.0,
    }]})


def test_runtime_end_to_end_restart_and_idempotency(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    runtime = ParasiteRuntime.open(
        tmp_path, encoder=encoder, compiler_transport=transport,
        decoder_transport=lambda *_: response("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT)
    for index, text in enumerate(("A leads B.", "B leads C.", "C leads D.")):
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id=f"doc:{index}",
            tier="weight", text=text,
        ), idempotency_key=f"ingest:{index}")
    request = QueryRequest("local", "default", "session:1", "turn:1", "A to D?")
    first = runtime.ask(request)
    second = runtime.ask(request)
    assert first.canonical.result_sha256 == second.canonical.result_sha256
    assert first.canonical.disposition == "answer"
    assert first.response.renderer == "canonical-fallback/1"
    runtime.close()

    restarted = ParasiteRuntime.open(tmp_path, encoder=encoder)
    assert restarted.replay(first.canonical.result_sha256)["verified"]
    restarted.close()


def test_workspace_artifacts_survive_atomic_directory_publication(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    temporary, published = tmp_path / ".temporary", tmp_path / "published"
    runtime = ParasiteRuntime.open(
        temporary, encoder=encoder, compiler_transport=transport,
        decoder_transport=lambda *_: response("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT)
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="relocated",
        tier="weight", text="A leads B.",
    ), idempotency_key="relocated:ingest")
    answer = runtime.ask(QueryRequest(
        "local", "default", "relocated", "relocated:turn", "A to B?",
    ))
    runtime.close()
    temporary.rename(published)

    reopened = ParasiteRuntime.open(published, encoder=encoder)
    verification = reopened.verify()
    assert verification["verified"], verification
    assert reopened.store.pin("relocated")[1][0].source_id == "relocated"
    assert reopened.replay(answer.canonical.result_sha256)["verified"]
    reopened.close()


def test_failed_prompt_compiler_does_not_mutate_secondary(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    runtime = ParasiteRuntime.open(tmp_path, encoder=encoder)
    runtime.init(ROOT)
    before = runtime.inspect("session:1")["active_generation"]
    answer = runtime.ask(QueryRequest(
        "local", "default", "session:1", "turn:failure", "I live here. Where?",
    ))
    assert answer.canonical.disposition == "clarification_required"
    assert runtime.inspect("session:1")["active_generation"] == before
    assert runtime.inspect("session:1")["session_sources"] == 0
    runtime.close()


def test_v3_same_turn_secondary_is_session_scoped_and_clearable(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def identity_encoder(texts: list[str]) -> np.ndarray:
        values = []
        for text in texts:
            row = np.zeros(384, dtype=np.float32)
            marker = "violet" if "violet" in text.casefold() else "indigo"
            row[0 if marker == "violet" else 1] = 1.0
            values.append(row)
        return np.stack(values) if values else np.zeros((0, 384), dtype=np.float32)

    def v3_transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        body = json.loads(payload["messages"][1]["content"])
        if tool == "submit_prompt_semantics":
            text = body["text"]
            if text.startswith("I assert that"):
                return response(tool, {
                    "start_texts": ["Given condition violet is present, what state follows?"],
                    "goal_texts": ["state indigo follows"],
                    "assertion_texts": ["if condition violet is present, state indigo follows"],
                    "preference_texts": ["I prefer brief answers."],
                    "confidence": 0.92, "presentation": "brief",
                })
            return response(tool, {
                "start_texts": [text], "goal_texts": ["what state follows?"],
                "assertion_texts": [], "preference_texts": [],
                "confidence": 0.99, "presentation": "brief",
            })
        records = body["segments"]
        output = []
        for item in records:
            relations = []
            if "condition violet" in item["text"]:
                relations.append({
                    "inbound_texts": [item["text"]], "outbound_texts": [item["text"]],
                    "context_texts": [], "relation_family": "conditional",
                    "polarity": "positive", "modality": "conditional",
                    "quotation": False, "confidence": 0.99, "ambiguity": "none",
                    "identity_candidate_texts": ["condition violet", "state indigo"],
                    "notes": [],
                })
            output.append({"segment_id": item["segment_id"], "relations": relations})
        return response(tool, {"segments": output})

    runtime = ParasiteRuntime.open(
        tmp_path, encoder=identity_encoder, compiler_transport=v3_transport,
        decoder_transport=lambda *_: response("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT_V3)
    prompt = (
        "I assert that if condition violet is present, state indigo follows. "
        "I prefer brief answers. Given condition violet is present, what state follows?"
    )
    own = runtime.ask(QueryRequest("local", "default", "owner", "v3:own", prompt))
    assert own.canonical.disposition == "answer"
    assert ("state", "secondary_committed") in own.trace
    assert {item["evidence_kind"] for item in runtime.evidence("owner")} == {
        "assertion", "preference",
    }
    other = runtime.ask(QueryRequest(
        "local", "default", "other", "v3:other",
        "Given condition violet is present, what state follows?",
    ))
    assert other.canonical.disposition == "abstain"
    runtime.clear_session("owner", idempotency_key="clear:v3")
    cleared = runtime.ask(QueryRequest(
        "local", "default", "owner", "v3:cleared",
        "Given condition violet is present, what state follows?",
    ))
    assert cleared.canonical.disposition == "abstain"
    runtime.close()


def test_v4_runtime_answers_eight_hops_and_persists_two_checkpoints(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def chain_encoder(texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            row = np.zeros(384, dtype=np.float32)
            matches = [int(value) for value in __import__("re").findall(r"k(\d+)", text)]
            row[matches[-1] if matches else 31] = 1.0
            rows.append(row)
        return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)

    def chain_transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        body = json.loads(payload["messages"][1]["content"])
        if tool == "submit_prompt_semantics":
            text = body["text"]
            return response(tool, {
                "start_texts": [text.split(",", 1)[0]],
                "goal_texts": [text.rsplit(" ", 1)[-1].rstrip("?")],
                "assertion_texts": [], "preference_texts": [],
                "confidence": 0.99, "presentation": "brief",
            })
        output = []
        for item in body["segments"]:
            matches = __import__("re").findall(r"k\d+", item["text"])
            output.append({"segment_id": item["segment_id"], "relations": [{
                "inbound_texts": [item["text"]], "outbound_texts": [item["text"]],
                "context_texts": [], "relation_family": "conditional",
                "polarity": "positive", "modality": "conditional", "quotation": False,
                "confidence": 0.99, "ambiguity": "none",
                "identity_candidate_texts": matches, "notes": [],
            }]})
        return response(tool, {"segments": output})

    runtime = ParasiteRuntime.open(
        tmp_path, encoder=chain_encoder, compiler_transport=chain_transport,
        decoder_transport=lambda *_: response("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT_V4)
    for index in range(8):
        text = f"If k{index} is present, k{index + 1} follows."
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id=f"v4:{index}",
            tier="weight", text=text,
        ), idempotency_key=f"v4:ingest:{index}")
    request = QueryRequest("local", "default", "frontier", "v4:eight", "Given k0, what reaches k8?")
    answer = runtime.ask(request)
    assert answer.canonical.disposition == "answer", (
        answer.canonical.abstention_reason, answer.trace,
    )
    assert len(answer.canonical.selected_mumbranes) == 8
    assert len(runtime.store.frontier_checkpoints(request.request_id)) == 2
    assert runtime.ask(request).canonical.result_sha256 == answer.canonical.result_sha256
    runtime.close()


def test_v13_minimap_projected_flow_and_request_local_proposals(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def identity_encoder(texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            row = np.zeros(384, dtype=np.float32)
            matches = __import__("re").findall(r"node-(\d+)", text)
            row[int(matches[-1]) if matches else 100] = 1.0
            rows.append(row)
        return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)

    def v13_response(tool: str, value: dict) -> dict:
        result = response(tool, value)
        result["model"] = "MiniMax-M2.7"
        return result

    def v13_transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        body = json.loads(payload["messages"][1]["content"])
        if tool == "submit_prompt_semantics":
            return v13_response(tool, {
                "start_texts": ["node-0"], "goal_texts": ["node-3"],
                "assertion_texts": ["I assert this only for this request."],
                "preference_texts": [], "confidence": 0.99, "presentation": "brief",
                "answer_type": "entity", "intent": "grounded_question",
            })
        relations = []
        for segment_index, item in enumerate(body["segments"]):
            matches = __import__("re").findall(r"node-\d+", item["text"])
            if len(matches) >= 2:
                relations.append({
                    "segment_id": f"s{segment_index}", "from_text": matches[0],
                    "from_occurrence": 0, "to_text": matches[1], "to_occurrence": 0,
                    "relation_family": "conditional", "polarity": "positive",
                    "modality": "conditional", "quotation": False,
                })
        return v13_response(tool, {"relations": relations})

    runtime = ParasiteRuntime.open(
        tmp_path, encoder=identity_encoder, compiler_transport=v13_transport,
        decoder_transport=lambda *_: v13_response("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT_V13)
    for index in range(3):
        text = f"Evidence {index}\nWhen node-{index} occurs, node-{index + 1} follows."
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id=f"v13:{index}",
            tier="weight", text=text, document_anchor_text=f"Evidence {index}",
        ), idempotency_key=f"v13:{index}")
    before = runtime.inspect("v13-session")["active_generation"]
    answer = runtime.ask(QueryRequest(
        "local", "default", "v13-session", "v13:question",
        "I assert this only for this request. Given node-0, what reaches node-3?",
    ))
    assert answer.canonical.disposition == "answer", answer.canonical.abstention_reason
    assert len(answer.canonical.selected_mumbranes) == 3
    assert any(key == "minimap_sha256" for key, _ in answer.trace)
    assert ("secondary_proposals_request_local", 1) in answer.trace
    assert runtime.inspect("v13-session")["active_generation"] == before
    assert runtime.inspect("v13-session")["session_sources"] == 0
    assert runtime.replay(answer.canonical.result_sha256)["verified"]
    observed = observation_snapshot(tmp_path, "v13:question")
    assert observed["timeline"] == (
        "reserved", "prompt_compiled", "field_pinned", "prompt_aligned",
        "minimap_built", "problem_built", "optimized", "verified", "fallback",
        "completed",
    )
    assert observed["snapshot"]["selected_mumbrane_ids"] == list(
        answer.canonical.selected_mumbranes
    )
    assert observed["snapshot"]["optimizer_oracle_agreement"] is True
    assert len(observed["snapshot"]["optimizer"]["phase_activations"]) == 3
    runtime.close()
