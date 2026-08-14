"""Isolated Parasite v0.7 vector-field conversational runtime."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

from parasite_v03.runtime import ParasiteRuntime as VectorCapableRuntime

from ltm.compiler import SourceEnvelope
from ltm.compiler.contracts import digest, plain

from .field import FieldEngine
from .response import FieldResponseRenderer


class ParasiteRuntime(VectorCapableRuntime):
    revision = "parasite-local/0.7"

    def __init__(self, workspace: str | Path, *, encoder_model: str | Path,
                 checkpoint: str | Path, device: str = "cpu",
                 m3_enrichment: str | None = None,
                 m3_model: str = "MiniMax-M3",
                 m3_api_key_env: str = "MINIMAX_API_KEY",
                 response_transport: Callable[[dict[str, Any], str], dict[str, Any]] | None = None):
        super().__init__(workspace, encoder_model=encoder_model, checkpoint=checkpoint,
                         device=device, compiler_mode="vector",
                         m3_enrichment=m3_enrichment, m3_model=m3_model,
                         m3_api_key_env=m3_api_key_env)
        stored = self.store.data.get("revision")
        if self.store.data.get("root") is not None and stored != self.revision:
            raise ValueError("PARASITE_V07_WORKSPACE_REQUIRED")
        self._renderer = FieldResponseRenderer(
            self.workspace / "response-cache", model=m3_model,
            api_key_env=m3_api_key_env, transport=response_transport)

    def init(self, root, primary):
        previous = copy.deepcopy(self.store.data)
        try:
            result = super().init(root, primary)
            if self.root_program.revision != "root-vector/1":
                raise ValueError("PARASITE_V07_REQUIRES_ROOT_VECTOR")
            self._field_engine()
            root_value = self.store.data["root"]
            primary_value = self.store.data["primary"]
            text = str(primary_value.get("source_text", "")).strip()
            if not text:
                raise ValueError("PARASITE_PRIMARY_TEXT_REQUIRED")
            envelope = SourceEnvelope.from_text(
                tenant_id=root_value["tenant_id"], reality_id=root_value["reality_id"],
                source_id=primary_value["source_id"], tier="primary", text=text)
            compiled = self.compiler.compile(envelope)
            if not compiled.evidence_eligible:
                raise ValueError("PARASITE_PRIMARY_COMPILATION_FAILED")
            receipt = self.store.commit_primary_evidence(envelope, compiled)
            self.store.data["revision"] = self.revision
            self.store.data.setdefault("architecture", "vector-mumbrane-field/1")
            self.store.write()
            return {**result, "revision": self.revision,
                    "architecture": "vector-mumbrane-field/1",
                    "primary_bundle_fingerprint": compiled.bundle.fingerprint,
                    "primary_receipt": receipt}
        except Exception:
            self.store.data = previous
            self.store.write()
            raise

    def _field_engine(self) -> FieldEngine:
        return FieldEngine(self.store, self.store.data["root"])

    def clear_session(self, session_id: str) -> None:
        super().clear_session(session_id)
        for turn_id in tuple(self.store.data["turns"]):
            if self.store.data["turns"][turn_id].get("session_id") == session_id:
                del self.store.data["turns"][turn_id]
        self.store.write()

    def ingest(self, *, text: str, source_id: str, tier: str, session_id: str | None = None,
               address_text: str | None = None) -> dict[str, Any]:
        """Persist optional trusted addressing separately from source content."""
        address = address_text.strip() if address_text else ""
        if len(address) > 512:
            raise ValueError("SOURCE_ADDRESS_LIMIT_EXCEEDED")
        existing = self.store.data["sources"].get(source_id)
        if existing and address and existing.get("address_text", address) != address:
            raise ValueError("SOURCE_ADDRESS_IDENTITY_CONFLICT")
        result = super().ingest(text=text, source_id=source_id, tier=tier, session_id=session_id)
        if address and result.get("receipt") and source_id in self.store.data["sources"]:
            self.store.data["sources"][source_id].update(
                address_text=address, address_sha256=digest(address.encode()))
            self.store.write()
        return result

    def turn(self, *, text: str, session_id: str, turn_id: str) -> dict[str, Any]:
        text = text.strip()
        if not text:
            raise ValueError("SOURCE_EMPTY")
        existing = self.store.data["turns"].get(turn_id)
        if existing:
            if existing.get("session_id") != session_id or existing.get("text") != text:
                raise ValueError("TURN_IDENTITY_CONFLICT")
            if existing.get("response"):
                return existing["response"]
        else:
            sequence = 1 + max((int(row.get("sequence", 0))
                                for row in self.store.data["turns"].values()), default=0)
            self.store.data["turns"][turn_id] = {
                "session_id": session_id, "text": text, "status": "reserved",
                "sequence": sequence}
            self.store.write()
        root = self.store.data["root"]
        envelope = SourceEnvelope.from_text(
            tenant_id=root["tenant_id"], reality_id=root["reality_id"],
            source_id=turn_id, tier="secondary", text=text, session_id=session_id)
        compiled = self.compiler.compile(envelope)
        if not compiled.evidence_eligible:
            self.store.data["turns"][turn_id].update(
                status="compilation_failed", compilation=self._vector_result(compiled))
            self.store.write()
            raise ValueError("TURN_VECTOR_COMPILATION_FAILED")
        turn = self.store.data["turns"][turn_id]
        turn.update(status="secondary_compiled", bundle_fingerprint=compiled.bundle.fingerprint)
        self.store.write()
        receipt = self.store.commit_evidence(envelope, compiled)
        turn = self.store.data["turns"][turn_id]
        turn.update(status="secondary_committed", receipt=receipt)
        self.store.write()
        engine = self._field_engine()
        field = engine.build(session_id=session_id, query_bundle=plain(compiled.bundle),
                             query_sidecar=compiled.sidecar_path)
        turn.update(status="field_constructed", working_field_fingerprint=field["fingerprint"])
        self.store.write()
        optimized = engine.optimize(field)
        packet = optimized["packet"]
        turn.update(status="optimized", evidence_packet_fingerprint=packet["fingerprint"],
                    equilibrium_sha256=optimized["equilibrium_sha256"])
        self.store.write()
        rendered = self._renderer.render(packet)
        response = {
            **rendered,
            "compilation": self._vector_result(compiled),
            "receipt": receipt,
            "root_sha256": self.root_program.root_sha256,
            "working_field": engine.public_field(field),
            "evidence_packet": packet,
            "optimization": {
                "initial_energy": optimized["result"].initial_energy,
                "final_energy": optimized["result"].final_energy,
                "convergence_reason": optimized["result"].convergence_reason,
                "evaluations": optimized["result"].evaluations,
                "equilibrium_sha256": optimized["equilibrium_sha256"],
            },
        }
        response = plain(response)
        turn = self.store.data["turns"][turn_id]
        turn.update(status="responded", response=response)
        self.store.write()
        return response

    def inspect(self, session_id: str | None = None) -> dict[str, Any]:
        value = super().inspect(session_id)
        evidence = self.store.data["evidence"]
        primary = evidence.get("primary", ())
        weight = evidence.get("base", ())
        secondary = evidence.get("sessions", {}).get(session_id, ()) if session_id else ()
        turns = [row for row in self.store.data["turns"].values()
                 if session_id is None or row.get("session_id") == session_id]
        latest = max((row for row in turns if row.get("response")),
                     key=lambda row: int(row.get("sequence", 0)), default=None)
        value.update({
            "architecture": "vector-mumbrane-field/1",
            "primary_evidence_bundles": len(primary),
            "weight_evidence_bundles": len(weight),
            "secondary_evidence_bundles": len(secondary),
            "evidence_bundles": len(primary) + len(weight) + len(secondary),
            "evidence_mumbranes": sum(item["mumbranes"] for item in (*primary, *weight, *secondary)),
            "turns": len(turns),
            "latest_turn_status": latest.get("status") if latest else None,
            "latest_field_fingerprint": latest.get("working_field_fingerprint") if latest else None,
        })
        return value

    def field(self, session_id: str) -> dict[str, Any]:
        rows = [row for row in self.store.data["turns"].values()
                if row.get("session_id") == session_id and row.get("response")]
        if not rows:
            return {"revision": "working-field/1", "disposition": "empty", "hits": []}
        response = max(rows, key=lambda row: int(row.get("sequence", 0)))["response"]
        return {"working_field": response["working_field"],
                "evidence_packet": response["evidence_packet"],
                "optimization": response["optimization"]}


__all__ = ["ParasiteRuntime"]
