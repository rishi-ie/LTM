"""Additive, version-pinned Moth 1.1 runtime."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from moth.hashing import seal, verify_seal
from moth.minimax_renderer import render as minimax_render
from moth.runtime import MothRuntime
from moth.sessions import split_live_turn

from ..registry import get_runtime_manifest, verify_runtime_installation
from .contracts import GRQResult
from .engine import GeneralReasoningEngine


@dataclass(frozen=True, slots=True)
class V11Answer:
    semantic_result_sha256: str
    disposition: str
    response_text: str
    renderer: str
    diagnostics: tuple[str, ...]
    result: Any

    @property
    def result_sha256(self) -> str:
        return self.semantic_result_sha256


class MothRuntimeV11:
    """Compose the stable Moth core with the promoted GRQ3 engine."""

    runtime_id = "moth-runtime/1.1"

    def __init__(self, workspace: str | Path, encoder: Any | None = None):
        self.workspace = Path(workspace).resolve()
        self.base = self.workspace / "moth-v1.1"
        self._verify_descriptor()
        self.core_workspace = self.base / "core"
        self.core = MothRuntime(self.core_workspace, encoder)
        self.store = self.core.store
        descriptor = self.store.read_json(self.base / "runtime.json")
        manifest = verify_runtime_installation("1.1")
        if descriptor["compiler_root_sha256"] != self.core.root["root_sha256"]:
            raise ValueError("MOTH_RUNTIME_COMPILER_ROOT_MISMATCH")
        if self.core.root["parasite_root_file_sha256"] != manifest["parasite_v19_root_sha256"]:
            raise ValueError("MOTH_RUNTIME_PARASITE_ROOT_MISMATCH")
        self.grq = GeneralReasoningEngine(
            self.core_workspace,
            self._dimension_path(),
            encoder,
            artifact_base=self.base / "reasoning",
        )

    @staticmethod
    def _moth_root() -> Path:
        return Path(__file__).resolve().parents[4]

    @classmethod
    def _dimension_path(cls) -> Path:
        return cls._moth_root() / "config" / "v1.1" / "dimensions" / "general-reasoning-v1.json"

    @classmethod
    def initialize(
        cls,
        workspace: str | Path,
        root_template: str | Path,
        model_path: str | Path,
        parasite_root_path: str | Path,
        dimension_paths: list[str | Path],
        encoder: Any | None = None,
    ) -> MothRuntimeV11:
        target = Path(workspace).resolve()
        if target.exists():
            raise ValueError("WORKSPACE_EXISTS")
        manifest = get_runtime_manifest("1.1")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=target.parent))
        try:
            base = temporary / "moth-v1.1"
            core_workspace = base / "core"
            core = MothRuntime.initialize(
                core_workspace,
                root_template,
                model_path,
                parasite_root_path,
                dimension_paths,
            )
            descriptor = seal(
                {
                    "schema": "moth-runtime-workspace/1",
                    "runtime_id": cls.runtime_id,
                    "runtime_manifest_sha256": manifest["manifest_sha256"],
                    "compiler_root_sha256": core.root["root_sha256"],
                    "parasite_root_sha256": core.root["parasite_root_file_sha256"],
                    "initial_generation_sha256": core.store.current_generation()[
                        "generation_sha256"
                    ],
                },
                "workspace_sha256",
                "moth/runtime-workspace/1",
            )
            core.store.write_json(base / "runtime.json", descriptor)
            core.store.write_json(
                base / "active.json",
                {"default_dimension": "general-reasoning-v1", "sessions": {}},
            )
            os.replace(temporary, target)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
        return cls(target, encoder)

    def _verify_descriptor(self) -> None:
        descriptor_path = self.base / "runtime.json"
        if not descriptor_path.is_file():
            raise ValueError("MOTH_1_1_WORKSPACE_NOT_INITIALIZED")
        descriptor = json.loads(descriptor_path.read_text("utf-8"))
        verify_seal(descriptor, "workspace_sha256", "moth/runtime-workspace/1")
        manifest = get_runtime_manifest("1.1")
        if descriptor.get("runtime_id") != self.runtime_id:
            raise ValueError("MOTH_RUNTIME_WORKSPACE_VERSION_MISMATCH")
        if descriptor.get("runtime_manifest_sha256") != manifest["manifest_sha256"]:
            raise ValueError("MOTH_RUNTIME_MANIFEST_MISMATCH")

    def verify(self) -> tuple[bool, tuple[str, ...]]:
        failures: list[str] = []
        try:
            self._verify_descriptor()
        except (OSError, TypeError, ValueError) as exc:
            failures.append(str(exc))
        core_ok, core_failures = self.store.verify()
        if not core_ok:
            failures.extend(core_failures)
        return not failures, tuple(sorted(set(failures)))

    def _active_value(self) -> dict[str, Any]:
        return self.store.read_json(self.base / "active.json")

    def active_dimension(self, session_id: str) -> str:
        active = self._active_value()
        return active["sessions"].get(session_id, active["default_dimension"])

    def use_dimension(self, session_id: str, dimension_id: str) -> str:
        if dimension_id not in {"general-reasoning-v1", "software-review-v1"}:
            raise ValueError("MOTH_1_1_DECISION_DIMENSION_UNSUPPORTED")
        active = self._active_value()
        active["sessions"][session_id] = dimension_id
        self.store.write_json(self.base / "active.json", active)
        return dimension_id

    def dimensions(self) -> list[dict[str, Any]]:
        general = json.loads(self._dimension_path().read_text("utf-8"))
        return [general, *self.core.dimensions()]

    def compile(self, **kwargs):
        return self.core.compile(**kwargs)

    def field(self, session_id: str, scope_id: str = "global"):
        return self.core.field(session_id, scope_id)

    def ask(
        self,
        *,
        session_id: str,
        request_id: str,
        question: str,
        scope_id: str = "global",
        dimension_id: str | None = None,
        use_minimax: bool = True,
    ) -> V11Answer:
        selected = dimension_id or self.active_dimension(session_id)
        if selected == "software-review-v1":
            result = self.core.ask(
                session_id=session_id,
                request_id=request_id,
                question=question,
                scope_id=scope_id,
                dimension_ids=[selected],
                use_minimax=use_minimax,
            )
            return V11Answer(
                result.result_sha256,
                result.disposition,
                result.response_text,
                result.renderer,
                result.diagnostics,
                result,
            )
        if selected != "general-reasoning-v1":
            raise ValueError("MOTH_1_1_DECISION_DIMENSION_UNSUPPORTED")
        result = self.grq.ask(
            case_id=request_id,
            checkpoint_id=request_id,
            session_id=session_id,
            question=question,
        )
        response, renderer, diagnostics = self._render_grq(result, use_minimax)
        return V11Answer(
            result.result_sha256,
            result.disposition,
            response,
            renderer,
            diagnostics,
            result,
        )

    def _render_grq(
        self, result: GRQResult, use_minimax: bool
    ) -> tuple[str, str, tuple[str, ...]]:
        if not use_minimax:
            return result.response_text, "deterministic", ()
        replay = self.store.read_json(
            self.grq.artifact_base / "replay" / f"{result.result_sha256}.json"
        )
        authorization = replay["authorization"]
        evidence = replay["evidence"]
        claim = (
            authorization["claim_id"],
            (
                f"The verified status of {result.target.object_surface} being "
                f"{result.target.state_surface} is {result.disposition}."
            ),
        )
        bundle = {
            "disposition": result.disposition,
            "claims": (claim,),
            "evidence": tuple(
                (identity, "conversation", evidence[identity])
                for identity in authorization["evidence_ids"]
            ),
            "lineage": tuple(authorization["lineage"]),
        }
        try:
            proposal = minimax_render(bundle, self.core.root["renderer"])
            return proposal.text, "minimax", ()
        except Exception:  # noqa: BLE001 - provider failure cannot affect semantics
            return result.response_text, "deterministic", ("MINIMAX_RENDERER_FALLBACK",)

    def chat_turn(
        self,
        session_id: str,
        text: str,
        *,
        scope_id: str = "global",
        use_minimax: bool = True,
    ) -> tuple[str | None, V11Answer | None]:
        dimension = self.active_dimension(session_id)
        if dimension == "software-review-v1":
            turn, result = self.core.chat_turn(
                session_id, text, scope_id=scope_id, use_minimax=use_minimax
            )
            if result is None:
                return turn, None
            return turn, V11Answer(
                result.result_sha256,
                result.disposition,
                result.response_text,
                result.renderer,
                result.diagnostics,
                result,
            )
        statements, question = split_live_turn(text)
        turn_hash = None
        if statements:
            overlay = self.store.overlay(session_id)
            turn_index = len(overlay["active_turns"]) if overlay else 0
            turn_hash = self.grq.add_user_turn(
                session_id, " ".join(statements), turn_index
            )
        answer = None
        if question:
            answer = self.ask(
                session_id=session_id,
                request_id=f"chat-{time.time_ns()}",
                question=question,
                scope_id=scope_id,
                dimension_id=dimension,
                use_minimax=use_minimax,
            )
        return turn_hash, answer

    def replay(self, result_sha256: str) -> V11Answer:
        grq_path = self.grq.artifact_base / "results" / f"{result_sha256}.json"
        if grq_path.is_file():
            result = self.grq.replay(result_sha256)
            return V11Answer(
                result.result_sha256,
                result.disposition,
                result.response_text,
                "deterministic",
                (),
                result,
            )
        result = self.core.replay(result_sha256)
        return V11Answer(
            result.result_sha256,
            result.disposition,
            result.response_text,
            result.renderer,
            result.diagnostics,
            result,
        )

    def result_payload(self, result_sha256: str) -> dict[str, Any]:
        for path in (
            self.grq.artifact_base / "results" / f"{result_sha256}.json",
            self.store.base / "results" / f"{result_sha256}.json",
        ):
            if path.is_file():
                return self.store.read_json(path)
        raise ValueError("MOTH_RESULT_NOT_FOUND")

    def import_sources(self, legacy_workspace: str | Path) -> tuple[str, ...]:
        """Recompile active 1.0 sources; never copy mutable generations or results."""
        legacy = MothRuntime(legacy_workspace)
        imported = []
        for source_id, artifact_hash in legacy.store.current_generation()["active_sources"]:
            artifact = legacy.store.load_artifact(artifact_hash)
            source = artifact["source"]
            self.compile(
                source_id=source_id,
                text=source["text"],
                tier=source["tier"],
                scope_id=source["scope_id"],
                independent_source_key=source["independent_source_key"],
                reality_id=source["reality_id"],
            )
            imported.append(source_id)
        return tuple(imported)
