"""Independent sealed-program checks for ISLQ-1."""

from __future__ import annotations

import math

from .contracts import digest


def verify_projection(projection):
    failures = []
    expected_pairs = len({item["subject"] for item in projection["relations"]}
                         | {item["object"] for item in projection["relations"]})
    if len(projection["relations"]) != expected_pairs * (expected_pairs - 1) * 3:
        failures.append("PAIR_COVERAGE")
    for item in projection["relations"]:
        if item["energy"] is not None and not math.isfinite(item["energy"]):
            failures.append("NONFINITE_ENERGY")
        witness = item["witness"]
        if witness is not None and not 0.0 < witness[2] <= 1.0:
            failures.append("IDENTITY_WEIGHT")
    payload = (
        projection["hypothesis_counts"], projection["state_count"],
        projection["state_sha256"],
        tuple((item["subject"], item["object"], item["relation"], item["energy"],
               item["positive_mass"], item["opposing_mass"], item["witness"],
               item["trace_sha256"]) for item in projection["relations"]),
    )
    return {
        "verified": not failures, "failure_codes": tuple(failures),
        "certificate_sha256": digest(("islq-projection-certificate/1", payload, tuple(failures))),
    }
