"""Provider-free public runtime for Parasite v19."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..contracts import MutationReceipt, QueryRequest, SourceEnvelope, digest, plain
from .compiler import STRUCTURED_MEDIA_TYPE, compile_language_proposal, compile_request
from .contracts import (
    AuthorizedClaim,
    AuthorizedResultBundle,
    BEARoot,
    Candidate,
    EquilibriumCertificate,
    LatentState,
    RenderedResult,
    RequestProgram,
    RuntimeAnswer,
    SignedLiteral,
    TargetPattern,
)
from .language import (
    DocumentCompilerBridge,
    LanguageBridgeError,
    RequestCompilerBridge,
    opaque_language_compilation,
)
from .solver import solve
from .store import BEAStore
from .verifier import verify


def _request_from_dict(value: dict[str, Any]) -> RequestProgram:
    target = value["target"]
    return RequestProgram(
        str(value["request_sha256"]),
        str(value["request_id"]),
        str(value["tenant_id"]),
        str(value["reality_id"]),
        str(value["session_id"]),
        str(value["pinned_generation_sha256"]),
        TargetPattern(str(target["predicate"]), tuple(target["arguments"]), str(target["sort"])),
        tuple(
            SignedLiteral(str(item["atom_id"]), int(item["polarity"])) for item in value["clamps"]
        ),
        str(value["scope_id"]),
        value["valid_at"],
        tuple((str(item[0]), item[1]) for item in value["policy"]),
        int(value["maximum_sweeps"]),
    )


class BEARuntime:
    def __init__(
        self,
        workspace: str | Path,
        *,
        compiler_transport: Any = None,
        decoder_transport: Any = None,
        document_bridge: DocumentCompilerBridge | None = None,
        request_bridge: RequestCompilerBridge | None = None,
    ):
        self.workspace = Path(workspace).resolve()
        self.store = BEAStore(self.workspace)
        self.root = self.store.root
        self.compiler_transport = compiler_transport
        self.decoder_transport = decoder_transport
        self.document_bridge = document_bridge
        self.request_bridge = request_bridge

    @classmethod
    def open(cls, workspace: str | Path, **options: Any) -> BEARuntime:
        return cls(
            workspace,
            compiler_transport=options.get("compiler_transport"),
            decoder_transport=options.get("decoder_transport"),
            document_bridge=options.get("document_bridge"),
            request_bridge=options.get("request_bridge"),
        )

    def init(
        self, root_path: str | Path, primary_path: str | Path | None = None
    ) -> MutationReceipt:
        root = BEARoot.load(root_path)
        receipt = self.store.init(root)
        self.root = root
        if primary_path is not None:
            source = SourceEnvelope(
                root.tenant_id,
                root.reality_id,
                "primary",
                "primary",
                Path(primary_path).read_bytes(),
                digest(Path(primary_path).read_bytes()),
                "application/x-parasite-field-ndjson",
                authority=root.prior("primary"),
            )
            receipt = self.ingest(source, idempotency_key="init-primary")
        return receipt

    def ingest(
        self, source: SourceEnvelope, *, idempotency_key: str, strict_language: bool = False
    ) -> MutationReceipt:
        def store_report(value: Any, status: str) -> None:
            sealed = replace(value, publication_status=status, audit_sha256="")
            sealed = replace(sealed, audit_sha256=digest(sealed))
            self.store.store_language_report(source.source_id, sealed)

        compiled = None
        report = None
        unstructured = source.media_type.split(";")[0].strip() != STRUCTURED_MEDIA_TYPE
        if self.root is not None and unstructured and self.document_bridge is not None:
            try:
                language = self.document_bridge.compile_document(
                    source, self.root, strict=strict_language
                )
                compiled, report = language.compiled, language.report
                if strict_language and (
                    not compiled.factors
                    or report.rejected_proposals
                    or report.unresolved_references
                ):
                    store_report(report, "rejected")
                    detail = ";".join((
                        report.disposition, *report.rejected_proposals[:3],
                        *(item.text for item in report.opaque_spans[:3]),
                    ))
                    raise LanguageBridgeError(
                        f"BEA_LANGUAGE_STRICT_COMPILATION_FAILED:{detail}"
                    )
            except (OSError, RuntimeError, TypeError, ValueError) as exc:
                if strict_language:
                    if report is None:
                        failure = opaque_language_compilation(source, self.root, str(exc))
                        store_report(failure.report, "rejected")
                    raise
                language = opaque_language_compilation(source, self.root, str(exc))
                compiled, report = language.compiled, language.report
        elif unstructured and strict_language:
            raise LanguageBridgeError("BEA_LANGUAGE_COMPILER_UNAVAILABLE")
        if (
            self.root is not None
            and unstructured
            and compiled is None
            and self.compiler_transport is not None
        ):
            try:
                proposal = self.compiler_transport(
                    {"role": "document_compiler", "text": source.text}
                )
                compiled = compile_language_proposal(source, self.root, proposal)
            except (RuntimeError, TypeError, ValueError):
                compiled = None
        receipt = self.store.publish(source, idempotency_key=idempotency_key, compiled=compiled)
        if report is not None:
            store_report(report, "published")
        return receipt

    def prepare_request(
        self,
        value: dict[str, Any] | str | Path,
        *,
        request_id: str,
        session_id: str,
        generation_sha256: str | None = None,
    ) -> RequestProgram:
        if self.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        if isinstance(value, (str, Path)):
            value = json.loads(Path(value).read_text(encoding="utf-8"))
        generation = self.store.load_generation(generation_sha256)
        return compile_request(
            value,
            root=self.root,
            request_id=request_id,
            session_id=session_id,
            generation_sha256=generation.generation_sha256,
        )

    def ask_program(self, request: RequestProgram, *, store_result: bool = True) -> RuntimeAnswer:
        if self.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        if (request.tenant_id, request.reality_id) != (self.root.tenant_id, self.root.reality_id):
            raise ValueError("REALITY_ISOLATION_FAILURE")
        field = self.store.load_generation(request.pinned_generation_sha256)
        before = field.generation_sha256
        proposed = solve(field, request, self.root)
        certificate = verify(field, request, self.root, proposed)
        bundle = self._authorize(field, certificate)
        response = self._render(bundle)
        if self.store.load_generation(request.pinned_generation_sha256).generation_sha256 != before:
            raise ValueError("FIELD_MUTATED_DURING_REQUEST")
        answer = RuntimeAnswer(
            bundle,
            response,
            field.generation_sha256,
            certificate,
            (
                ("engine", "bea/1"),
                ("field_mode", "literal_full_field"),
                ("applicable_factor_count", len(certificate.applicable_factor_ids)),
                ("excluded_factor_count", len(certificate.excluded_factor_ids)),
                ("state", "completed"),
            ),
        )
        if store_result:
            self.store.store_result(
                bundle.authorization_sha256,
                {
                    "request": request,
                    "authorization_sha256": bundle.authorization_sha256,
                    "certificate_sha256": certificate.certificate_sha256,
                    "certificate": certificate,
                    "authorization": bundle,
                    "response_text": response.response_text,
                },
            )
        return answer

    def ask(self, request: QueryRequest) -> RuntimeAnswer:
        if self.request_bridge is not None:
            try:
                if self.root is None:
                    raise ValueError("ROOT_NOT_INITIALIZED")
                field = self.store.load_generation()
                program = self.request_bridge.compile_request(
                    request.prompt, field, self.root,
                    request_id=request.request_id, session_id=request.session_id,
                )
                return self.ask_program(program)
            except (OSError, RuntimeError, TypeError, ValueError):
                return self._clarification(request, "REQUEST_COMPILER_REJECTED")
        if self.compiler_transport is None:
            return self._clarification(request, "REQUEST_PROGRAM_REQUIRED")
        try:
            proposal = self.compiler_transport(request.prompt)
            program = self.prepare_request(
                proposal, request_id=request.request_id, session_id=request.session_id
            )
            return self.ask_program(program)
        except (OSError, RuntimeError, TypeError, ValueError):
            return self._clarification(request, "REQUEST_COMPILER_REJECTED")

    def _clarification(self, request: QueryRequest, reason: str) -> RuntimeAnswer:
        if self.root is None:
            raise ValueError("ROOT_NOT_INITIALIZED")
        generation = self.store.load_generation()
        state = LatentState((), ())
        base = EquilibriumCertificate(
            "",
            generation.generation_sha256,
            digest(request.prompt),
            self.root.sha256,
            state,
            (),
            0.0,
            0.0,
            (),
            (),
            None,
            "clarification_required",
            True,
            (),
            (),
            (),
            True,
            (),
        )
        certificate = replace(base, certificate_sha256=digest(base.payload()))
        empty = AuthorizedResultBundle(
            "",
            "clarification_required",
            (),
            (),
            reason,
            (),
            (),
            ("uncertainty",),
            certificate.certificate_sha256,
        )
        bundle = replace(empty, authorization_sha256=digest(empty.payload()))
        return RuntimeAnswer(
            bundle,
            self._render(bundle),
            generation.generation_sha256,
            certificate,
            (("failure", reason),),
        )

    def compilation_report(self, source_id: str) -> dict[str, Any]:
        return self.store.language_report(source_id)

    @staticmethod
    def _claim(candidate: Candidate, field) -> AuthorizedClaim:
        atom = next(item for item in field.atoms if item.atom_id == candidate.atom_id)
        text = atom.canonical_text if candidate.polarity > 0 else f"Not: {atom.canonical_text}"
        evidence = tuple(
            sorted(
                {
                    *(
                        item.provenance_id
                        for item in field.provenance
                        if item.record_type == "atom" and item.record_id == candidate.atom_id
                    ),
                    *(
                        next(
                            item.provenance_id
                            for item in field.factors
                            if item.factor_id == factor_id
                        )
                        for factor_id in candidate.supporting_factor_ids
                    ),
                }
            )
        )
        return AuthorizedClaim(
            digest((candidate.atom_id, candidate.polarity, evidence)),
            text,
            candidate.atom_id,
            candidate.polarity,
            evidence,
        )

    def _authorize(self, field, certificate: EquilibriumCertificate) -> AuthorizedResultBundle:
        if not certificate.verified:
            base = AuthorizedResultBundle(
                "",
                "quarantine",
                (),
                (),
                ";".join(certificate.failure_codes) or "verification failed",
                (),
                (),
                (),
                certificate.certificate_sha256,
            )
            return replace(base, authorization_sha256=digest(base.payload()))
        claims = ()
        alternatives = ()
        if certificate.selected is not None:
            claims = (self._claim(certificate.selected, field),)
        if certificate.disposition == "alternatives":
            alternatives = tuple(self._claim(item, field) for item in certificate.candidates)
        support_ids = {
            evidence for claim in (*claims, *alternatives) for evidence in claim.evidence_ids
        }
        opposing_factor_ids = (
            set(certificate.selected.opposing_factor_ids) if certificate.selected else set()
        )
        opposing_ids = {
            item.provenance_id for item in field.factors if item.factor_id in opposing_factor_ids
        }
        by_provenance = {item.provenance_id: item for item in field.provenance}
        uncertainty = None if certificate.disposition == "answer" else certificate.disposition
        base = AuthorizedResultBundle(
            "",
            certificate.disposition,
            claims,
            alternatives,
            uncertainty,
            tuple(by_provenance[item] for item in sorted(support_ids)),
            tuple(by_provenance[item] for item in sorted(opposing_ids)),
            ("claims", "evidence", "opposition", "uncertainty"),
            certificate.certificate_sha256,
        )
        return replace(base, authorization_sha256=digest(base.payload()))

    def _render(self, bundle: AuthorizedResultBundle) -> RenderedResult:
        evidence = tuple(
            sorted(
                {
                    item.provenance_id
                    for item in (*bundle.supporting_evidence, *bundle.opposing_evidence)
                }
            )
        )
        if bundle.disposition == "answer":
            text = " ".join(item.text for item in bundle.claims)
        elif bundle.disposition == "tension":
            text = f"The field supports: {' '.join(item.text for item in bundle.claims)} Conflicting evidence is present."
        elif bundle.disposition == "alternatives":
            text = "The field supports alternatives: " + "; ".join(
                item.text for item in bundle.alternatives
            )
        elif bundle.disposition == "unknown":
            text = "The field does not contain sufficient applicable support for an answer."
        elif bundle.disposition == "clarification_required":
            text = "A structured request or clarification is required."
        elif bundle.disposition == "unsupported_cycle":
            text = "The applicable field contains a cycle unsupported by this prototype."
        elif bundle.disposition == "incomplete_equilibrium":
            text = "The field did not reach a verified equilibrium."
        else:
            text = "The result failed independent verification and was quarantined."
        fallback = RenderedResult(
            bundle.disposition,
            text,
            "bea-deterministic/1",
            tuple(item.claim_id for item in (*bundle.claims, *bundle.alternatives)),
            evidence,
        )
        if self.decoder_transport is None:
            return fallback
        try:
            proposal = self.decoder_transport(plain(bundle))
            if not isinstance(proposal, dict) or set(proposal) != {
                "text",
                "claim_ids",
                "evidence_ids",
            }:
                raise ValueError("DECODER_SCHEMA_INVALID")
            if set(proposal["claim_ids"]) != set(fallback.claim_ids) or set(
                proposal["evidence_ids"]
            ) != set(evidence):
                raise ValueError("DECODER_AUTHORIZATION_INVALID")
            return RenderedResult(
                bundle.disposition,
                str(proposal["text"]),
                "bea-fluent-proposal/1",
                fallback.claim_ids,
                evidence,
            )
        except (RuntimeError, TypeError, ValueError):
            return replace(fallback, diagnostics=("DECODER_PROPOSAL_REJECTED",))

    def retract(self, source_id: str, *, idempotency_key: str) -> MutationReceipt:
        return self.store.retract(source_id, idempotency_key=idempotency_key)

    def inspect(self, session_id: str | None = None) -> dict[str, Any]:
        field = self.store.load_generation()
        return {
            "revision": self.root.revision if self.root else None,
            "generation_sha256": field.generation_sha256,
            "atom_count": len(field.atoms),
            "factor_count": len(field.factors),
            "opaque_evidence_count": len(field.opaque_evidence),
            "active_source_ids": field.active_source_ids,
            "field_mode": "literal_full_field",
            "session_id": session_id,
        }

    def source(self, source_id: str) -> dict[str, Any]:
        path = self.store.root_dir / "sources" / f"{source_id}.json"
        if not path.is_file():
            raise ValueError("SOURCE_NOT_FOUND")
        value = json.loads(path.read_text(encoding="utf-8"))
        return {key: item for key, item in value.items() if key not in {"archive_path"}}

    def evidence(self, session_id: str) -> tuple[dict[str, Any], ...]:
        field = self.store.load_generation()
        return tuple(plain(item) for item in field.provenance)

    def verify(self, generation: str | None = None) -> dict[str, Any]:
        return self.store.verify(generation)

    def replay(self, result_sha256: str) -> dict[str, Any]:
        record = self.store.result(result_sha256)
        request = _request_from_dict(record["request"])
        answer = self.ask_program(request, store_result=False)
        verified = (
            answer.canonical.authorization_sha256 == record["authorization_sha256"]
            and answer.certificate.certificate_sha256 == record["certificate_sha256"]
            and answer.response.response_text == record["response_text"]
        )
        return {
            "verified": verified,
            "result_sha256": result_sha256,
            "generation_sha256": request.pinned_generation_sha256,
            "provider_free": True,
        }

    def certificate(self, result_sha256: str) -> dict[str, Any]:
        return dict(self.store.result(result_sha256)["certificate"])

    def clear_session(self, session_id: str, *, idempotency_key: str) -> MutationReceipt:
        generation = self.store.active_generation_sha256
        return MutationReceipt("committed", idempotency_key, generation, generation, ())

    def close(self) -> None:
        return None
