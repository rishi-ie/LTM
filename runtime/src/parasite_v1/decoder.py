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
V18_DRAFT_REVISION = "parasite-v1-grounded-draft/1"
V18_VERIFY_REVISION = "parasite-v1-grounded-sentence-verification/1"
V18_DRAFT_SYSTEM = """Draft a natural answer using only the supplied exact claims and
excerpts. Return at most 16 sentences. Link every sentence to the claim IDs and evidence
IDs that completely support it. Prefer the exact claim wording when it already answers the
prompt, and do not add bare yes/no prefixes. Do not use general knowledge. Call
submit_grounded_draft once."""
V18_VERIFY_SYSTEM = """Independently verify every supplied draft sentence against only
its linked exact excerpts and the supplied user prompt. Approve a sentence only when every
factual assertion is fully entailed; harmless discourse markers do not add factual content.
First compare text literally: a sentence that byte-for-byte equals one of its linked exact
claim texts is fully grounded and must be approved. Then assess non-identical paraphrases.
Do not add or rewrite text. Partition every sentence ID between approved and rejected, then
call submit_sentence_verification once."""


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


def _v18_draft_tool() -> dict[str, Any]:
    return {"type": "function", "function": {"name": "submit_grounded_draft", "parameters": {
        "type": "object", "properties": {"sentences": {"type": "array", "maxItems": 16,
            "items": {"type": "object", "properties": {
                "sentence_id": {"type": "string"}, "text": {"type": "string"},
                "claim_ids": {"type": "array", "items": {"type": "string"}},
                "evidence_ids": {"type": "array", "items": {"type": "string"}},
            }, "required": ["sentence_id", "text", "claim_ids", "evidence_ids"]}}},
        "required": ["sentences"],
    }}}


def _v18_verify_tool() -> dict[str, Any]:
    return {"type": "function", "function": {"name": "submit_sentence_verification", "parameters": {
        "type": "object", "properties": {
            "approved_sentence_ids": {"type": "array", "items": {"type": "string"}},
            "rejected_sentence_ids": {"type": "array", "items": {"type": "string"}},
        }, "required": ["approved_sentence_ids", "rejected_sentence_ids"],
    }}}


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
            if root.revision in {"parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15", "parasite-root/vector-native-16", "parasite-root/vector-native-17", "parasite-root/vector-native-18"} else self._transport
        )

    @property
    def live_renderer(self) -> str:
        return f"{self.root.model.casefold()}/{'2' if self.root.revision.endswith('-18') else '1'}"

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

    def _arguments(
        self, response: dict[str, Any], tool_name: str = "submit_authorized_response",
    ) -> dict[str, Any]:
        if response.get("model") != self.root.model:
            raise ValueError("DECODER_MODEL_MISMATCH")
        try:
            calls = response["choices"][0]["message"]["tool_calls"]
            matches = [item for item in calls
                       if item["function"]["name"] == tool_name]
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

    def _seal_audit(self, record: dict[str, Any]) -> None:
        path = self.cache_dir / "audits" / f"{digest(record)}.json"
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
            temporary.write_text(canonical(record), encoding="utf-8")
            os.replace(temporary, path)

    def _v18_payload(
        self, system: str, user: dict[str, Any], tool: dict[str, Any], tool_name: str,
    ) -> dict[str, Any]:
        return {
            "model": self.root.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": canonical(user)}],
            "tools": [tool], "tool_choice": {"type": "tool", "name": tool_name},
            "temperature": 0.1, "top_p": 0.95,
            "max_completion_tokens": self.root.limit("maximum_model_tokens"),
            "thinking": {"type": "adaptive"},
        }

    @staticmethod
    def _validate_v18_draft(
        value: dict[str, Any], result: CanonicalGroundedResult,
    ) -> tuple[dict[str, Any], ...]:
        if set(value) != {"sentences"} or not isinstance(value["sentences"], list):
            raise ValueError("DECODER_DRAFT_SCHEMA_INVALID")
        if not 1 <= len(value["sentences"]) <= 16:
            raise ValueError("DECODER_SENTENCE_COUNT_INVALID")
        claims = {item.claim_id: item for item in result.claims}
        rows = []
        identifiers = set()
        used_evidence = set()
        for row in value["sentences"]:
            if not isinstance(row, dict) or set(row) != {
                "sentence_id", "text", "claim_ids", "evidence_ids",
            }:
                raise ValueError("DECODER_DRAFT_SCHEMA_INVALID")
            sentence_id, text = row["sentence_id"], row["text"]
            if not isinstance(sentence_id, str) or not sentence_id or sentence_id in identifiers:
                raise ValueError("DECODER_SENTENCE_ID_INVALID")
            if not isinstance(text, str) or not text.strip() or text != text.strip():
                raise ValueError("DECODER_SENTENCE_TEXT_INVALID")
            if not isinstance(row["claim_ids"], list) or not row["claim_ids"]:
                raise ValueError("DECODER_CLAIM_REQUIRED")
            linked = [claims.get(item) for item in row["claim_ids"]]
            if any(item is None for item in linked) or len(row["claim_ids"]) != len(set(row["claim_ids"])):
                raise ValueError("DECODER_CLAIM_UNAUTHORIZED")
            expected = {evidence for item in linked if item is not None for evidence in item.evidence_ids}
            if not isinstance(row["evidence_ids"], list) or set(row["evidence_ids"]) != expected:
                raise ValueError("DECODER_EVIDENCE_UNAUTHORIZED")
            identifiers.add(sentence_id)
            used_evidence.update(expected)
            rows.append(row)
        if used_evidence != set(result.selected_mumbranes):
            raise ValueError("DECODER_EVIDENCE_COVERAGE_INVALID")
        return tuple(rows)

    def _render_v18(
        self, result: CanonicalGroundedResult, prompt: PromptBoundary | None,
        policy: PolicyDecision | None,
    ) -> RenderedResponse:
        if result.disposition != "answer" or not result.claims:
            return self.fallback(result, "GROUNDED_ABSTENTION", policy=policy)
        api_key = os.environ.get("MINIMAX_API_KEY")
        if not api_key:
            return self.fallback(result, "DECODER_UNAVAILABLE", policy=policy)
        evidence = {item.claim_id: {
            "text": item.text, "evidence_ids": item.evidence_ids,
        } for item in result.claims}
        try:
            draft_response = self.transport(self._v18_payload(
                V18_DRAFT_SYSTEM,
                {"prompt": None if prompt is None else prompt.prompt_text,
                 "claims": evidence, "selected_evidence_ids": result.selected_mumbranes},
                _v18_draft_tool(), "submit_grounded_draft",
            ), api_key)
            draft_value = self._arguments(draft_response, "submit_grounded_draft")
            sentences = self._validate_v18_draft(draft_value, result)
            self._seal_audit({
                "revision": V18_DRAFT_REVISION, "value": draft_value,
                "response_id": draft_response.get("id"), "raw_response": draft_response,
                "api_key_stored": False,
            })
            verify_response = self.transport(self._v18_payload(
                V18_VERIFY_SYSTEM,
                {"prompt": None if prompt is None else prompt.prompt_text,
                 "sentences": [{**item, "exact_claim_text_match": any(
                     item["text"] == evidence[claim_id]["text"]
                     for claim_id in item["claim_ids"]
                 )} for item in sentences], "exact_claims": evidence,
                 "rules": {"exact_claim_text_match_requires_approval": True}},
                _v18_verify_tool(), "submit_sentence_verification",
            ), api_key)
            verify_value = self._arguments(verify_response, "submit_sentence_verification")
            self._seal_audit({
                "revision": V18_VERIFY_REVISION, "value": verify_value,
                "response_id": verify_response.get("id"), "raw_response": verify_response,
                "api_key_stored": False,
            })
            if set(verify_value) != {"approved_sentence_ids", "rejected_sentence_ids"}:
                raise ValueError("DECODER_VERIFICATION_SCHEMA_INVALID")
            approved, rejected = verify_value["approved_sentence_ids"], verify_value["rejected_sentence_ids"]
            expected_ids = {item["sentence_id"] for item in sentences}
            if (not isinstance(approved, list) or not isinstance(rejected, list)
                    or set(approved) & set(rejected)
                    or set(approved) | set(rejected) != expected_ids):
                raise ValueError("DECODER_VERIFICATION_PARTITION_INVALID")
            if rejected:
                raise ValueError("GROUNDING_VERIFICATION_REJECTED")
            return RenderedResponse(
                "answer", " ".join(item["text"] for item in sentences), self.live_renderer,
                tuple(item.claim_id for item in result.claims), result.selected_mumbranes, (),
            )
        except (RuntimeError, TypeError, ValueError) as exc:
            return self.fallback(result, "GROUNDING_VERIFICATION_FAILED", str(exc), policy=policy)

    def render(
        self, result: CanonicalGroundedResult, prompt: PromptBoundary | None = None,
        policy: PolicyDecision | None = None,
    ) -> RenderedResponse:
        if self.root.revision == "parasite-root/vector-native-18":
            return self._render_v18(result, prompt, policy)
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
                self._seal_audit(record)
                return self._realize(result, selected, self.live_renderer, policy=policy)
            except RuntimeError as exc:
                return self.fallback(result, str(exc))
            except (TypeError, ValueError) as exc:
                errors = (str(exc),)
                if attempt == 1:
                    return self.fallback(result, *errors)
        return self.fallback(result, "DECODER_UNAVAILABLE")
