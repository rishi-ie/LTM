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
ROOT_V14 = Path(__file__).resolve().parents[1] / "config" / "root-v14.json"
ROOT_V15 = Path(__file__).resolve().parents[1] / "config" / "root-v15.json"
ROOT_V16 = Path(__file__).resolve().parents[1] / "config" / "root-v16.json"
ROOT_V17 = Path(__file__).resolve().parents[1] / "config" / "root-v17.json"
ROOT_V18 = Path(__file__).resolve().parents[1] / "config" / "root-v18.json"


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


def test_v18_open_semantic_runtime_answers_opaque_prose_and_replays(
    tmp_path, monkeypatch,
) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def uniform_encoder(texts: list[str]) -> np.ndarray:
        values = np.zeros((len(texts), 384), dtype=np.float32)
        values[:, 0] = 1.0
        return values

    def v18_response(tool: str, value: dict) -> dict:
        return {"model": "MiniMax-M2.7", "id": tool, "choices": [{"message": {
            "tool_calls": [{"function": {"name": tool, "arguments": json.dumps(value)}}]
        }}]}

    def compiler_transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        if tool == "submit_segment_semantics":
            return v18_response(tool, {"relations": []})
        return v18_response(tool, {
            "start_texts": ["garden"], "goal_texts": ["What"],
            "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
            "presentation": "brief", "intent": "grounded_question",
            "answer_type": "text", "goal_mode": "open",
        })

    def decoder_transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        if tool == "submit_grounded_draft":
            body = json.loads(payload["messages"][1]["content"])
            claim_id, claim = next(iter(body["claims"].items()))
            return v18_response(tool, {"sentences": [{
                "sentence_id": "s1", "text": claim["text"],
                "claim_ids": [claim_id], "evidence_ids": claim["evidence_ids"],
            }]})
        return v18_response(tool, {
            "approved_sentence_ids": ["s1"], "rejected_sentence_ids": [],
        })

    runtime = ParasiteRuntime.open(
        tmp_path, encoder=uniform_encoder, compiler_transport=compiler_transport,
        decoder_transport=decoder_transport,
    )
    runtime.init(ROOT_V18)
    text = "Rain made the garden fragrant."
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="prose",
        tier="weight", text=text,
    ), idempotency_key="v18:prose")
    answer = runtime.ask(QueryRequest(
        "local", "default", "v18", "v18:turn", "What made the garden fragrant?",
    ))
    assert answer.canonical.disposition == "answer"
    assert answer.canonical.claims[0].text == text
    assert answer.response.response_text == text
    assert answer.response.renderer == "minimax-m2.7/2"
    assert runtime.replay(answer.canonical.result_sha256)["verified"]
    assert not (tmp_path / "compiler-cache" / "responses").exists()
    assert not (tmp_path / "decoder-cache" / "responses").exists()
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="v18-policy",
        tier="primary", text="Prefer primary evidence by factor 1.5.",
        kind="reasoning_policy",
    ), idempotency_key="v18:policy")
    runtime.retract("v18-policy", idempotency_key="v18:policy:retract")
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="prose-after-policy",
        tier="weight", text="The stone path remained cool.",
    ), idempotency_key="v18:after-policy")
    runtime.close()

    restarted = ParasiteRuntime.open(tmp_path, encoder=uniform_encoder)
    assert restarted.verify()["verified"]
    assert restarted.replay(answer.canonical.result_sha256)["verified"]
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


def test_v14_open_goal_reaches_a_grounded_terminal(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def open_encoder(texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            row = np.zeros(384, dtype=np.float32)
            matches = __import__("re").findall(r"node-(\d+)", text)
            row[int(matches[-1]) if matches else (3 if "Who" in text else 100)] = 1.0
            rows.append(row)
        return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)

    def m27(tool: str, value: dict) -> dict:
        result = response(tool, value)
        result["model"] = "MiniMax-M2.7"
        return result

    def transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        body = json.loads(payload["messages"][1]["content"])
        if tool == "submit_prompt_semantics":
            return m27(tool, {"start_texts": ["node-0"], "goal_texts": ["Who"],
                              "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
                              "presentation": "brief", "answer_type": "entity",
                              "intent": "grounded_question", "goal_mode": "open"})
        relations = []
        for index, item in enumerate(body["segments"]):
            nodes = __import__("re").findall(r"node-\d+", item["text"])
            if len(nodes) >= 2:
                relations.append({"segment_id": f"s{index}", "from_text": nodes[0],
                                  "from_occurrence": 0, "to_text": nodes[1], "to_occurrence": 0,
                                  "relation_family": "conditional", "polarity": "positive",
                                  "modality": "conditional", "quotation": False})
        return m27(tool, {"relations": relations})

    runtime = ParasiteRuntime.open(tmp_path, encoder=open_encoder, compiler_transport=transport,
                                   decoder_transport=lambda *_: m27("submit_authorized_response", {
                                       "disposition": "answer", "selections": [], "disclose_tension": False,
                                   }))
    runtime.init(ROOT_V14)
    for index in range(3):
        runtime.ingest(SourceEnvelope.from_text(tenant_id="local", reality_id="default", source_id=f"v14:{index}",
                                                tier="weight", text=f"When node-{index} occurs, node-{index + 1} follows."),
                       idempotency_key=f"v14:{index}")
    answer = runtime.ask(QueryRequest("local", "default", "v14", "v14:open", "Who follows node-0?"))
    assert answer.canonical.disposition == "answer", answer.canonical.abstention_reason
    assert len(answer.canonical.selected_mumbranes) == 3
    assert answer.canonical.claims[0].text == "node-3"
    assert runtime.replay(answer.canonical.result_sha256)["verified"]
    runtime.close()


def test_v15_full_field_bypasses_minimap_but_records_field_selection(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def m27(tool: str, value: dict) -> dict:
        result = response(tool, value)
        result["model"] = "MiniMax-M2.7"
        return result

    def transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        body = json.loads(payload["messages"][1]["content"])
        if tool == "submit_prompt_semantics":
            return m27(tool, {"start_texts": ["node-0"], "goal_texts": ["Who"],
                              "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
                              "presentation": "brief", "answer_type": "entity",
                              "intent": "grounded_question", "goal_mode": "open",
                              "relation_cues": ["follows"]})
        if tool == "submit_entity_links":
            return m27(tool, {"links": []})
        if tool == "resolve_prompt_anchors":
            return m27(tool, {"links": []})
        relations = []
        for index, item in enumerate(body["segments"]):
            nodes = __import__("re").findall(r"node-\d+", item["text"])
            if len(nodes) >= 2:
                relations.append({"segment_id": f"s{index}", "from_text": nodes[0], "from_occurrence": 0,
                                  "to_text": nodes[1], "to_occurrence": 0, "relation_text": "follows",
                                  "relation_occurrence": 0, "from_type": "other", "to_type": "other",
                                  "relation_family": "conditional", "polarity": "positive",
                                  "modality": "conditional", "quotation": False})
        return m27(tool, {"relations": relations})

    runtime = ParasiteRuntime.open(tmp_path, encoder=encoder, compiler_transport=transport,
                                   decoder_transport=lambda *_: m27("submit_authorized_response", {
                                       "disposition": "answer", "selections": [], "disclose_tension": False,
                                   }), field_selection="full_field")
    runtime.init(ROOT_V15)
    runtime.ingest(SourceEnvelope.from_text(tenant_id="local", reality_id="default", source_id="v15:field",
                                            tier="weight", text="When node-0 occurs, node-1 follows."),
                   idempotency_key="v15:field")
    answer = runtime.ask(QueryRequest("local", "default", "v15", "v15:full", "Who follows node-0?"))
    observed = observation_snapshot(tmp_path, "v15:full")
    assert any(event["stage"] == "field_selected" and event["payload"]["mode"] == "full_field"
               for event in observed["events"])
    assert not any(event["stage"] == "minimap_built" for event in observed["events"])
    assert answer.generation_sha256
    runtime.close()


def test_v16_uniform_full_field_answers_and_abstains(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")
    names = {"Artemis": 0, "Borealis": 1, "Cinder": 2, "Quartz": 3, "Violet": 4}

    def semantic_encoder(texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            row = np.zeros(384, dtype=np.float32)
            exact = names.get(text)
            if exact is not None:
                row[exact] = 1.0
            elif text == "causes" or "cause" in text.casefold():
                row[10] = 1.0
            else:
                row[20] = 1.0
            rows.append(row)
        return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)

    def m27(tool: str, value: dict) -> dict:
        result = response(tool, value)
        result["model"] = "MiniMax-M2.7"
        return result

    def v16_transport(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        body = json.loads(payload["messages"][1]["content"])
        if tool == "submit_prompt_semantics":
            goal = "Violet" if "Violet" in body["text"] else "Cinder"
            return m27(tool, {
                "start_texts": ["Artemis"], "goal_texts": [goal],
                "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
                "presentation": "brief", "intent": "grounded_question",
                "answer_type": "boolean", "goal_mode": "explicit",
            })
        relations = []
        for index, item in enumerate(body["segments"]):
            matches = [name for name in names if name in item["text"]]
            if len(matches) == 2:
                relations.append({
                    "segment_id": f"s{index}", "from_text": matches[0],
                    "from_occurrence": 7 if matches[0] == "Quartz" else 0,
                    "to_text": matches[1],
                    "to_occurrence": 14 if matches[0] == "Quartz" else 0,
                    "relation_text": "causes",
                    "relation_occurrence": 7 if matches[0] == "Quartz" else 0,
                    "polarity": "positive", "modality": "asserted", "quotation": False,
                })
        return m27(tool, {"relations": relations})

    runtime = ParasiteRuntime.open(
        tmp_path, encoder=semantic_encoder, compiler_transport=v16_transport,
        decoder_transport=lambda *_: m27("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT_V16)
    runtime.ingest(SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="v16:field", tier="weight",
        text="Artemis causes Borealis. Borealis causes Cinder. Quartz causes Violet.",
    ), idempotency_key="v16:field")
    answered = runtime.ask(QueryRequest(
        "local", "default", "v16", "v16:answer",
        "Does Artemis ultimately cause Cinder?",
    ))
    missing = runtime.ask(QueryRequest(
        "local", "default", "v16", "v16:missing",
        "Does Artemis ultimately cause Violet?",
    ))
    observed = observation_snapshot(tmp_path, "v16:answer")
    assert answered.canonical.disposition == "answer"
    assert answered.canonical.claims[0].text == "Cinder"
    assert len(answered.canonical.selected_mumbranes) == 2
    assert missing.canonical.disposition == "abstain"
    assert any(event["stage"] == "field_selected" for event in observed["events"])
    assert not any(event["stage"] == "minimap_built" for event in observed["events"])
    generation = json.loads((tmp_path / "generations" / answered.generation_sha256 / "manifest.json").read_text())
    assert generation.get("alias_sha256") is None
    runtime.close()


def test_v17_reasoning_policy_changes_runtime_latent_selection(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("MINIMAX_API_KEY", "fixture")

    def semantic_encoder(texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            row = np.zeros(384, dtype=np.float32)
            row[{"Artemis": 0, "Cinder": 1}.get(text, 10)] = 1.0
            rows.append(row)
        return np.stack(rows) if rows else np.zeros((0, 384), dtype=np.float32)

    def m27(tool: str, value: dict) -> dict:
        result = response(tool, value)
        result["model"] = "MiniMax-M2.7"
        return result

    def transport_v17(payload, _key):
        tool = payload["tools"][0]["function"]["name"]
        if tool == "submit_prompt_semantics":
            return m27(tool, {
                "start_texts": ["Artemis"], "goal_texts": ["Cinder"],
                "assertion_texts": [], "preference_texts": [], "confidence": 1.0,
                "presentation": "brief", "intent": "grounded_question",
                "answer_type": "boolean", "goal_mode": "explicit",
            })
        return m27(tool, {"relations": [{
            "segment_id": "s0", "from_text": "Artemis", "from_occurrence": 0,
            "to_text": "Cinder", "to_occurrence": 0,
            "relation_text": "causes", "relation_occurrence": 0,
            "polarity": "positive", "modality": "asserted", "quotation": False,
        }]})

    runtime = ParasiteRuntime.open(
        tmp_path, encoder=semantic_encoder, compiler_transport=transport_v17,
        decoder_transport=lambda *_: m27("submit_authorized_response", {
            "disposition": "answer", "selections": [], "disclose_tension": False,
        }),
    )
    runtime.init(ROOT_V17)
    for tier in ("primary", "weight"):
        runtime.ingest(SourceEnvelope.from_text(
            tenant_id="local", reality_id="default", source_id=f"v17:{tier}",
            tier=tier, text="Artemis causes Cinder.",
        ), idempotency_key=f"v17:{tier}")
    baseline = runtime.ask(QueryRequest(
        "local", "default", "v17", "v17:baseline", "Does Artemis cause Cinder?",
    ))
    policy = SourceEnvelope.from_text(
        tenant_id="local", reality_id="default", source_id="v17:policy", tier="primary",
        text="Prefer primary evidence by factor 1.5.", kind="reasoning_policy",
    )
    runtime.ingest(policy, idempotency_key="v17:policy")
    conditioned = runtime.ask(QueryRequest(
        "local", "default", "v17", "v17:conditioned", "Does Artemis cause Cinder?",
    ))
    selected = {item.mumbrane_id: item for item in runtime.store.pin("v17")[1]}
    assert baseline.canonical.disposition == "abstain"
    assert conditioned.canonical.disposition == "answer"
    assert selected[conditioned.canonical.selected_mumbranes[0]].tier == "primary"
    assert conditioned.canonical.reasoning_policy_ids
    assert conditioned.canonical.policy_energy < 0.0
    assert dict(conditioned.trace)["reasoning_policy_sha256"]
    assert runtime.replay(conditioned.canonical.result_sha256)["verified"]
    runtime.retract("v17:policy", idempotency_key="v17:policy:retract")
    restored = runtime.ask(QueryRequest(
        "local", "default", "v17", "v17:restored", "Does Artemis cause Cinder?",
    ))
    assert restored.canonical.disposition == "abstain"
    assert restored.canonical.reasoning_policy_ids == ()
    runtime.close()
