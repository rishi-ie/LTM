"""Moth orchestration: immutable evidence to verified latent-state output."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from parasite_v1.bea.contracts import BEARoot
from parasite_v1.bea.solver import solve
from parasite_v1.bea.verifier import verify as verify_bea
from parasite_v1.contracts import plain as parasite_plain

from .compiler import BGEEncoder, TokenEncoder, compile_source
from .contracts import MothRequest, MothResult, SourceEnvelope
from .decoder import authorize, deterministic_render
from .dimensions import dimension_summary, load_dimension, validate_dimension
from .environment import load_repository_env
from .field import enforce_field_limits, field_summary
from .grounding import ground_program
from .hashing import content_sha256, digest, plain, seal
from .lowering import field_from_json, lower_program, request_from_json
from .minimax_renderer import render as minimax_render
from .questions import ground_question
from .sessions import split_live_turn
from .store import WorkspaceStore
from .verifier import verify_projection


def _hash_tree(path: Path) -> tuple[tuple[str, str], ...]:
    return tuple(
        (str(item.relative_to(path)), content_sha256(item.read_bytes()))
        for item in sorted(candidate for candidate in path.rglob("*") if candidate.is_file())
    )


class MothRuntime:
    def __init__(self, workspace: str | Path, encoder: TokenEncoder | None = None):
        self.store = WorkspaceStore(workspace)
        self._encoder = encoder

    @classmethod
    def initialize(
        cls,
        workspace: str | Path,
        root_template: str | Path,
        model_path: str | Path,
        parasite_root_path: str | Path,
        dimension_paths: list[str | Path],
    ) -> MothRuntime:
        workspace_path = Path(workspace).resolve()
        if workspace_path.exists():
            raise ValueError("WORKSPACE_EXISTS")
        template = json.loads(Path(root_template).read_text(encoding="utf-8"))
        model = Path(model_path).resolve()
        parasite_root = Path(parasite_root_path).resolve()
        if not model.is_dir() or not parasite_root.is_file():
            raise ValueError("RUNTIME_ROOT_ARTIFACT_MISSING")
        template.update(
            {
                "model_path": str(model),
                "model_manifest_sha256": digest(_hash_tree(model), "moth/model-manifest/1"),
                "parasite_root_path": str(parasite_root),
                "parasite_root_file_sha256": content_sha256(parasite_root.read_bytes()),
                "numeric_profile_sha256": digest(
                    ("float64-normalize", "little-endian-float32-once"), "moth/numeric-profile/1"
                ),
            }
        )
        root = seal(template, "root_sha256", "moth/root/1")
        dimensions = [load_dimension(path) for path in dimension_paths]
        workspace_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(
            tempfile.mkdtemp(prefix=f".{workspace_path.name}.", dir=workspace_path.parent)
        )
        try:
            WorkspaceStore(temporary).initialize(root, dimensions)
            os.replace(temporary, workspace_path)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
        return cls(workspace)

    @property
    def root(self) -> dict[str, Any]:
        return self.store.root()

    @property
    def encoder(self) -> TokenEncoder:
        if self._encoder is None:
            self._encoder = BGEEncoder(self.root["model_path"])
            if self._encoder.manifest_sha256 != self.root["model_manifest_sha256"]:
                raise ValueError("BGE_MODEL_MANIFEST_MISMATCH")
        return self._encoder

    def compile(
        self,
        *,
        source_id: str,
        text: str,
        tier: str,
        scope_id: str,
        independent_source_key: str | None = None,
        reality_id: str | None = None,
        session_id: str | None = None,
        persistent: bool = True,
    ) -> tuple[str, str]:
        if not source_id or not text.strip():
            raise ValueError("SOURCE_INPUT_INVALID")
        source_bytes = text.encode("utf-8", errors="strict")
        authority = (
            float(self.root["source_authority"]["session"])
            if session_id
            else float(self.root["source_authority"][tier])
        )
        source = SourceEnvelope(
            source_id,
            tier,
            scope_id,
            independent_source_key or source_id,
            content_sha256(source_bytes),
            text,
            authority,
            reality_id or self.root["reality_id"],
            session_id=session_id,
        )
        artifact, blob = compile_source(
            source,
            self.encoder,
            maximum_executable_tokens=int(self.root["limits"]["executable_wordpieces"]),
        )
        if persistent:
            generation = self.store.publish_source(artifact, blob)
        else:
            self.store.store_session_artifact(artifact, blob)
            generation = artifact.artifact_sha256
        return artifact.artifact_sha256, generation

    def compile_turn(self, session_id: str, text: str, scope_id: str = "global") -> str:
        source_id = f"session-{session_id}-{digest(text.encode(), 'moth/live-source/1')[:16]}"
        artifact_hash, _ = self.compile(
            source_id=source_id,
            text=text,
            tier="secondary",
            scope_id=scope_id,
            independent_source_key=f"session:{session_id}:{source_id}",
            session_id=session_id,
            persistent=False,
        )
        turn = self.store.add_turn(session_id, text, artifact_hash)
        return turn.turn_sha256

    def _dimension_by_id(self, dimension_id: str) -> dict[str, Any]:
        active = self.store.active()
        dimension_hash = active["dimension_ids"].get(dimension_id)
        if not dimension_hash:
            raise ValueError("DIMENSION_NOT_FOUND")
        value = self.store.read_json(
            self.store.base / "dimensions" / f"{dimension_hash}.json"
        )
        validate_dimension(value)
        return value

    def active_dimensions(self, session_id: str) -> list[str]:
        path = self.store.base / "active-dimensions" / f"{session_id}.json"
        if path.exists():
            return list(self.store.read_json(path)["dimension_ids"])
        return list(self.root["default_dimensions"])

    def activate_dimension(self, session_id: str, dimension_id: str) -> list[str]:
        self._dimension_by_id(dimension_id)
        values = self.active_dimensions(session_id)
        if dimension_id not in values:
            values.append(dimension_id)
        if len(values) > int(self.root["limits"]["active_dimensions"]):
            raise ValueError("ACTIVE_DIMENSION_LIMIT")
        self.store.write_json(
            self.store.base / "active-dimensions" / f"{session_id}.json",
            {"session_id": session_id, "dimension_ids": values},
        )
        return values

    def deactivate_dimension(self, session_id: str, dimension_id: str) -> list[str]:
        values = [item for item in self.active_dimensions(session_id) if item != dimension_id]
        self.store.write_json(
            self.store.base / "active-dimensions" / f"{session_id}.json",
            {"session_id": session_id, "dimension_ids": values},
        )
        return values

    def dimensions(self) -> list[dict[str, Any]]:
        return [dimension_summary(self._dimension_by_id(item)) for item in self.store.active()["dimension_ids"]]

    def ask(
        self,
        *,
        session_id: str,
        request_id: str,
        question: str,
        scope_id: str = "global",
        dimension_ids: list[str] | None = None,
        source_ids: set[str] | None = None,
        use_minimax: bool = True,
    ) -> MothResult:
        dimensions = [
            self._dimension_by_id(item)
            for item in (dimension_ids or self.active_dimensions(session_id))
        ]
        if not dimensions:
            raise ValueError("NO_ACTIVE_DIMENSIONS")
        _dimension_id, _intent, target_surface = ground_question(question, dimensions)
        artifacts = self.store.scoped_artifacts(session_id, scope_id)
        if source_ids is not None:
            artifacts = [item for item in artifacts if item["source"]["source_id"] in source_ids]
        enforce_field_limits(artifacts, self.root["limits"])
        persistent = self.store.current_generation()["generation_sha256"]
        overlay = self.store.overlay(session_id)
        request_base = MothRequest(
            "",
            request_id,
            session_id,
            question,
            persistent,
            overlay["overlay_sha256"] if overlay else None,
            tuple(item["dimension_sha256"] for item in dimensions),
            scope_id,
        )
        request = replace(
            request_base,
            request_sha256=digest(
                (
                    request_base.request_id,
                    request_base.session_id,
                    request_base.question,
                    request_base.persistent_generation_sha256,
                    request_base.overlay_generation_sha256,
                    request_base.dimension_hashes,
                    request_base.scope_id,
                ),
                "moth/request/1",
            ),
        )
        program = ground_program(
            request_id=request_id,
            target_surface=target_surface,
            artifacts=artifacts,
            dimensions=dimensions,
        )
        bea_root = BEARoot.load(self.root["parasite_root_path"])
        field, bea_request, evidence_text = lower_program(
            program, artifacts, request, bea_root, self.root["root_sha256"]
        )
        projection_ok, projection_failures = verify_projection(
            program, artifacts, dimensions, field, bea_request
        )
        if not projection_ok:
            raise ValueError("PROJECTION_QUARANTINE:" + ",".join(projection_failures))
        certificate = verify_bea(field, bea_request, bea_root, solve(field, bea_request, bea_root))
        if not certificate.verified:
            raise ValueError("BEA_QUARANTINE:" + ",".join(certificate.failure_codes))
        bundle = authorize(certificate, field, evidence_text, target_surface, program)
        deterministic = deterministic_render(bundle)
        response_text, renderer, diagnostics = deterministic, "deterministic", []
        proposal_payload = None
        if use_minimax:
            try:
                load_repository_env(Path(__file__).resolve().parents[3])
                proposal = minimax_render(bundle, self.root["renderer"])
                response_text, renderer = proposal.text, "minimax"
                proposal_payload = plain(proposal)
            except Exception as exc:  # noqa: BLE001 - provider failures always become fallback
                diagnostics.append("MINIMAX_RENDERER_FALLBACK")
                proposal_payload = {"failure": type(exc).__name__, "message": str(exc)[:200]}
        audit = {
            "provider": "minimax",
            "attempted": use_minimax,
            "accepted": renderer == "minimax",
            "diagnostic": diagnostics[0] if diagnostics else None,
            "proposal": proposal_payload,
        }
        audit["audit_sha256"] = digest(audit, "moth/renderer-audit/1")
        self.store.store_named("programs", program.program_sha256, plain(program))
        self.store.store_named("bea/fields", field.generation_sha256, parasite_plain(field))
        self.store.store_named("bea/requests", bea_request.request_sha256, parasite_plain(bea_request))
        self.store.store_named("bea/certificates", certificate.certificate_sha256, parasite_plain(certificate))
        self.store.store_named("authorizations", bundle["authorization_sha256"], bundle)
        self.store.store_named("renderer-audits", audit["audit_sha256"], audit)
        base_result = MothResult(
            "",
            bundle["authorization_sha256"],
            request.request_sha256,
            program.program_sha256,
            field.generation_sha256,
            bea_request.request_sha256,
            certificate.certificate_sha256,
            bundle["disposition"],
            bundle["selected"],
            target_surface,
            tuple(bundle["claims"]),
            tuple(bundle["evidence"]),
            tuple(bundle["lineage"]),
            tuple(bundle["candidate_rows"]),
            response_text,
            renderer,
            tuple(diagnostics),
            tuple(item["dimension_id"] for item in dimensions),
            (("Change", program.target_serial),),
            (
                ("projection", digest((program.program_sha256, field.generation_sha256), "moth/projection-certificate/1")),
                ("renderer_audit", audit["audit_sha256"]),
            ),
        )
        result = replace(
            base_result,
            result_sha256=digest(
                tuple(getattr(base_result, name) for name in base_result.__slots__ if name != "result_sha256"),
                "moth/result/1",
            ),
        )
        self.store.store_named("results", result.result_sha256, plain(result))
        return result

    def chat_turn(
        self,
        session_id: str,
        text: str,
        scope_id: str = "global",
        use_minimax: bool = True,
        source_ids: set[str] | None = None,
    ) -> tuple[str | None, MothResult | None]:
        statements, question = split_live_turn(text)
        turn_hash = None
        if statements:
            turn_hash = self.compile_turn(session_id, " ".join(statements), scope_id)
            if source_ids is not None:
                turn = self.store.read_json(
                    self.store.base / "sessions" / session_id / "turns" / f"{turn_hash}.json"
                )
                artifact = self.store.load_artifact(turn["artifact_sha256"])
                source_ids = set(source_ids) | {artifact["source"]["source_id"]}
        result = None
        if question:
            result = self.ask(
                session_id=session_id,
                request_id=f"chat-{time.time_ns()}",
                question=question,
                scope_id=scope_id,
                source_ids=source_ids,
                use_minimax=use_minimax,
            )
        return turn_hash, result

    def replay(self, result_hash: str) -> MothResult:
        result_value = self.store.read_json(self.store.base / "results" / f"{result_hash}.json")
        field = field_from_json(
            self.store.read_json(self.store.base / "bea/fields" / f"{result_value['field_sha256']}.json")
        )
        request = request_from_json(
            self.store.read_json(
                self.store.base / "bea/requests" / f"{result_value['bea_request_sha256']}.json"
            )
        )
        root = BEARoot.load(self.root["parasite_root_path"])
        certificate = verify_bea(field, request, root, solve(field, request, root))
        if not certificate.verified or certificate.certificate_sha256 != result_value["certificate_sha256"]:
            raise ValueError("REPLAY_CERTIFICATE_MISMATCH")
        if digest(
            tuple(result_value[name] for name in MothResult.__slots__ if name != "result_sha256"),
            "moth/result/1",
        ) != result_hash:
            raise ValueError("REPLAY_RESULT_HASH_MISMATCH")
        return MothResult(**result_value)

    def field(self, session_id: str, scope_id: str = "global") -> dict[str, Any]:
        return field_summary(self.store.scoped_artifacts(session_id, scope_id))
