"""Isolated Moth conversational signed-reasoning runtime."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from parasite_v1.bea.contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    FieldGeneration,
    Provenance,
    RequestProgram,
    SignedLiteral,
    TargetPattern,
)
from parasite_v1.bea.solver import solve
from parasite_v1.bea.verifier import verify as verify_bea
from parasite_v1.contracts import SourceSpan
from parasite_v1.contracts import digest as bea_digest

from moth.hashing import digest, plain, seal, verify_seal
from moth.runtime import MothRuntime
from moth.sessions import split_live_turn

from .contracts import (
    GroundedConversationProgram,
    GRQAuthorization,
    GRQRequest,
    GRQResult,
    PropositionRef,
    SignedFact,
    SignedRule,
)
from .grammar import ParsedFact, ParsedRule, parse_question, parse_statement
from .projection_verifier import verify_projection
from .semantic_oracle import verify_certificate as verify_oracle


def load_dimension(path: str | Path) -> dict[str, Any]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if "dimension_sha256" not in value:
        value = seal(value, "dimension_sha256", "moth-grq/dimension/1")
    verify_seal(value, "dimension_sha256", "moth-grq/dimension/1")
    if value.get("revision") != "moth-grq-dimension/1":
        raise ValueError("GRQ_DIMENSION_REVISION_INVALID")
    return value


def _program_hash(program: GroundedConversationProgram) -> str:
    return digest(
        (
            program.request_id,
            program.session_id,
            program.persistent_generation_sha256,
            program.overlay_generation_sha256,
            program.dimension_sha256,
            program.target,
            program.facts,
            program.rules,
            program.rejected,
            program.graph_depth,
            program.source_inventory_sha256,
        ),
        "moth-grq/program/1",
    )


def _graph_depth(rules: list[SignedRule]) -> int:
    from collections import defaultdict, deque

    nodes = {
        (*proposition.key, polarity)
        for rule in rules
        for proposition, polarity in (*rule.premises, (rule.consequent, rule.consequent_polarity))
    }
    outgoing = defaultdict(list)
    indegree = dict.fromkeys(nodes, 0)
    for rule in rules:
        outcome = (*rule.consequent.key, rule.consequent_polarity)
        for proposition, polarity in rule.premises:
            premise = (*proposition.key, polarity)
            outgoing[premise].append(outcome)
            indegree[outcome] += 1
    queue = deque(node for node, value in indegree.items() if value == 0)
    depth = dict.fromkeys(nodes, 0)
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for child in outgoing[node]:
            depth[child] = max(depth[child], depth[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    if seen != len(nodes):
        raise ValueError("UNSUPPORTED_CYCLE")
    result = max(depth.values(), default=0)
    if result > 8:
        raise ValueError("GRQ_DEPTH_LIMIT")
    return result


def ground(
    *,
    request_id: str,
    session_id: str,
    question: str,
    artifacts: list[dict[str, Any]],
    persistent_generation_sha256: str,
    overlay_generation_sha256: str | None,
    dimension: dict[str, Any],
) -> GroundedConversationProgram:
    _construction, target = parse_question(question)
    facts: list[SignedFact] = []
    rules: list[SignedRule] = []
    rejected = []
    statement_count = 0
    for artifact in artifacts:
        source = artifact["source"]
        for sentence in artifact["sentences"]:
            statement_count += 1
            if not sentence["executable"]:
                rejected.append((source["source_id"], sentence["sentence_id"], "sentence_too_long"))
                continue
            parsed = parse_statement(sentence["text"])
            if parsed is None:
                rejected.append(
                    (source["source_id"], sentence["sentence_id"], "unregistered_construction")
                )
                continue
            common = (
                source["source_id"],
                sentence["sentence_id"],
                sentence["char_start"],
                sentence["char_end"],
                sentence["byte_start"],
                sentence["byte_end"],
                float(source["authority"]),
                source["independent_source_key"],
            )
            if isinstance(parsed, ParsedFact):
                base = (parsed.proposition, parsed.polarity, *common, parsed.construction_id)
                facts.append(SignedFact(digest(base, "moth-grq/fact/1"), *base))
            elif isinstance(parsed, ParsedRule):
                base = (
                    parsed.premises,
                    parsed.consequent,
                    parsed.consequent_polarity,
                    *common,
                    parsed.construction_id,
                )
                rules.append(SignedRule(digest(base, "moth-grq/rule/1"), *base))
    objects = {item.proposition.object_serial for item in facts}
    states = {item.proposition.state_serial for item in facts}
    for rule in rules:
        for proposition, _polarity in (*rule.premises, (rule.consequent, rule.consequent_polarity)):
            objects.add(proposition.object_serial)
            states.add(proposition.state_serial)
    limits = dimension["limits"]
    if (
        statement_count > int(limits["statements"])
        or len(objects) > int(limits["objects"])
        or len(states) > int(limits["states"])
        or len(rules) > int(limits["rules"])
    ):
        raise ValueError("GRQ_PROGRAM_RESOURCE_LIMIT")
    graph_depth = _graph_depth(rules)
    inventory = digest(
        tuple(
            sorted(
                (artifact["source"]["source_id"], artifact["artifact_sha256"])
                for artifact in artifacts
            )
        ),
        "moth-grq/source-inventory/1",
    )
    base = GroundedConversationProgram(
        "",
        request_id,
        session_id,
        persistent_generation_sha256,
        overlay_generation_sha256,
        dimension["dimension_sha256"],
        target,
        tuple(sorted(facts, key=lambda item: item.fact_id)),
        tuple(sorted(rules, key=lambda item: item.rule_id)),
        tuple(sorted(rejected)),
        graph_depth,
        inventory,
    )
    return replace(base, program_sha256=_program_hash(base))


def _atom(proposition: PropositionRef) -> FieldAtom:
    atom_id = digest(proposition.key, "moth-grq/holds-atom/1")
    return FieldAtom(
        atom_id,
        "holds",
        proposition.key,
        "Proposition",
        f"holds({proposition.object_surface},{proposition.state_surface})",
    )


def lower(
    program: GroundedConversationProgram,
    artifacts: list[dict[str, Any]],
    root: BEARoot,
) -> tuple[FieldGeneration, RequestProgram, dict[str, str]]:
    source_map = {item["source"]["source_id"]: item["source"] for item in artifacts}
    atoms: dict[str, FieldAtom] = {}
    factors: list[FieldFactor] = []
    provenance: list[Provenance] = []
    evidence: dict[str, str] = {}

    def add_atom(proposition: PropositionRef) -> str:
        atom = _atom(proposition)
        atoms.setdefault(atom.atom_id, atom)
        return atom.atom_id

    add_atom(program.target)
    for fact in program.facts:
        atom_id = add_atom(fact.proposition)
        source = source_map[fact.source_id]
        text = source["text"][fact.char_start : fact.char_end]
        span = SourceSpan(fact.char_start, fact.char_end, fact.byte_start, fact.byte_end, text)
        provenance_id = digest((fact.fact_id, source["source_sha256"]), "moth-grq/provenance/1")
        provenance.append(
            Provenance(
                provenance_id,
                fact.source_id,
                source["source_sha256"],
                "signed_fact",
                fact.fact_id,
                span,
            )
        )
        evidence[provenance_id] = text
        factors.append(
            FieldFactor(
                digest(("fact", fact.fact_id), "moth-grq/factor/1"),
                "asserts",
                (),
                SignedLiteral(atom_id, fact.polarity),
                fact.source_id,
                source["source_sha256"],
                fact.independent_source_key,
                fact.authority,
                1.0,
                1.0,
                source["reality_id"],
                source["scope_id"],
                source.get("valid_from"),
                source.get("valid_to"),
                provenance_id,
            )
        )

    dimension_sha = program.dimension_sha256
    for rule in program.rules:
        source = source_map[rule.source_id]
        text = source["text"][rule.char_start : rule.char_end]
        span = SourceSpan(rule.char_start, rule.char_end, rule.byte_start, rule.byte_end, text)
        provenance_id = digest((rule.rule_id, source["source_sha256"]), "moth-grq/provenance/1")
        provenance.append(
            Provenance(
                provenance_id,
                rule.source_id,
                source["source_sha256"],
                "signed_rule",
                rule.rule_id,
                span,
            )
        )
        evidence[provenance_id] = text
        enabled_id = digest(rule.rule_id, "moth-grq/enabled-atom/1")
        atoms[enabled_id] = FieldAtom(
            enabled_id, "enabled", (rule.rule_id,), "Rule", f"enabled({rule.rule_id})"
        )
        factors.append(
            FieldFactor(
                digest(("enabled", rule.rule_id), "moth-grq/factor/1"),
                "asserts",
                (),
                SignedLiteral(enabled_id, 1),
                rule.source_id,
                source["source_sha256"],
                rule.independent_source_key,
                rule.authority,
                1.0,
                1.0,
                source["reality_id"],
                source["scope_id"],
                source.get("valid_from"),
                source.get("valid_to"),
                provenance_id,
            )
        )
        inputs = [SignedLiteral(enabled_id, 1)]
        inputs.extend(
            SignedLiteral(add_atom(proposition), polarity)
            for proposition, polarity in rule.premises
        )
        outcome = SignedLiteral(add_atom(rule.consequent), rule.consequent_polarity)
        factors.append(
            FieldFactor(
                digest(("implies", rule.rule_id), "moth-grq/factor/1"),
                "all_implies",
                tuple(inputs),
                outcome,
                f"dimension:{dimension_sha}",
                dimension_sha,
                f"dimension:{dimension_sha}",
                1.0,
                1.0,
                1.0,
                root.reality_id,
                "global",
                None,
                None,
                provenance_id,
            )
        )
    if len(atoms) > 128 or len(factors) > 256:
        raise ValueError("GRQ_PROGRAM_RESOURCE_LIMIT")
    groups: dict[str, set[str]] = {}
    for factor in factors:
        groups.setdefault(factor.independent_source_key, set()).add(factor.source_id)
    base_field = FieldGeneration(
        "",
        None,
        root.sha256,
        program.dimension_sha256,
        tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
        tuple(sorted(factors, key=lambda item: item.factor_id)),
        (("moth_grq_program_sha256", program.program_sha256),),
        tuple(sorted(provenance, key=lambda item: item.provenance_id)),
        tuple((key, tuple(sorted(values))) for key, values in sorted(groups.items())),
        tuple(sorted(source_map)),
        (),
    )
    field = replace(base_field, generation_sha256=bea_digest(base_field.payload()))
    base_request = RequestProgram(
        "",
        program.request_id,
        root.tenant_id,
        root.reality_id,
        program.session_id,
        field.generation_sha256,
        TargetPattern("holds", program.target.key, "Proposition"),
        (),
        "global",
        None,
        (("alternative_margin", 0.05), ("minimum_independent_sources", 1)),
        64,
    )
    request = replace(base_request, request_sha256=bea_digest(base_request.payload()))
    return field, request, evidence


def _target_state(certificate: Any, field: FieldGeneration, target: PropositionRef):
    target_id = _atom(target).atom_id
    row = next(item for item in certificate.state.atom_states if item.atom_id == target_id)
    if certificate.disposition == "tension":
        disposition = "tension"
    elif certificate.disposition == "answer" and certificate.selected is not None:
        disposition = "true" if certificate.selected.polarity == 1 else "false"
    elif certificate.disposition == "unknown":
        disposition = "unknown"
    else:
        disposition = certificate.disposition
    return disposition, row


def _authorization(
    certificate: Any,
    field: FieldGeneration,
    target: PropositionRef,
    evidence: dict[str, str],
) -> GRQAuthorization:
    disposition, _row = _target_state(certificate, field, target)
    factor_map = {item.factor_id: item for item in field.factors}
    provenance_map = {item.provenance_id: item for item in field.provenance}
    decisive = set(certificate.decisive_factor_ids)
    if certificate.selected:
        decisive.update(certificate.selected.supporting_factor_ids)
        decisive.update(certificate.selected.opposing_factor_ids)
    evidence_ids, lineage = [], []
    for factor_id in sorted(decisive):
        factor = factor_map.get(factor_id)
        if factor is None:
            continue
        lineage.append(
            f"{factor.operator}:{factor.factor_id}->{factor.outcome.atom_id}:{factor.outcome.polarity}"
        )
        provenance = provenance_map.get(factor.provenance_id)
        if provenance and provenance.provenance_id in evidence:
            evidence_ids.append(provenance.provenance_id)
    claim_id = digest((target.key, disposition, tuple(sorted(set(evidence_ids)))), "moth-grq/claim/1")
    base = GRQAuthorization(
        "",
        disposition,
        target,
        claim_id,
        tuple(sorted(set(evidence_ids))),
        tuple(lineage),
        certificate.certificate_sha256,
    )
    return replace(
        base,
        authorization_sha256=digest(
            (
                base.disposition,
                base.target,
                base.claim_id,
                base.evidence_ids,
                base.lineage,
                base.certificate_sha256,
            ),
            "moth-grq/authorization/1",
        ),
    )


def _render(authorization: GRQAuthorization) -> str:
    target = authorization.target
    return "\n".join(
        (
            f"Status: {authorization.disposition}",
            f"Target: {target.object_surface} is {target.state_surface}",
            f"Evidence: {len(authorization.evidence_ids)} grounded span(s)",
            f"Verification: {authorization.certificate_sha256}",
        )
    )


class GeneralReasoningEngine:
    def __init__(
        self,
        workspace: str | Path,
        dimension_path: str | Path,
        encoder: Any | None = None,
        artifact_base: str | Path | None = None,
    ):
        self.moth = MothRuntime(workspace, encoder)
        self.store = self.moth.store
        self.artifact_base = (
            Path(artifact_base) if artifact_base is not None else self.store.base / "grq"
        )
        self.dimension = load_dimension(dimension_path)

    def _store_artifact(self, directory: str, identity: str, payload: Any) -> Path:
        path = self.artifact_base / directory / f"{identity}.json"
        if not path.exists():
            self.store.write_json(path, payload)
        return path

    @property
    def encoder_calls(self) -> int:
        return int(getattr(self.moth._encoder, "calls", 0))

    @classmethod
    def initialize(
        cls,
        workspace: str | Path,
        root_template: str | Path,
        model_path: str | Path,
        parasite_root_path: str | Path,
        dimension_path: str | Path,
        encoder: Any | None = None,
    ) -> GeneralReasoningEngine:
        MothRuntime.initialize(
            workspace, root_template, model_path, parasite_root_path, []
        )
        return cls(workspace, dimension_path, encoder)

    def add_user_turn(self, session_id: str, text: str, turn_index: int) -> str:
        source_id = f"grq-{session_id}-{turn_index:02d}"
        artifact_hash, _ = self.moth.compile(
            source_id=source_id,
            text=text,
            tier="secondary",
            scope_id="global",
            independent_source_key=f"session:{session_id}:user",
            session_id=session_id,
            persistent=False,
        )
        base = self.store.base / "sessions" / session_id
        active_path = base / "active.json"
        with self.store.lock():
            previous = self.store.read_json(active_path) if active_path.exists() else None
            turn_payload = {
                "session_id": session_id,
                "text": text,
                "artifact_sha256": artifact_hash,
                "compiled": True,
                "created_ns": turn_index,
            }
            turn_hash = digest(turn_payload, "moth/session-turn/1")
            turn_payload["turn_sha256"] = turn_hash
            self.store.write_json(base / "turns" / f"{turn_hash}.json", turn_payload)
            active_turns = list(previous["active_turns"] if previous else []) + [turn_hash]
            overlay = {
                "parent_sha256": previous["overlay_sha256"] if previous else None,
                "session_id": session_id,
                "active_turns": active_turns,
            }
            overlay["overlay_sha256"] = digest(overlay, "moth/session-overlay/1")
            self.store.write_json(base / "overlays" / f"{overlay['overlay_sha256']}.json", overlay)
            self.store.write_json(active_path, overlay)
        return turn_hash

    def ask(
        self,
        *,
        case_id: str,
        checkpoint_id: str,
        session_id: str,
        question: str,
    ) -> GRQResult:
        before_calls = self.encoder_calls
        artifacts = self.store.scoped_artifacts(session_id, "global")
        persistent = self.store.current_generation()["generation_sha256"]
        overlay = self.store.overlay(session_id)
        program = ground(
            request_id=f"{case_id}:{checkpoint_id}",
            session_id=session_id,
            question=question,
            artifacts=artifacts,
            persistent_generation_sha256=persistent,
            overlay_generation_sha256=overlay["overlay_sha256"] if overlay else None,
            dimension=self.dimension,
        )
        request_base = GRQRequest(
            "",
            program.request_id,
            session_id,
            question,
            program.program_sha256,
            program.target,
        )
        grq_request = replace(
            request_base,
            request_sha256=digest(
                (
                    request_base.request_id,
                    request_base.session_id,
                    request_base.question,
                    request_base.program_sha256,
                    request_base.target,
                ),
                "moth-grq/request/1",
            ),
        )
        root = BEARoot.load(self.moth.root["parasite_root_path"])
        field, request, evidence = lower(program, artifacts, root)
        projection = verify_projection(program, artifacts, field, request)
        if not projection.verified:
            raise ValueError("GRQ_PROJECTION_QUARANTINE:" + ",".join(projection.failure_codes))
        certificate = verify_bea(field, request, root, solve(field, request, root))
        if not certificate.verified:
            raise ValueError("GRQ_BEA_QUARANTINE:" + ",".join(certificate.failure_codes))
        oracle_ok, oracle_failures = verify_oracle(plain(field), plain(certificate))
        if not oracle_ok:
            raise ValueError("GRQ_ORACLE_QUARANTINE:" + ",".join(oracle_failures))
        if self.encoder_calls != before_calls:
            raise ValueError("GRQ_REQUEST_TIME_ENCODER_CALL")
        authorization = _authorization(certificate, field, program.target, evidence)
        disposition, state = _target_state(certificate, field, program.target)
        response = _render(authorization)
        base_result = GRQResult(
            "",
            case_id,
            checkpoint_id,
            disposition,
            program.target,
            state.positive,
            state.negative,
            state.tension,
            program.program_sha256,
            field.generation_sha256,
            request.request_sha256,
            projection.certificate_sha256,
            certificate.certificate_sha256,
            authorization.authorization_sha256,
            authorization.evidence_ids,
            authorization.lineage,
            response,
            (
                ("dimension", self.dimension["dimension_sha256"]),
                ("moth_root", self.moth.root["root_sha256"]),
            ),
        )
        result = replace(
            base_result,
            result_sha256=digest(
                tuple(
                    getattr(base_result, name)
                    for name in base_result.__slots__
                    if name != "result_sha256"
                ),
                "moth-grq/result/1",
            ),
        )
        for directory, identity, payload in (
            ("programs", program.program_sha256, plain(program)),
            ("request-contracts", grq_request.request_sha256, plain(grq_request)),
            ("fields", field.generation_sha256, plain(field)),
            ("requests", request.request_sha256, plain(request)),
            ("projection", projection.certificate_sha256, plain(projection)),
            ("certificates", certificate.certificate_sha256, plain(certificate)),
            ("authorizations", authorization.authorization_sha256, plain(authorization)),
            ("results", result.result_sha256, plain(result)),
        ):
            self._store_artifact(directory, identity, payload)
        self._store_artifact(
            "replay",
            result.result_sha256,
            {
                "result": plain(result),
                "program": plain(program),
                "field": plain(field),
                "request": plain(request),
                "grq_request": plain(grq_request),
                "projection": plain(projection),
                "certificate": plain(certificate),
                "authorization": plain(authorization),
                "artifacts": artifacts,
                "question": question,
                "evidence": evidence,
            },
        )
        return result

    def replay(self, result_sha256: str) -> GRQResult:
        """Recompute projection, equilibrium, authorization and output without encoding."""
        store_ok, store_failures = self.store.verify()
        if not store_ok:
            raise ValueError("GRQ_REPLAY_STORE_QUARANTINE:" + ",".join(store_failures))
        bundle = self.store.read_json(
            self.artifact_base / "replay" / f"{result_sha256}.json"
        )
        stored = bundle["result"]
        persisted_result = self.store.read_json(
            self.artifact_base / "results" / f"{result_sha256}.json"
        )
        if persisted_result != stored:
            raise ValueError("GRQ_REPLAY_STORED_RESULT_MISMATCH")
        expected_program = bundle["program"]
        before_calls = self.encoder_calls
        program = ground(
            request_id=expected_program["request_id"],
            session_id=expected_program["session_id"],
            question=bundle["question"],
            artifacts=bundle["artifacts"],
            persistent_generation_sha256=expected_program[
                "persistent_generation_sha256"
            ],
            overlay_generation_sha256=expected_program["overlay_generation_sha256"],
            dimension=self.dimension,
        )
        if program.program_sha256 != expected_program["program_sha256"]:
            raise ValueError("GRQ_REPLAY_PROGRAM_MISMATCH")
        if plain(program) != expected_program:
            raise ValueError("GRQ_REPLAY_PROGRAM_CONTENT_MISMATCH")
        root = BEARoot.load(self.moth.root["parasite_root_path"])
        field, request, evidence = lower(program, bundle["artifacts"], root)
        if field.generation_sha256 != stored["field_sha256"]:
            raise ValueError("GRQ_REPLAY_FIELD_MISMATCH")
        if request.request_sha256 != stored["request_sha256"]:
            raise ValueError("GRQ_REPLAY_REQUEST_MISMATCH")
        if plain(field) != bundle["field"] or plain(request) != bundle["request"]:
            raise ValueError("GRQ_REPLAY_LOWERING_CONTENT_MISMATCH")
        projection = verify_projection(program, bundle["artifacts"], field, request)
        if not projection.verified:
            raise ValueError("GRQ_REPLAY_PROJECTION_QUARANTINE")
        if plain(projection) != bundle["projection"]:
            raise ValueError("GRQ_REPLAY_PROJECTION_CERTIFICATE_MISMATCH")
        certificate = verify_bea(field, request, root, solve(field, request, root))
        if not certificate.verified:
            raise ValueError("GRQ_REPLAY_BEA_QUARANTINE")
        if plain(certificate) != bundle["certificate"]:
            raise ValueError("GRQ_REPLAY_BEA_CERTIFICATE_MISMATCH")
        oracle_ok, oracle_failures = verify_oracle(plain(field), plain(certificate))
        if not oracle_ok:
            raise ValueError("GRQ_REPLAY_ORACLE_QUARANTINE:" + ",".join(oracle_failures))
        authorization = _authorization(certificate, field, program.target, evidence)
        if plain(authorization) != bundle["authorization"]:
            raise ValueError("GRQ_REPLAY_AUTHORIZATION_MISMATCH")
        disposition, state = _target_state(certificate, field, program.target)
        base_result = GRQResult(
            "",
            stored["case_id"],
            stored["checkpoint_id"],
            disposition,
            program.target,
            state.positive,
            state.negative,
            state.tension,
            program.program_sha256,
            field.generation_sha256,
            request.request_sha256,
            projection.certificate_sha256,
            certificate.certificate_sha256,
            authorization.authorization_sha256,
            authorization.evidence_ids,
            authorization.lineage,
            _render(authorization),
            (
                ("dimension", self.dimension["dimension_sha256"]),
                ("moth_root", self.moth.root["root_sha256"]),
            ),
        )
        replayed = replace(
            base_result,
            result_sha256=digest(
                tuple(
                    getattr(base_result, name)
                    for name in base_result.__slots__
                    if name != "result_sha256"
                ),
                "moth-grq/result/1",
            ),
        )
        if plain(replayed) != stored or replayed.result_sha256 != result_sha256:
            raise ValueError("GRQ_REPLAY_RESULT_MISMATCH")
        if self.encoder_calls != before_calls:
            raise ValueError("GRQ_REPLAY_ENCODER_CALL")
        return replayed

    def chat_turn(
        self,
        *,
        case_id: str,
        session_id: str,
        text: str,
        turn_index: int,
    ) -> tuple[str | None, GRQResult | None]:
        statements, question = split_live_turn(text)
        turn_hash = None
        if statements:
            turn_hash = self.add_user_turn(session_id, " ".join(statements), turn_index)
        result = (
            self.ask(
                case_id=case_id,
                checkpoint_id=f"turn-{turn_index}",
                session_id=session_id,
                question=question,
            )
            if question
            else None
        )
        return turn_hash, result
