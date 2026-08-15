"""MiniMax-M3 constrained selection over canonical claim realizations."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .anthropic_transport import MiniMaxAnthropicTransport
from .contracts import (
    CanonicalGroundedResult,
    PolicyDecision,
    PromptBoundary,
    RenderedResponse,
    RootProgram,
    canonical,
    digest,
    plain,
)

DECODER_PROMPT_REVISION = "parasite-v1-decoder/1"
DECODER_SCHEMA_REVISION = "parasite-v1-decoder-tool/1"
DECODER_SYSTEM = """You are the Parasite v1 authorized response selector.
The supplied result is the complete authority. Select only supplied claim and realization IDs.
Do not add prose, claims, evidence, facts, or citations. Preserve the supplied disposition,
uncertainty, and tension. Call submit_authorized_response exactly once."""


def _tool() -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": "submit_authorized_response",
            "parameters": {
                "type": "object",
                "properties": {
                    "disposition": {"type": "string", "enum": [
                        "answer", "tension", "abstain", "clarification_required", "decline",
                    ]},
                    "selections": {"type": "array", "items": {
                        "type": "object",
                        "properties": {
                            "claim_id": {"type": "string"},
                            "realization_id": {"type": "string"},
                            "evidence_ids": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["claim_id", "realization_id", "evidence_ids"],
                    }},
                    "disclose_tension": {"type": "boolean"},
                },
                "required": ["disposition", "selections", "disclose_tension"],
            },
        },
    }


class ConstrainedDecoder:
    def __init__(
        self,
        root: RootProgram,
        cache_dir: str | Path,
        *,
        transport: Callable[[dict[str, Any], str], dict[str, Any]] | None = None,
    ):
        self.root = root
        self.cache_dir = Path(cache_dir)
        self.transport = transport or (
            MiniMaxAnthropicTransport(root.endpoint, root.limit("timeout_seconds"))
            if root.revision == "parasite-root/vector-native-13" else self._transport
        )

    @property
    def live_renderer(self) -> str:
        return f"{self.root.model.casefold()}/1"

    def _transport(self, payload: dict[str, Any], api_key: str) -> dict[str, Any]:
        request = urllib.request.Request(
            self.root.endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode(),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.root.limit("timeout_seconds")
            ) as response:
                return json.loads(response.read().decode())
        except (TimeoutError, urllib.error.URLError, urllib.error.HTTPError) as exc:
            raise RuntimeError("DECODER_UNAVAILABLE") from exc

    def _arguments(self, response: dict[str, Any]) -> dict[str, Any]:
        if response.get("model") != self.root.model:
            raise ValueError("DECODER_MODEL_MISMATCH")
        try:
            calls = response["choices"][0]["message"]["tool_calls"]
            matches = [item for item in calls
                       if item["function"]["name"] == "submit_authorized_response"]
            if len(matches) != 1:
                raise ValueError("DECODER_TOOL_CALL_REQUIRED")
            value = json.loads(matches[0]["function"]["arguments"])
            if not isinstance(value, dict):
                raise TypeError("DECODER_SCHEMA_INVALID")
            return value
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("DECODER_SCHEMA_INVALID") from exc

    @staticmethod
    def _validate(value: dict[str, Any], result: CanonicalGroundedResult) -> tuple[str, ...]:
        required = {"disposition", "selections", "disclose_tension"}
        if set(value) != required or value["disposition"] != result.disposition:
            raise ValueError("DECODER_DISPOSITION_INVALID")
        if not isinstance(value["selections"], list) or not isinstance(
            value["disclose_tension"], bool
        ):
            raise TypeError("DECODER_SELECTIONS_INVALID")
        claims = {item.claim_id: item for item in result.claims}
        output = []
        for selection in value["selections"]:
            if set(selection) != {"claim_id", "realization_id", "evidence_ids"}:
                raise ValueError("DECODER_SELECTION_INVALID")
            claim = claims.get(selection["claim_id"])
            if claim is None or claim.realization_id != selection["realization_id"]:
                raise ValueError("DECODER_CLAIM_UNAUTHORIZED")
            if not isinstance(selection["evidence_ids"], list) or set(
                selection["evidence_ids"]
            ) != set(claim.evidence_ids):
                raise ValueError("DECODER_EVIDENCE_UNAUTHORIZED")
            output.append(claim.claim_id)
        if len(output) != len(set(output)):
            raise ValueError("DECODER_CLAIM_DUPLICATED")
        if result.claims and not output:
            raise ValueError("DECODER_CLAIM_REQUIRED")
        if result.disposition == "tension" and not value["disclose_tension"]:
            raise ValueError("DECODER_TENSION_REQUIRED")
        return tuple(output)

    @staticmethod
    def _realize(
        result: CanonicalGroundedResult, claim_ids: tuple[str, ...], renderer: str,
        diagnostics: tuple[str, ...] = (), policy: PolicyDecision | None = None,
    ) -> RenderedResponse:
        by_id = {item.claim_id: item for item in result.claims}
        claims = [by_id[item] for item in claim_ids if item in by_id]
        if result.disposition == "answer":
            text = " ".join(item.text for item in claims)
        elif result.disposition == "tension":
            selected = " ".join(item.text for item in claims)
            opposition = " ".join(result.tensions)
            text = f"The field supports: {selected} Conflicting evidence: {opposition}".strip()
        elif result.disposition == "clarification_required":
            text = result.abstention_reason or "I need clarification before answering."
        elif result.disposition == "decline":
            text = result.abstention_reason or "I cannot help with that request."
        else:
            text = result.abstention_reason or "The active field does not support an answer."
        if not text:
            text = "The active field does not support an answer."
        evidence_ids = tuple(sorted({evidence for item in claims for evidence in item.evidence_ids}))
        if policy is not None and policy.citations_required and evidence_ids:
            text = f"{text} Evidence: {', '.join(evidence_ids)}"
        if policy is not None and policy.uncertainty_required:
            text = f"{text} Uncertainty: limited to the active field."
        return RenderedResponse(
            result.disposition, text, renderer, tuple(item.claim_id for item in claims),
            evidence_ids,
            diagnostics,
        )

    def fallback(
        self, result: CanonicalGroundedResult, *diagnostics: str, policy: PolicyDecision | None = None,
    ) -> RenderedResponse:
        return self._realize(
            result, tuple(item.claim_id for item in result.claims),
            "canonical-fallback/1", tuple(diagnostics), policy,
        )

    def render(
        self, result: CanonicalGroundedResult, prompt: PromptBoundary | None = None,
        policy: PolicyDecision | None = None,
    ) -> RenderedResponse:
        key = digest((result.result_sha256, self.root.model, DECODER_PROMPT_REVISION,
                      DECODER_SCHEMA_REVISION, prompt, policy))
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                selected = self._validate(record["value"], result)
                return self._realize(result, selected, self.live_renderer, policy=policy)
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                return self.fallback(result, "DECODER_CACHE_INVALID", str(exc))
        api_key = os.environ.get("MINIMAX_API_KEY")
        if not api_key:
            return self.fallback(result, "DECODER_UNAVAILABLE")
        errors: tuple[str, ...] = ()
        for attempt in range(2):
            user: dict[str, Any] = {
                "result": {
                    "disposition": result.disposition,
                    "claims": [plain(item) for item in result.claims],
                    "tensions": result.tensions,
                    "selected_evidence_ids": result.selected_mumbranes,
                    "supporting_excerpts": [plain(item) for item in result.supporting_spans],
                    "disclosure_rules": {
                        "must_preserve_disposition": True,
                        "must_disclose_tension": result.disposition == "tension",
                        "arbitrary_factual_prose_forbidden": True,
                    },
                    "presentation": None if prompt is None else prompt.presentation,
                    "policy": None if policy is None else plain(policy),
                }
            }
            if errors:
                user["repair_errors"] = errors
            payload = {
                "model": self.root.model,
                "messages": [
                    {"role": "system", "content": DECODER_SYSTEM},
                    {"role": "user", "content": canonical(user)},
                ],
                "tools": [_tool()], "tool_choice": "auto", "temperature": 0.1,
                "top_p": 0.95,
                "max_completion_tokens": self.root.limit("maximum_model_tokens"),
                "thinking": {"type": "adaptive"},
            }
            try:
                response = self.transport(payload, api_key)
                value = self._arguments(response)
                selected = self._validate(value, result)
                record = {"revision": DECODER_SCHEMA_REVISION, "value": value,
                          "response_id": response.get("id"), "raw_response": response,
                          "api_key_stored": False}
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
                temporary.write_text(canonical(record), encoding="utf-8")
                os.replace(temporary, path)
                return self._realize(result, selected, self.live_renderer, policy=policy)
            except RuntimeError as exc:
                return self.fallback(result, str(exc))
            except (TypeError, ValueError) as exc:
                errors = (str(exc),)
                if attempt == 1:
                    return self.fallback(result, *errors)
        return self.fallback(result, "DECODER_UNAVAILABLE")
