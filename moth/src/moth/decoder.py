"""Authorization and deterministic rendering of verified latent state."""

from __future__ import annotations

from typing import Any

from .hashing import digest


def authorize(
    certificate: Any,
    field: Any,
    evidence_text: dict[str, str],
    target: str,
    program: Any | None = None,
) -> dict[str, Any]:
    if not certificate.verified:
        raise ValueError("BEA_CERTIFICATE_UNVERIFIED")
    selected = certificate.selected.value if certificate.disposition == "answer" and certificate.selected else None
    disposition = selected or (
        "unknown" if certificate.disposition in {"unknown", "alternatives", "tension"}
        else certificate.disposition
    )
    factor_map = {item.factor_id: item for item in field.factors}
    provenance_map = {item.provenance_id: item for item in field.provenance}
    decisive = certificate.selected.supporting_factor_ids if certificate.selected else ()
    evidence_ids = []
    evidence = []
    lineage = []
    for factor_id in decisive:
        factor = factor_map.get(factor_id)
        if not factor:
            continue
        provenance = provenance_map.get(factor.provenance_id)
        if provenance and provenance.provenance_id in evidence_text:
            evidence_ids.append(provenance.provenance_id)
            evidence.append(
                (provenance.provenance_id, provenance.source_id, evidence_text[provenance.provenance_id])
            )
        lineage.append(f"{factor.operator}:{factor.factor_id}->{factor.outcome.atom_id}")
    if selected and program is not None:
        support = next(
            (row for row in program.decision_support if row[0] == selected),
            None,
        )
        hypothesis_map = {item.hypothesis_id: item for item in program.predicates}
        provenance_by_record = {item.record_id: item for item in field.provenance}
        if support:
            for hypothesis_id in support[2]:
                hypothesis = hypothesis_map.get(hypothesis_id)
                provenance = provenance_by_record.get(hypothesis_id)
                if not hypothesis or not provenance:
                    continue
                if provenance.provenance_id not in evidence_ids:
                    evidence_ids.append(provenance.provenance_id)
                    evidence.append(
                        (
                            provenance.provenance_id,
                            provenance.source_id,
                            evidence_text[provenance.provenance_id],
                        )
                    )
                lineage.append(
                    f"{hypothesis.predicate}({','.join(hypothesis.arguments)})"
                )
            lineage.append(f"decision({program.target_serial},{selected})")
    claim_text = (
        f"The verified review disposition for {target} is {disposition}."
        if disposition in {"approve", "request_changes", "reject", "unknown"}
        else f"The review for {target} could not reach a complete equilibrium."
    )
    claim_id = digest((target, disposition, tuple(evidence_ids)), "moth/authorized-claim/1")
    bundle = {
        "disposition": disposition,
        "selected": selected,
        "target": target,
        "claims": ((claim_id, claim_text),),
        "evidence": tuple(evidence),
        "lineage": tuple(lineage),
        "certificate_sha256": certificate.certificate_sha256,
        "candidate_rows": tuple(
            (
                item.value,
                item.activation,
                item.opposition,
                item.margin,
                bool(certificate.selected and item.atom_id == certificate.selected.atom_id),
            )
            for item in certificate.candidates
            if item.polarity == 1
        ),
    }
    bundle["authorization_sha256"] = digest(bundle, "moth/authorization/1")
    return bundle


def deterministic_render(bundle: dict[str, Any]) -> str:
    lines = [
        f"Decision: {bundle['disposition']}",
        f"Target: {bundle['target']}",
        f"Reason: {bundle['claims'][0][1]}",
    ]
    if bundle["evidence"]:
        lines.append("Evidence:")
        lines.extend(f"- {source}: {text}" for _identifier, source, text in bundle["evidence"])
    lines.append(f"Verification: {bundle['certificate_sha256']}")
    return "\n".join(lines)
