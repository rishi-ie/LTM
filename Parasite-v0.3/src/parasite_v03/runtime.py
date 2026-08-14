"""Separate Parasite 0.3 runtime around the Root-attention compiler."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ltm.compiler import (
    M3ProposalBackend,
    NaturalLanguageCompiler,
    RootVectorCompiler,
    SourceEnvelope,
    compile_root,
)

from .contracts import plain
from .reasoning import answer
from .store import TopologyStore


class ParasiteRuntime:
    def __init__(self, workspace: str | Path, *, encoder_model: str | Path, checkpoint: str | Path,
                 device: str = "cpu", compiler_mode: str | None = None,
                 m3_model: str = "MiniMax-M3", m3_api_key_env: str = "MINIMAX_API_KEY",
                 m3_enrichment: str | None = None):
        self.workspace = Path(workspace)
        self.store = TopologyStore(self.workspace)
        self.encoder_model = Path(encoder_model)
        self.checkpoint_path = Path(checkpoint)
        self.device = device
        self.compiler_mode = compiler_mode or self.store.data.get("compiler_mode", "local")
        if self.compiler_mode not in {"local", "m3", "vector"}:
            raise ValueError("COMPILER_MODE_INVALID")
        self.m3_model = m3_model
        self.m3_api_key_env = m3_api_key_env
        m3_enrichment = m3_enrichment or self.store.data.get("m3_enrichment", "best_effort")
        if m3_enrichment not in {"disabled", "best_effort"}:
            raise ValueError("M3_ENRICHMENT_INVALID")
        self.m3_enrichment = m3_enrichment
        self._compiler = None
        self._root_program = None
        # ponytail: ephemeral dict is enough; persistence would violate provisional semantics.
        self._provisional: dict[str, tuple[tuple, tuple]] = {}
        self._request_evidence: dict[str, dict[str, object]] = {}

    @staticmethod
    def _load(value: str | Path | dict[str, Any]) -> dict[str, Any]:
        return value if isinstance(value, dict) else json.loads(Path(value).read_text(encoding="utf-8"))

    def init(self, root: str | Path | dict[str, Any], primary: str | Path | dict[str, Any]) -> dict[str, Any]:
        root_value = self._load(root)
        primary_value = self._load(primary)
        program = compile_root(root_value, self.checkpoint_path)
        if self.compiler_mode == "vector" and program.revision != "root-vector/1":
            raise ValueError("VECTOR_COMPILER_REQUIRES_ROOT_VECTOR")
        program = compile_root(root_value, self.checkpoint_path, destination=self.workspace / "roots" / program.root_sha256)
        if (root_value.get("tenant_id"), root_value.get("reality_id")) != (primary_value.get("tenant_id"), primary_value.get("reality_id")):
            raise ValueError("PRIMARY_REALITY_ISOLATION")
        self.store.initialize(root=root_value, root_sha256=program.root_sha256,
                              checkpoint=str(self.checkpoint_path), primary=primary_value,
                              compiler_mode=self.compiler_mode, m3_enrichment=self.m3_enrichment)
        self._root_program = program
        return {"revision": "parasite-local/0.3", "root_sha256": program.root_sha256, "checkpoint_sha256": program.checkpoint_sha256}

    @property
    def root_program(self):
        if self.store.data["root"] is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        if self._root_program is None:
            self._root_program = compile_root(self.store.data["root"], self.checkpoint_path)
        return self._root_program

    @property
    def compiler(self) -> NaturalLanguageCompiler:
        if self._compiler is None:
            if self.compiler_mode == "vector":
                self._compiler = RootVectorCompiler(
                    root=self.root_program, encoder_model=self.encoder_model,
                    artifact_root=self.workspace / "compiler-evidence",
                    device=self.device, m3_enrichment=self.m3_enrichment,
                    m3_backend=M3ProposalBackend(self.workspace / "compiler-cache",
                                                model=self.m3_model,
                                                api_key_env=self.m3_api_key_env)
                    if self.m3_enrichment == "best_effort" else None)
            elif self.compiler_mode == "m3":
                backend = M3ProposalBackend(self.workspace / "compiler-cache", model=self.m3_model,
                                            api_key_env=self.m3_api_key_env)
                self._compiler = NaturalLanguageCompiler(root=self.root_program, backend=backend)
            else:
                self._compiler = NaturalLanguageCompiler(root=self.root_program,
                                                         encoder_model=self.encoder_model,
                                                         checkpoint=self.checkpoint_path,
                                                         device=self.device)
        return self._compiler

    def _identity(self) -> str:
        return str(self.store.data["primary"].get("name", "Parasite 0.3"))

    def _record_provisional(self, session_id: str | None, result, *, tier: str) -> None:
        if result.field_lane != "provisional" or not session_id or tier == "weight":
            return
        nodes, relations = self._provisional.get(session_id, ((), ()))
        self._provisional[session_id] = (
            self.store._merge(nodes, result.nodes, "node_id"),
            self.store._merge(relations, result.relations, "relation_id"),
        )

    def clear_session(self, session_id: str) -> None:
        self.store.clear_session(session_id)
        self._provisional.pop(session_id, None)
        self._request_evidence.pop(session_id, None)

    def ingest(self, *, text: str, source_id: str, tier: str, session_id: str | None = None) -> dict[str, Any]:
        root = self.store.data["root"]
        envelope = SourceEnvelope.from_text(
            tenant_id=root["tenant_id"], reality_id=root["reality_id"], source_id=source_id,
            tier=tier, text=text, session_id=session_id,
        )
        context_nodes, _context_relations = self.store.topology(session_id)
        provisional_nodes, _provisional_relations = self._provisional.get(session_id or "", ((), ()))
        context_nodes = (*context_nodes, *provisional_nodes)
        result = self.compiler.compile(envelope, context_nodes=context_nodes)
        if self.compiler_mode == "vector":
            if not result.evidence_eligible:
                return self._vector_result(result)
            if tier == "weight":
                token = self.store.preview_evidence(envelope, result)
                return {**self._vector_result(result), "disposition": "preview",
                        "confirmation_token": token, "mutation_performed": False}
            receipt = self.store.commit_evidence(envelope, result)
            return {**self._vector_result(result), "receipt": receipt}
        if not result.activation_eligible:
            self._record_provisional(session_id, result, tier=tier)
            return self._result(result)
        if tier == "weight":
            token = self.store.preview(envelope, result)
            return {**self._result(result), "disposition": "preview", "confirmation_token": token, "mutation_performed": False}
        receipt = self.store.commit_secondary(envelope, result)
        return {**self._result(result), "receipt": receipt}

    def confirm(self, token: str) -> dict[str, Any]:
        return self.store.confirm(token)

    def turn(self, *, text: str, session_id: str, turn_id: str) -> dict[str, Any]:
        if turn_id in self.store.data["turns"]:
            return self.store.data["turns"][turn_id]["response"]
        root = self.store.data["root"]
        envelope = SourceEnvelope.from_text(
            tenant_id=root["tenant_id"], reality_id=root["reality_id"], source_id=turn_id,
            tier="request", text=text, session_id=session_id,
        )
        context_nodes, _context_relations = self.store.topology(session_id)
        provisional_nodes, _provisional_relations = self._provisional.get(session_id, ((), ()))
        context_nodes = (*context_nodes, *provisional_nodes)
        result = self.compiler.compile(envelope, context_nodes=context_nodes)
        if self.compiler_mode == "vector":
            if result.evidence_eligible:
                self._request_evidence.setdefault(session_id, {})[turn_id] = result.bundle
                secondary = SourceEnvelope.from_text(
                    tenant_id=root["tenant_id"], reality_id=root["reality_id"],
                    source_id=turn_id, tier="secondary", text=text, session_id=session_id)
                secondary_result = self.compiler.compile(secondary, context_nodes=context_nodes)
                receipt = self.store.commit_evidence(secondary, secondary_result) \
                    if secondary_result.evidence_eligible else None
            else:
                receipt = None
            symbolic = result.symbolic_projection
            nodes, relations = self.store.topology(session_id)
            response = answer(symbolic, nodes, relations, identity=self._identity()) if symbolic else {
                "response_text": "Vector evidence compiled; no certified symbolic answer is available.",
                "authorized_evidence": (), "disposition": "evidence_only"}
            response.update({"compilation": self._vector_result(result), "receipt": receipt,
                             "root_sha256": self.root_program.root_sha256})
            self.store.data["turns"][turn_id] = {"session_id": session_id, "text": text,
                                                  "response": plain(response)}
            self.store.write()
            return response
        receipt = None
        if result.activation_eligible:
            secondary = SourceEnvelope.from_text(
                tenant_id=root["tenant_id"], reality_id=root["reality_id"], source_id=turn_id,
                tier="secondary", text=text, session_id=session_id,
            )
            secondary_result = self.compiler.compile(secondary, context_nodes=context_nodes)
            if secondary_result.activation_eligible and secondary_result.persistent_nodes:
                receipt = self.store.commit_secondary(secondary, secondary_result)
            else:
                self._record_provisional(session_id, secondary_result, tier="secondary")
        else:
            self._record_provisional(session_id, result, tier="request")
        nodes, relations = self.store.topology(session_id)
        provisional_nodes, provisional_relations = self._provisional.get(session_id, ((), ()))
        nodes = (*nodes, *provisional_nodes)
        relations = (*relations, *provisional_relations)
        response = answer(result, nodes, relations, identity=self._identity())
        if result.field_lane == "provisional":
            response["response_text"] = "Uncertain compilation: " + response["response_text"]
        response.update({"compilation": self._result(result), "receipt": receipt, "root_sha256": self.root_program.root_sha256})
        self.store.data["turns"][turn_id] = {"session_id": session_id, "text": text, "response": plain(response)}
        self.store.write()
        return response

    def recompile_root(self, root: str | Path | dict[str, Any], checkpoint: str | Path | None = None) -> dict[str, Any]:
        root_value = self._load(root)
        checkpoint_path = Path(checkpoint or self.checkpoint_path)
        program = compile_root(root_value, checkpoint_path)
        program = compile_root(root_value, checkpoint_path, destination=self.workspace / "roots" / program.root_sha256)
        if self.compiler_mode == "vector":
            compiler = RootVectorCompiler(
                root=program, encoder_model=self.encoder_model,
                artifact_root=self.workspace / "compiler-evidence", device=self.device,
                m3_enrichment=self.m3_enrichment,
                m3_backend=M3ProposalBackend(self.workspace / "compiler-cache",
                                            model=self.m3_model,
                                            api_key_env=self.m3_api_key_env)
                if self.m3_enrichment == "best_effort" else None)
            compiled = tuple((envelope, compiler.compile(envelope))
                             for envelope in self.store.active_envelopes())
            failed = next(((envelope, result) for envelope, result in compiled
                           if not result.evidence_eligible), None)
            if failed:
                return {"disposition": failed[1].evidence_disposition,
                        "source_id": failed[0].source_id,
                        "failure_codes": failed[1].failure_codes}
            receipt = self.store.replace_vector_root(
                root=root_value, root_sha256=program.root_sha256,
                checkpoint=str(checkpoint_path), compiled=compiled)
            self.checkpoint_path, self._root_program, self._compiler = checkpoint_path, program, compiler
            self._request_evidence.clear()
            return receipt
        if self.compiler_mode == "m3":
            compiler = NaturalLanguageCompiler(root=program, backend=M3ProposalBackend(
                self.workspace / "compiler-cache", model=self.m3_model,
                api_key_env=self.m3_api_key_env))
        else:
            compiler = NaturalLanguageCompiler(root=program, encoder_model=self.encoder_model,
                                               checkpoint=checkpoint_path, device=self.device)
        compiled = []
        context_nodes = ()
        active = self.store.active_envelopes()
        ordered = tuple(row for row in active if row.tier == "weight") + tuple(row for row in active if row.tier != "weight")
        session_nodes: dict[str, tuple] = {}
        for envelope in ordered:
            available = context_nodes
            if envelope.session_id:
                available = (*available, *session_nodes.get(envelope.session_id, ()))
            result = compiler.compile(envelope, context_nodes=tuple(available))
            if not result.activation_eligible:
                return {"disposition": result.disposition, "source_id": envelope.source_id, "failure_codes": result.failure_codes, "unresolved": result.unresolved}
            compiled.append((envelope, result))
            if envelope.tier == "weight":
                context_nodes = (*context_nodes, *result.persistent_nodes)
            elif envelope.session_id:
                session_nodes[envelope.session_id] = (*session_nodes.get(envelope.session_id, ()), *result.persistent_nodes)
        receipt = self.store.replace_for_root(root=root_value, root_sha256=program.root_sha256, checkpoint=str(checkpoint_path), compiled=tuple(compiled))
        self.checkpoint_path = checkpoint_path
        self._root_program = program
        self._compiler = compiler
        return receipt

    @staticmethod
    def _result(result) -> dict[str, Any]:
        return {
            "disposition": result.disposition,
            "transaction_id": result.transaction_id,
            "nodes": len(result.nodes),
            "relations": len(result.relations),
            "persistent_nodes": len(result.persistent_nodes),
            "persistent_relations": len(result.persistent_relations),
            "opaque_spans": result.opaque_spans,
            "unresolved": result.unresolved,
            "failure_codes": result.failure_codes,
            "trace": plain(result.trace),
            "compiler_fingerprint": result.compiler_fingerprint,
            "backend_fingerprint": result.backend_fingerprint,
            "candidate_fingerprint": result.candidate_fingerprint,
            "topology_fingerprint": result.topology_fingerprint,
            "persistence_fingerprint": result.persistence_fingerprint,
            "ledger_fingerprint": result.ledger.fingerprint if result.ledger else None,
            "certificate_fingerprint": result.certificate.fingerprint if result.certificate else None,
            "activation_eligible": result.activation_eligible,
            "structurally_valid": result.structurally_valid,
            "field_lane": result.field_lane,
        }

    @staticmethod
    def _vector_result(result) -> dict[str, Any]:
        bundle = result.bundle
        symbolic = result.symbolic_projection
        return {
            "disposition": result.evidence_disposition,
            "evidence_eligible": result.evidence_eligible,
            "bundle_fingerprint": bundle.fingerprint if bundle else None,
            "mumbranes": len(bundle.mumbranes) if bundle else 0,
            "relations": len(bundle.relations) if bundle else 0,
            "identities": len(bundle.identities) if bundle else 0,
            "opaque_ranges": bundle.opaque_ranges if bundle else (),
            "sidecar_sha256": bundle.sidecar_sha256 if bundle else None,
            "manifest_sha256": bundle.manifest_sha256 if bundle else None,
            "certificate_fingerprint": result.certificate.fingerprint if result.certificate else None,
            "ledger_fingerprint": result.ledger.fingerprint if result.ledger else None,
            "symbolic_disposition": result.symbolic_disposition,
            "activation_eligible": result.activation_eligible,
            "symbolic_nodes": len(symbolic.nodes) if symbolic else 0,
            "symbolic_relations": len(symbolic.relations) if symbolic else 0,
            "failure_codes": result.failure_codes,
        }

    def inspect(self, session_id: str | None = None) -> dict[str, Any]:
        nodes, relations = self.store.topology(session_id)
        provisional_nodes, provisional_relations = self._provisional.get(session_id, ((), ()))
        base_evidence = self.store.data["evidence"]["base"]
        session_evidence = self.store.data["evidence"]["sessions"].get(session_id, []) if session_id else []
        request_evidence = self._request_evidence.get(session_id, {}) if session_id else {}
        return {
            "revision": self.store.data["revision"],
            "root_sha256": self.store.data["root_sha256"],
            "checkpoint": self.store.data["checkpoint"],
            "compiler_mode": self.compiler_mode,
            "m3_enrichment": self.m3_enrichment,
            "base_generation": self.store.data["base"]["generation"],
            "session_generation": self.store.data["sessions"].get(session_id, {}).get("generation") if session_id else None,
            "nodes": len(nodes),
            "relations": len(relations),
            "sources": sum(1 for row in self.store.data["sources"].values() if row["active"]),
            "pending": len(self.store.data["pending"]),
            "provisional_nodes": len(provisional_nodes),
            "provisional_relations": len(provisional_relations),
            "evidence_bundles": len(base_evidence) + len(session_evidence),
            "evidence_mumbranes": sum(item["mumbranes"] for item in (*base_evidence, *session_evidence)),
            "request_evidence_bundles": len(request_evidence),
            "evidence_generation": self.store.data["evidence"].get("generation"),
        }

    def topology(self, session_id: str | None = None) -> dict[str, Any]:
        nodes, relations = self.store.topology(session_id)
        provisional_nodes, provisional_relations = self._provisional.get(session_id, ((), ()))
        return {"nodes": plain(nodes), "relations": plain(relations),
                "provisional_nodes": plain(provisional_nodes), "provisional_relations": plain(provisional_relations)}
