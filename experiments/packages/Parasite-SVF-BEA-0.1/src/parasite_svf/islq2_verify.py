"""Independent structural checks for ISLQ-2 sealed projections and lowering."""

from __future__ import annotations

import math

from .contracts import digest


def verify_projection(projection):
    failures = []
    sentence_count = len(projection["hypothesis_counts"])
    if len(projection["relations"]) != sentence_count * (sentence_count - 1) * 3:
        failures.append("PAIR_COVERAGE")
    if len(projection["unknowns"]) != sentence_count * (sentence_count - 1):
        failures.append("UNKNOWN_COVERAGE")
    by_pair = {}
    for item in projection["relations"]:
        if item["energy"] is not None and not math.isfinite(item["energy"]):
            failures.append("NONFINITE_RELATION_ENERGY")
        if not math.isfinite(item["unknown_energy"]):
            failures.append("NONFINITE_UNKNOWN_ENERGY")
        witness = item["witness"]
        if witness is not None and not 0.0 < witness["identity_weight"] <= 1.0:
            failures.append("IDENTITY_WEIGHT")
        by_pair.setdefault((item["subject"], item["object"]), []).append(item)
    for rows in by_pair.values():
        total = sum(item["positive_mass"] for item in rows) + rows[0]["unknown_mass"]
        if abs(total - 1.0) > 1e-12:
            failures.append("MASS_NORMALIZATION")
        if len({item["unknown_energy"] for item in rows}) != 1:
            failures.append("UNKNOWN_DISAGREEMENT")
    payload = (
        projection["hypothesis_counts"],
        projection["state_count"],
        projection["state_sha256"],
        projection["unknowns"],
        projection["relations"],
        tuple(failures),
    )
    return {
        "verified": not failures,
        "failure_codes": tuple(failures),
        "certificate_sha256": digest(("islq2-projection-certificate/1", payload)),
    }


def verify_lowering(field, projection):
    failures = []
    expected_atoms = len(projection["relations"])
    if len(field.atoms) != expected_atoms:
        failures.append("ATOM_COVERAGE")
    if len(field.factors) != expected_atoms * 2:
        failures.append("FACTOR_COVERAGE")
    if any(factor.operator != "asserts" or factor.inputs for factor in field.factors):
        failures.append("UNWITNESSED_COMPOSITION")
    payload = (
        field.generation_sha256,
        tuple(atom.atom_id for atom in field.atoms),
        tuple(factor.factor_id for factor in field.factors),
        tuple(failures),
    )
    return {
        "verified": not failures,
        "failure_codes": tuple(failures),
        "certificate_sha256": digest(("islq2-lowering-certificate/1", payload)),
    }
