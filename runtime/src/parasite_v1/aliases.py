"""Deterministic, fail-closed alias clustering for Root v15."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from .contracts import digest, normalized_anchor_text
from .field import LoadedMumbrane


def canonicalize(mumbranes: tuple[LoadedMumbrane, ...]) -> tuple[tuple[LoadedMumbrane, ...], tuple[dict[str, Any], ...], dict[str, str]]:
    """Fallback for old v15 generations without a sealed link artifact."""
    names: dict[str, set[str]] = {}
    for item in mumbranes:
        for text, key in (*zip(item.inbound_identity_texts, item.inbound_identity_keys, strict=True),
                          *zip(item.outbound_identity_texts, item.outbound_identity_keys, strict=True)):
            names.setdefault(key, set()).add(normalized_anchor_text(text))
    parent = {key: key for key in names}

    def find(value: str) -> str:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    def join(left: str, right: str) -> None:
        left, right = find(left), find(right)
        if left != right:
            parent[max(left, right)] = min(left, right)

    links = []
    members: dict[str, list[str]] = {}
    for key in names:
        members.setdefault(find(key), []).append(key)
    canonical = {key: digest(("alias-cluster-v1", tuple(sorted(values))))
                 for values in members.values() for key in values}
    output = tuple(replace(
        item,
        inbound_identity_keys=tuple(canonical[key] for key in item.inbound_identity_keys),
        outbound_identity_keys=tuple(canonical[key] for key in item.outbound_identity_keys),
    ) for item in mumbranes)
    return output, tuple(links), canonical
