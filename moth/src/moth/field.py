"""Effective-field composition helpers."""

from __future__ import annotations

from typing import Any


def enforce_field_limits(artifacts: list[dict[str, Any]], limits: dict[str, int]) -> None:
    if len(artifacts) > int(limits["scoped_sources"]):
        raise ValueError("SCOPE_TOO_LARGE")
    executable = sum(
        1 for artifact in artifacts for sentence in artifact["sentences"] if sentence["executable"]
    )
    if executable > int(limits["executable_sentences"]):
        raise ValueError("SCOPE_TOO_LARGE")


def field_summary(artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "sources": len(artifacts),
        "sentences": sum(len(item["sentences"]) for item in artifacts),
        "executable_sentences": sum(
            1 for item in artifacts for sentence in item["sentences"] if sentence["executable"]
        ),
        "tokens": sum(len(item["tokens"]) for item in artifacts),
        "source_ids": sorted(item["source"]["source_id"] for item in artifacts),
    }

