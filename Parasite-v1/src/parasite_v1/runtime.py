"""Transactional orchestration for the Parasite v1 candidate runtime."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Self

import numpy as np

from .compiler import SemanticCompiler
from .contracts import (
    CanonicalClaim,
    CanonicalGroundedResult,
    FrontierState,
    FrontierWindowResult,
    MutationReceipt,
    PolicyDecision,
    QueryRequest,
    RenderedResponse,
    RequestField,
    RootProgram,
    RuntimeAnswer,
    SourceEnvelope,
    SourceSpan,
    canonical,
    digest,
    plain,
)
from .decoder import ConstrainedDecoder
from .field import FieldStore
from .frontier import (
    _semantic_goal_key,
    align_prompt_mumbranes,
    optimize_frontier,
    verify_frontier_independent,
)
from .minimap import MinimapFieldStore, build_minimap
from .observations import record as record_observation
from .optimizer import build_problem, optimize
from .policy import decide
from .verifier import verify_independent


def _span(value: dict[str, Any]) -> SourceSpan:
    return SourceSpan(
        int(value["char_start"]), int(value["char_end"]),
        int(value["byte_start"]), int(value["byte_end"]), str(value["text"]),
    )


def _grounded_result(value: dict[str, Any]) -> CanonicalGroundedResult:
    return CanonicalGroundedResult(
        str(value["disposition"]),
        tuple(CanonicalClaim(
            str(item["claim_id"]), str(item["realization_id"]), str(item["text"]),
            tuple(item["evidence_ids"]),
        ) for item in value["claims"]),
        tuple(value["tensions"]), value["abstention_reason"],
        tuple(value["selected_mumbranes"]),
        tuple(_span(item) for item in value["supporting_spans"]),
        float(value["energy"]), float(value["margin"]), str(value["root_sha256"]),
        str(value["generation_sha256"]), str(value["request_sha256"]),
        str(value["optimizer_trace_sha256"]), str(value["oracle_sha256"]),
        str(value["result_sha256"]),
    )


def _rendered(value: dict[str, Any]) -> RenderedResponse:
    return RenderedResponse(
        str(value["disposition"]), str(value["response_text"]), str(value["renderer"]),
        tuple(value["claim_ids"]), tuple(value["evidence_ids"]),
        tuple(value.get("diagnostics", ())),
    )


def _answer(value: dict[str, Any]) -> RuntimeAnswer:
    return RuntimeAnswer(
        _grounded_result(value["canonical"]), _rendered(value["response"]),
        str(value["generation_sha256"]),
        tuple((str(key), item) for key, item in value.get("trace", ())),
    )


class ParasiteRuntime:
    """Public local API for one frozen Root and its immutable generations."""

    def __init__(
        self,
        workspace: str | Path,
        *,
        encoder: Any = None,
        compiler_transport: Any = None,
        decoder_transport: Any = None,
    ):
        self.workspace = Path(workspace).resolve()
        self.store = FieldStore(self.workspace)
        self._encoder = encoder
        self._compiler_transport = compiler_transport
        self._decoder_transport = decoder_transport
        self.root: RootProgram | None = None
        self.compiler: SemanticCompiler | None = None
        self.decoder: ConstrainedDecoder | None = None
        self._v12_minimap: MinimapFieldStore | None = None
        self._v12_minimap_source_generation: str | None = None
        if self.store.root_sha256 is not None:
            self._load_components()

    @classmethod
    def open(
        cls,
        workspace: str | Path,
        *,
        encoder: Any = None,
        compiler_transport: Any = None,
        decoder_transport: Any = None,
    ) -> ParasiteRuntime:
        return cls(
            workspace, encoder=encoder, compiler_transport=compiler_transport,
            decoder_transport=decoder_transport,
        )

    def _load_components(self) -> None:
        root_sha256 = self.store.root_sha256
        if root_sha256 is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        root_path = self.workspace / "roots" / f"{root_sha256}.json"
        self.root = RootProgram.load(root_path)
        if self.root.sha256 != root_sha256:
            raise ValueError("ROOT_HASH_MISMATCH")
        self.compiler = SemanticCompiler(
            self.root, self.workspace / "compiler-cache", encoder=self._encoder,
            transport=self._compiler_transport,
        )
        self.decoder = ConstrainedDecoder(
            self.root, self.workspace / "decoder-cache", transport=self._decoder_transport,
        )

    def _components(self) -> tuple[RootProgram, SemanticCompiler, ConstrainedDecoder]:
        if self.root is None or self.compiler is None or self.decoder is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        return self.root, self.compiler, self.decoder

    def _observe(self, request_id: str, stage: str, payload: Any = None) -> None:
        """Best-effort diagnostics must never alter the reasoning result."""
        try:
            record_observation(self.workspace, request_id, stage, payload or {})
        except (OSError, TypeError, ValueError):
            pass

    def _v12_active_field(
        self, generation: str, mumbranes: tuple[Any, ...], prompt_rows: tuple[Any, ...]
    ) -> tuple[tuple[Any, ...], dict[str, Any]]:
        """Build/reopen the v12 sparse index and return only the request minimap rows."""
        root = self.root
        if root is None or root.revision != "parasite-root/vector-native-12":
            return mumbranes, {}
        workspace = self.workspace / "minimap-v12"
        if self._v12_minimap is None or self._v12_minimap_source_generation != generation:
            self._v12_minimap = MinimapFieldStore(workspace, root)
            self._v12_minimap.publish(tuple(mumbranes), parent=generation)
            self._v12_minimap_source_generation = generation
        starts = tuple(row.identity_key for row in prompt_rows if row.kind == "start" and row.identity_key)
        goal = next((row for row in prompt_rows if row.kind == "goal"), None)
        if not starts or goal is None:
            raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
        goal_key = goal.identity_key or _semantic_goal_key(goal, mumbranes, root.energy_value("relevance_floor"))
        minimap = build_minimap(self._v12_minimap, str(starts[0]), str(goal_key))
        active = self._v12_minimap.load(minimap.active_mumbrane_ids)
        return active, {
            "minimap_sha256": minimap.minimap_sha256,
            "exclusion_certificate_sha256": minimap.exclusion_certificate.certificate_sha256,
            "active_mumbrane_count": len(active),
            "field_mumbrane_count": len(self._v12_minimap.all_ids()),
            "active_mumbrane_ids": minimap.active_mumbrane_ids,
            "transitions": minimap.transitions,
            "inclusion_reasons": minimap.inclusion_reasons,
            "excluded_count": minimap.exclusion_certificate.excluded_count,
            "boundary_keys": minimap.exclusion_certificate.boundary_keys,
            "unresolved_exclusions": minimap.exclusion_certificate.unresolved_exclusions,
            "work": minimap.work,
        }

    def _v13_active_field(
        self, generation: str, mumbranes: tuple[Any, ...], prompt_rows: tuple[Any, ...]
    ) -> tuple[tuple[Any, ...], tuple[Any, ...], dict[str, Any]]:
        """Select a minimap, then recover original grounded Mumbranes for flow."""
        root = self.root
        if root is None or root.revision != "parasite-root/vector-native-13":
            return mumbranes, prompt_rows, {}
        workspace = self.workspace / "minimap-v13"
        if self._v12_minimap is None or self._v12_minimap_source_generation != generation:
            self._v12_minimap = MinimapFieldStore(workspace, root)
            self._v12_minimap.publish(tuple(mumbranes), parent=generation)
            self._v12_minimap_source_generation = generation
        starts = tuple(row.identity_key for row in prompt_rows if row.kind == "start" and row.identity_key)
        goal = next((row for row in prompt_rows if row.kind == "goal"), None)
        if not starts or goal is None:
            raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
        goal_key = goal.identity_key
        if goal_key is None:
            exact = [
                key for item in mumbranes
                for text, key in zip(item.outbound_identity_texts, item.outbound_identity_keys, strict=True)
                if text == goal.span.text or text in goal.span.text or goal.span.text in text
            ]
            if len(set(exact)) == 1:
                goal_key = exact[0]
        if goal_key is None:
            raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
        minimap = build_minimap(self._v12_minimap, str(starts[0]), str(goal_key))
        by_id = {item.mumbrane_id: item for item in mumbranes}
        active = tuple(by_id[item] for item in minimap.active_mumbrane_ids)
        if goal.identity_key is None:
            matches = [
                (text, vector) for item in active
                for text, key, vector in zip(
                    item.outbound_identity_texts, item.outbound_identity_keys,
                    item.outbound, strict=True,
                ) if key == goal_key
            ]
            if not matches:
                raise ValueError("PROMPT_IDENTITY_UNRESOLVED")
            text, vector = matches[0]
            prompt_rows = tuple(
                replace(row, identity_text=text, identity_key=str(goal_key),
                        vector=tuple(float(value) for value in vector))
                if row is goal else row for row in prompt_rows
            )
        return active, prompt_rows, {
            "minimap_sha256": minimap.minimap_sha256,
            "exclusion_certificate_sha256": minimap.exclusion_certificate.certificate_sha256,
            "active_mumbrane_count": len(active),
            "field_mumbrane_count": len(self._v12_minimap.all_ids()),
            "active_mumbrane_ids": minimap.active_mumbrane_ids,
            "transitions": minimap.transitions,
            "inclusion_reasons": minimap.inclusion_reasons,
            "excluded_count": minimap.exclusion_certificate.excluded_count,
            "boundary_keys": minimap.exclusion_certificate.boundary_keys,
            "unresolved_exclusions": minimap.exclusion_certificate.unresolved_exclusions,
            "work": minimap.work,
        }

    def init(
        self, root_path: str | Path, primary_path: str | Path | None = None
    ) -> MutationReceipt:
        root = RootProgram.load(root_path)
        receipt = self.store.init(root)
        self._load_components()
        if primary_path is not None:
            primary = json.loads(Path(primary_path).read_text(encoding="utf-8"))
            allowed = {"source_id", "text", "scope_id"}
            if not isinstance(primary, dict) or set(primary) - allowed:
                raise ValueError("PRIMARY_SCHEMA_INVALID")
            envelope = SourceEnvelope.from_text(
                tenant_id=root.tenant_id, reality_id=root.reality_id,
                source_id=str(primary["source_id"]), tier="primary", text=str(primary["text"]),
                scope_id=str(primary.get("scope_id", "global")),
                authority=root.prior("primary"),
            )
            primary_receipt = self.ingest(envelope, idempotency_key="init-primary")
            receipt = MutationReceipt(
                "initialized", receipt.transaction_id,
                receipt.parent_generation_sha256, primary_receipt.generation_sha256,
                (*receipt.artifact_sha256s, *primary_receipt.artifact_sha256s),
                (*receipt.failure_codes, *primary_receipt.failure_codes),
            )
        return receipt

    def ingest(
        self, source: SourceEnvelope, *, idempotency_key: str
    ) -> MutationReceipt:
        root, compiler, _ = self._components()
        if (source.tenant_id, source.reality_id) != (root.tenant_id, root.reality_id):
            raise ValueError("REALITY_ISOLATION_FAILURE")
        if source.authority != root.prior(source.tier):
            raise ValueError("AUTHORITY_POLICY_VIOLATION")
        self.store.archive(source)
        compilation = compiler.compile_document(source)
        if "COMPILER_UNAVAILABLE" in compilation.diagnostics and compilation.disposition == "opaque_preserved":
            # The source archive is retained for retry, but no opaque provider outage
            # is allowed to become an idempotent evidence publication.
            raise RuntimeError("COMPILER_UNAVAILABLE")
        return self.store.publish(source, compilation, idempotency_key=idempotency_key)

    def _failure_result(
        self,
        request: QueryRequest,
        generation_sha256: str,
        disposition: str,
        reason: str,
    ) -> CanonicalGroundedResult:
        root, _, _ = self._components()
        base = CanonicalGroundedResult(
            disposition, (), (), reason, (), (), 0.0, 0.0, root.sha256,
            generation_sha256, digest(request.prompt.encode()), digest(("no-optimizer", reason)),
            digest(("no-oracle", reason)), "",
        )
        return replace(
            base,
            result_sha256=digest({
                key: value for key, value in plain(base).items() if key != "result_sha256"
            }),
        )

    def _complete(
        self,
        request: QueryRequest,
        result: CanonicalGroundedResult,
        response: RenderedResponse,
        trace: list[tuple[str, Any]],
    ) -> RuntimeAnswer:
        trace.append(("state", "completed"))
        answer = RuntimeAnswer(result, response, result.generation_sha256, tuple(trace))
        self.store.store_result(request.request_id, result, response)
        self.store.store_assistant_transcript(request.request_id, response.response_text)
        self.store.update_turn(
            request.request_id, "completed", result_sha256=result.result_sha256,
            response_json=canonical(answer),
        )
        self._observe(request.request_id, "completed", {
            "disposition": result.disposition,
            "result_sha256": result.result_sha256,
            "generation_sha256": result.generation_sha256,
        })
        return answer

    def _fallback(
        self,
        request: QueryRequest,
        disposition: str,
        reason: str,
        trace: list[tuple[str, Any]],
        generation_sha256: str | None = None,
    ) -> RuntimeAnswer:
        _, _, decoder = self._components()
        generation = generation_sha256 or self.store.active_generation
        if generation is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        result = self._failure_result(request, generation, disposition, reason)
        response = decoder.fallback(result, reason)
        self.store.update_turn(request.request_id, "fallback")
        trace.append(("failure", reason))
        self._observe(request.request_id, "fallback", {
            "disposition": disposition, "failure_codes": (reason,),
            "renderer": response.renderer,
        })
        return self._complete(request, result, response, trace)

    def _policy_fallback(
        self, request: QueryRequest, decision: PolicyDecision, trace: list[tuple[str, Any]],
        generation: str,
    ) -> RuntimeAnswer:
        reason = "POLICY_CONFLICT" if decision.action == "clarification_required" and len(decision.policy_mumbrane_ids) > 1 else "POLICY_DECISION"
        trace.extend((("policy_decision_sha256", decision.decision_sha256),
                      ("policy_action", decision.action),
                      ("policy_mumbrane_ids", decision.policy_mumbrane_ids)))
        _, _, decoder = self._components()
        result = self._failure_result(request, generation, decision.action, reason)
        response = decoder.fallback(result, reason, policy=decision)
        self.store.update_turn(request.request_id, "fallback")
        trace.append(("failure", reason))
        self._observe(request.request_id, "fallback", {
            "disposition": decision.action, "failure_codes": (reason,),
            "policy_decision": decision, "renderer": response.renderer,
        })
        return self._complete(request, result, response, trace)

    def ask(self, request: QueryRequest) -> RuntimeAnswer:
        root, compiler, decoder = self._components()
        if (request.tenant_id, request.reality_id) != (root.tenant_id, root.reality_id):
            raise ValueError("REALITY_ISOLATION_FAILURE")
        previous = self.store.reserve_turn(
            turn_id=request.request_id, tenant_id=request.tenant_id,
            reality_id=request.reality_id, session_id=request.session_id,
            prompt=request.prompt,
        )
        if previous is not None and previous["status"] == "completed":
            if not previous["response_json"]:
                raise ValueError("TURN_RESULT_MISSING")
            return _answer(json.loads(previous["response_json"]))

        trace: list[tuple[str, Any]] = [("state", "reserved")]
        self._observe(request.request_id, "reserved", {
            "root_revision": root.revision,
            "root_sha256": root.sha256,
            "compiler_revision": "segment-semantic-v11" if root.revision.endswith("-13") else None,
            "model": root.model,
            "session_id": request.session_id,
        })
        try:
            boundary, proposals = compiler.compile_prompt(
                request_id=request.request_id, prompt=request.prompt,
                tenant_id=request.tenant_id, reality_id=request.reality_id,
            )
        except (RuntimeError, TypeError, ValueError) as exc:
            return self._fallback(
                request, "clarification_required", str(exc), trace,
            )
        self.store.update_turn(request.request_id, "prompt_compiled")
        trace.append(("state", "prompt_compiled"))
        self._observe(request.request_id, "prompt_compiled", {
            "prompt_boundary": boundary,
            "request_local_proposals": proposals,
        })
        pre_policy_sha = ""

        # Policy rows are field-resident but never factual Mumbranes.  A pre-policy
        # gate may stop a request before session evidence or optimisation is entered.
        policy_generation = self.store.active_generation
        if root.revision.endswith(("-5", "-12", "-13")) and policy_generation is not None:
            pre = decide(self.store.policy_mumbranes(policy_generation), intent=boundary.intent,
                         phase="pre_verification", condition="prompt")
            if pre is not None and pre.action != "answer":
                return self._policy_fallback(request, pre, trace, policy_generation)
            if pre is not None and pre.presentation != "inherit":
                boundary = replace(boundary, presentation=pre.presentation)
                trace.append(("policy_decision_sha256", pre.decision_sha256))
            if pre is not None:
                pre_policy_sha = pre.decision_sha256

        committed = []
        for index, proposal in enumerate(() if root.revision.endswith("-13") else proposals):
            evidence = SourceEnvelope.from_text(
                tenant_id=request.tenant_id, reality_id=request.reality_id,
                source_id=f"{request.request_id}:secondary:{index}", tier="secondary",
                text=proposal.span.text, session_id=request.session_id,
                authority=root.prior("secondary"), scope_id=boundary.scope_id,
            )
            compilation = compiler.compile_document(evidence)
            directional = any(item.directional_evidence_eligible for item in compilation.segments)
            if compilation.disposition not in {"compiled", "partially_compiled", "opaque_preserved"}:
                continue
            if proposal.kind == "assertion" and not directional:
                continue
            receipt = self.store.publish(
                evidence, compilation,
                idempotency_key=f"turn-secondary:{request.request_id}:{index}",
                evidence_kind=proposal.kind,
            )
            committed.append(receipt.generation_sha256)
        if committed:
            self.store.update_turn(request.request_id, "secondary_committed")
            trace.append(("state", "secondary_committed"))
        elif proposals and root.revision.endswith("-13"):
            trace.append(("secondary_proposals_request_local", len(proposals)))

        preferences = self.store.session_preferences(request.session_id)
        if any("brief" in item.casefold() or "concise" in item.casefold() for item in preferences):
            boundary = replace(boundary, presentation="brief")
        elif any("detailed" in item.casefold() for item in preferences):
            boundary = replace(boundary, presentation="detailed")

        checkpoints = self.store.frontier_checkpoints(request.request_id) if root.revision.endswith(("-4", "-5", "-6", "-7", "-8", "-9", "-10", "-11", "-12")) else ()
        pinned_generation = (
            str(checkpoints[-1]["state"]["generation_sha256"]) if checkpoints else None
        )
        try:
            generation, mumbranes = self.store.pin(request.session_id, pinned_generation)
        except ValueError as exc:
            return self._fallback(request, "abstain", str(exc), trace)
        self.store.update_turn(request.request_id, "field_pinned")
        trace.append(("state", "field_pinned"))
        self._observe(request.request_id, "field_pinned", {
            "generation_sha256": generation,
            "field_mumbrane_ids": tuple(item.mumbrane_id for item in mumbranes),
        })
        prompt_rows = compiler.prompt_mumbranes(boundary)
        if root.revision.endswith(("-4", "-5", "-6", "-7", "-8", "-9", "-10", "-11", "-12", "-13")):
            try:
                prompt_rows = align_prompt_mumbranes(prompt_rows, mumbranes, root)
            except ValueError as exc:
                return self._fallback(request, "abstain", str(exc), trace, generation)
            trace.append(("state", "prompt_aligned"))
            self._observe(request.request_id, "prompt_aligned", {
                "prompt_mumbranes": prompt_rows,
            })
        minimap_trace: dict[str, Any] = {}
        if root.revision == "parasite-root/vector-native-12":
            try:
                mumbranes, minimap_trace = self._v12_active_field(generation, mumbranes, prompt_rows)
                trace.append(("minimap_sha256", minimap_trace["minimap_sha256"]))
                trace.append(("minimap_active_mumbrane_count", minimap_trace["active_mumbrane_count"]))
                trace.append(("minimap_field_mumbrane_count", minimap_trace["field_mumbrane_count"]))
                trace.append(("exclusion_certificate_sha256", minimap_trace["exclusion_certificate_sha256"]))
                self._observe(request.request_id, "minimap_built", minimap_trace)
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                return self._fallback(request, "abstain", str(exc), trace, generation)
        elif root.revision == "parasite-root/vector-native-13":
            try:
                mumbranes, prompt_rows, minimap_trace = self._v13_active_field(
                    generation, mumbranes, prompt_rows,
                )
                trace.append(("minimap_sha256", minimap_trace["minimap_sha256"]))
                trace.append(("minimap_active_mumbrane_count", minimap_trace["active_mumbrane_count"]))
                trace.append(("minimap_field_mumbrane_count", minimap_trace["field_mumbrane_count"]))
                trace.append(("exclusion_certificate_sha256", minimap_trace["exclusion_certificate_sha256"]))
                self._observe(request.request_id, "minimap_built", minimap_trace)
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                return self._fallback(request, "abstain", str(exc), trace, generation)
        assertion_count, preference_count = self.store.session_evidence_counts(request.session_id)
        identity_fingerprint = digest(tuple(sorted(
            key for item in mumbranes
            for key in (*item.inbound_identity_keys, *item.outbound_identity_keys)
        )))
        request_field = RequestField(
            generation, tuple(item.mumbrane_id for item in mumbranes), prompt_rows,
            identity_fingerprint, assertion_count, preference_count, pre_policy_sha,
        )
        start = np.asarray([item.vector for item in prompt_rows if item.kind == "start"], dtype=np.float32)
        goal = np.asarray([item.vector for item in prompt_rows if item.kind == "goal"], dtype=np.float32)
        if not len(start):
            start = goal.copy()
        trace.append(("prompt_mumbrane_count", len(prompt_rows)))
        trace.append(("prompt_mumbrane_ids", tuple(item.mumbrane_id for item in prompt_rows)))
        trace.append(("identity_fingerprint", identity_fingerprint))
        trace.append(("secondary_assertion_count", assertion_count))
        trace.append(("secondary_preference_count", preference_count))
        if root.revision.endswith(("-4", "-5", "-6", "-7", "-8", "-9", "-10", "-11", "-12")):
            resumed = None
            if checkpoints:
                state_value = checkpoints[-1]["state"]
                state = FrontierState(
                    int(state_value["iteration"]), str(state_value["generation_sha256"]),
                    tuple(state_value["assembled_mumbrane_ids"]),
                    tuple(state_value["frontier_identity_keys"]),
                    tuple(state_value["visited_mumbrane_ids"]),
                    str(state_value["checkpoint_sha256"]),
                )
                prior = tuple(FrontierWindowResult(
                    int(item["window"]["iteration"]), str(item["window"]["problem_sha256"]),
                    str(item["window"]["optimizer_sha256"]), str(item["window"]["oracle_sha256"]),
                    tuple(item["window"]["selected_mumbrane_ids"]),
                    float(item["window"]["energy"]), float(item["window"]["margin"]),
                ) for item in checkpoints)
                resumed = (state, prior)
                trace.append(("frontier_resumed_iteration", state.iteration))

            def checkpoint(state: FrontierState, window: FrontierWindowResult) -> None:
                self.store.store_frontier_checkpoint(
                    request.request_id, state.iteration, state, window,
                )
                self.store.update_turn(request.request_id, f"frontier_{state.iteration}_checkpointed")
                trace.append(("frontier_checkpoint", state.checkpoint_sha256))

            proposal = optimize_frontier(
                root, boundary, generation, mumbranes, prompt_rows,
                checkpoint=checkpoint, resumed=resumed,
            )
            self.store.update_turn(request.request_id, "optimized")
            trace.append(("state", "optimized"))
            if proposal.disposition != "candidate":
                return self._fallback(
                    request, "abstain",
                    proposal.failure_codes[0] if proposal.failure_codes else "NO_SATISFIABLE_PATH",
                    trace, generation,
                )
            _, result = verify_frontier_independent(
                proposal, root, boundary, generation, mumbranes, prompt_rows,
            )
            self.store.update_turn(request.request_id, "verified")
            trace.append(("state", "verified"))
            policy = self._post_policy(root, boundary, generation, result, trace)
            if policy is not None and policy.action != "answer":
                return self._policy_fallback(request, policy, trace, generation)
            if policy is not None and policy.presentation != "inherit":
                boundary = replace(boundary, presentation=policy.presentation)
            response = decoder.render(result, boundary, policy)
            state = "rendered" if response.renderer.startswith("minimax-") else "fallback"
            self.store.update_turn(request.request_id, state)
            trace.append(("state", state))
            return self._complete(request, result, response, trace)
        try:
            problem = build_problem(root, boundary, mumbranes, start, goal, request_field)
        except ValueError as exc:
            return self._fallback(request, "abstain", str(exc), trace)
        self._observe(request.request_id, "problem_built", {
            "problem_id": problem.problem_id,
            "problem_mumbrane_ids": problem.mumbrane_ids,
            "start_relevance": problem.start_relevance,
            "goal_relevance": problem.goal_relevance,
            "compatibility_edges": tuple(
                (problem.mumbrane_ids[left], problem.mumbrane_ids[right], float(value))
                for left, row in enumerate(problem.compatibility)
                for right, value in enumerate(row)
                if value >= 0 and left != right
            ),
            "secondary_assertion_count": assertion_count,
            "secondary_preference_count": preference_count,
        })
        proposal = optimize(problem, root)
        self.store.update_turn(request.request_id, "optimized")
        trace.append(("state", "optimized"))
        self._observe(request.request_id, "optimized", {
            "optimizer": proposal,
            "optimizer_trace_sha256": digest(proposal.trace),
            "selected_mumbrane_ids": tuple(
                problem.mumbrane_ids[index] for index in proposal.selected_path
            ),
        })
        oracle, result = verify_independent(
            proposal, root, boundary, generation, mumbranes, start, goal, request_field,
        )
        self.store.update_turn(request.request_id, "verified")
        trace.append(("state", "verified"))
        policy = self._post_policy(root, boundary, generation, result, trace)
        self._observe(request.request_id, "verified", {
            "oracle": oracle,
            "oracle_sha256": result.oracle_sha256,
            "optimizer_oracle_agreement": proposal.selected_path == oracle.optimum_path,
            "canonical_result": result,
            "policy_decision": policy,
        })
        if policy is not None and policy.action != "answer":
            return self._policy_fallback(request, policy, trace, generation)
        if policy is not None and policy.presentation != "inherit":
            boundary = replace(boundary, presentation=policy.presentation)
        response = decoder.render(result, boundary, policy)
        state = "rendered" if response.renderer.startswith("minimax-") else "fallback"
        self.store.update_turn(request.request_id, state)
        trace.append(("state", state))
        self._observe(request.request_id, state, {
            "response": response,
            "authorized_claim_ids": response.claim_ids,
            "authorized_evidence_ids": response.evidence_ids,
        })
        return self._complete(request, result, response, trace)

    def _post_policy(
        self, root: RootProgram, boundary: Any, generation: str,
        result: CanonicalGroundedResult, trace: list[tuple[str, Any]],
    ) -> PolicyDecision | None:
        if not root.revision.endswith(("-5", "-12", "-13")):
            return None
        condition = "verified_answer" if result.disposition == "answer" else (
            "tension" if result.disposition == "tension" else "unverified"
        )
        decision = decide(self.store.policy_mumbranes(generation), intent=boundary.intent,
                          phase="post_verification", condition=condition)
        if decision is not None:
            trace.extend((("policy_decision_sha256", decision.decision_sha256),
                          ("policy_action", decision.action),
                          ("policy_mumbrane_ids", decision.policy_mumbrane_ids)))
        return decision

    def retract(self, source_id: str, *, idempotency_key: str) -> MutationReceipt:
        self._components()
        return self.store.retract(source_id, idempotency_key=idempotency_key)

    def clear_session(self, session_id: str, *, idempotency_key: str) -> MutationReceipt:
        self._components()
        return self.store.clear_session(session_id, idempotency_key=idempotency_key)

    def inspect(self, session_id: str | None = None) -> dict[str, Any]:
        self._components()
        return self.store.inspect(session_id)

    def source(self, source_id: str) -> dict[str, Any]:
        self._components()
        return self.store.source(source_id)

    def evidence(self, session_id: str) -> tuple[dict[str, Any], ...]:
        self._components()
        return self.store.evidence(session_id)

    def verify(self, generation: str | None = None) -> dict[str, Any]:
        self._components()
        if generation is not None and generation != self.store.active_generation:
            raise ValueError("GENERATION_NOT_ACTIVE")
        return self.store.verify()

    def replay(self, result_sha256: str) -> dict[str, Any]:
        self._components()
        return self.store.replay(result_sha256)

    def close(self) -> None:
        self.store.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
