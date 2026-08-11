"""Deterministic derived indexes. Canonical Mumbranes remain the authority."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .contracts import (
    CoverageCertificate,
    DocumentCompilation,
    MinimapCell,
    RegionBinding,
    RequestCompilation,
    SourceEnvelope,
    stable_hash,
)

_TERM = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{1,63}")
_STOP = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "with"}


def terms(text: str) -> tuple[str, ...]:
    return tuple(sorted({value.casefold() for value in _TERM.findall(text) if value.casefold() not in _STOP}))


@dataclass(frozen=True, slots=True)
class DerivedIndex:
    generation_hash: str
    source_ids: tuple[tuple[str, tuple[str, ...]], ...]
    kinds: tuple[tuple[str, tuple[str, ...]], ...]
    lexical: tuple[tuple[str, tuple[str, ...]], ...]
    adjacency: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    regions: tuple[RegionBinding, ...]
    minimap_cells: tuple[MinimapCell, ...]
    manifest_hash: str

    def as_dict(self) -> dict:
        return asdict(self)


def _groups(values: tuple[str, ...], size: int) -> tuple[tuple[str, ...], ...]:
    return tuple(values[index:index + size] for index in range(0, len(values), size))


def _minimap(record_terms: dict[str, tuple[str, ...]], leaf_limit: int = 64, fanout: int = 16) -> tuple[MinimapCell, ...]:
    current: list[MinimapCell] = []
    all_cells: list[MinimapCell] = []
    for members in _groups(tuple(sorted(record_terms)), leaf_limit):
        lexical = tuple(sorted({term for member in members for term in record_terms[member]}))
        digest = stable_hash([0, members, lexical])
        current.append(MinimapCell(stable_hash(["cell", digest]), 0, None, (), members, lexical, digest))
    all_cells.extend(current)
    level = 1
    parent_of: dict[str, str] = {}
    while len(current) > 1:
        parents: list[MinimapCell] = []
        for group in _groups(tuple(row.cell_id for row in current), fanout):
            children = tuple(row for row in current if row.cell_id in set(group))
            members = tuple(sorted({member for child in children for member in child.member_ids}))
            lexical = tuple(sorted({term for child in children for term in child.lexical_terms}))
            digest = stable_hash([level, group, members, lexical])
            cell_id = stable_hash(["cell", digest])
            parents.append(MinimapCell(cell_id, level, None, group, members, lexical, digest))
            parent_of.update({child: cell_id for child in group})
        all_cells.extend(parents)
        current = parents
        level += 1
    return tuple(
        MinimapCell(row.cell_id, row.level, parent_of.get(row.cell_id), row.child_ids, row.member_ids, row.lexical_terms, row.summary_hash)
        for row in all_cells
    )


def build_index(envelope: SourceEnvelope, compilation: DocumentCompilation, generation_hash: str) -> DerivedIndex:
    source_ids = ((envelope.source_id, tuple(sorted(row.record_id for row in compilation.records))),)
    kind_map: dict[str, list[str]] = {}
    lexical_map: dict[str, list[str]] = {}
    for row in compilation.records:
        kind_map.setdefault(row.kind, []).append(row.record_id)
        for term in terms(row.text):
            lexical_map.setdefault(term, []).append(row.record_id)
    adjacency: dict[str, list[tuple[str, str]]] = {}
    for relation in compilation.relations:
        members = tuple(node_id for _, node_id in relation.ports)
        for member in members:
            adjacency.setdefault(member, []).append((relation.relation_id, next((value for value in members if value != member), member)))
    record_terms = {row.record_id: terms(row.text) for row in compilation.records}
    cells = _minimap(record_terms)
    regions = tuple(RegionBinding(
        row.record_id, envelope.tenant_id, envelope.reality_id, envelope.scope_key,
        envelope.valid_from, envelope.valid_to,
    ) for row in compilation.records)
    payload = {
        "generation": generation_hash,
        "source": source_ids,
        "kinds": kind_map,
        "lexical": lexical_map,
        "adjacency": adjacency,
        "regions": [asdict(row) for row in regions],
        "cells": [asdict(row) for row in cells],
    }
    return DerivedIndex(
        generation_hash,
        source_ids,
        tuple(sorted((key, tuple(sorted(values))) for key, values in kind_map.items())),
        tuple(sorted((key, tuple(sorted(values))) for key, values in lexical_map.items())),
        tuple(sorted((key, tuple(sorted(values))) for key, values in adjacency.items())),
        regions,
        cells,
        stable_hash(payload),
    )


def index_from_dict(value: dict) -> DerivedIndex:
    return DerivedIndex(
        str(value["generation_hash"]),
        tuple((str(key), tuple(rows)) for key, rows in value["source_ids"]),
        tuple((str(key), tuple(rows)) for key, rows in value["kinds"]),
        tuple((str(key), tuple(rows)) for key, rows in value["lexical"]),
        tuple((str(key), tuple(tuple(item) for item in rows)) for key, rows in value["adjacency"]),
        tuple(RegionBinding(**row) for row in value.get("regions", [])),
        tuple(MinimapCell(**{**row, "child_ids": tuple(row["child_ids"]), "member_ids": tuple(row["member_ids"]), "lexical_terms": tuple(row["lexical_terms"])}) for row in value["minimap_cells"]),
        str(value["manifest_hash"]),
    )


def merge_indexes(indexes: tuple[DerivedIndex, ...], generation_hash: str) -> DerivedIndex:
    source: dict[str, set[str]] = {}
    kinds: dict[str, set[str]] = {}
    lexical: dict[str, set[str]] = {}
    adjacency: dict[str, set[tuple[str, str]]] = {}
    regions: dict[str, RegionBinding] = {}
    for index in indexes:
        for key, rows in index.source_ids:
            source.setdefault(key, set()).update(rows)
        for key, rows in index.kinds:
            kinds.setdefault(key, set()).update(rows)
        for key, rows in index.lexical:
            lexical.setdefault(key, set()).update(rows)
        for key, rows in index.adjacency:
            adjacency.setdefault(key, set()).update(rows)
        for row in index.regions:
            if row.mumbrane_id in regions and regions[row.mumbrane_id] != row:
                raise ValueError("INDEX_REGION_COLLISION")
            regions[row.mumbrane_id] = row
    record_terms: dict[str, tuple[str, ...]] = {
        member: tuple(sorted(term for term, members in lexical.items() if member in members))
        for member in regions
    }
    cells = _minimap(record_terms)
    source_rows = tuple(sorted((key, tuple(sorted(rows))) for key, rows in source.items()))
    kind_rows = tuple(sorted((key, tuple(sorted(rows))) for key, rows in kinds.items()))
    lexical_rows = tuple(sorted((key, tuple(sorted(rows))) for key, rows in lexical.items()))
    adjacency_rows = tuple(sorted((key, tuple(sorted(rows))) for key, rows in adjacency.items()))
    region_rows = tuple(sorted(regions.values(), key=lambda row: row.mumbrane_id))
    manifest = stable_hash([generation_hash, source_rows, kind_rows, lexical_rows, adjacency_rows, [asdict(row) for row in region_rows], [asdict(row) for row in cells]])
    return DerivedIndex(generation_hash, source_rows, kind_rows, lexical_rows, adjacency_rows, region_rows, cells, manifest)


def route(
    index: DerivedIndex,
    request: RequestCompilation,
    *,
    tenant_id: str,
    reality_id: str,
    scope_key: str = "global",
    at_time: int | None = None,
    maximum_mumbranes: int = 512,
) -> CoverageCertificate:
    lexical = dict(index.lexical)
    adjacency = dict(index.adjacency)
    compatible = {
        row.mumbrane_id for row in index.regions
        if row.tenant_id == tenant_id and row.reality_id == reality_id
        and row.scope_key == scope_key
        and (at_time is None or row.valid_from is None or row.valid_from <= at_time)
        and (at_time is None or row.valid_to is None or at_time <= row.valid_to)
    }
    selected = {member for term in request.route_terms for member in lexical.get(term.casefold(), ()) if member in compatible}
    frontier = sorted(selected)
    relation_ids: set[str] = set()
    boundary: set[str] = set()
    while frontier:
        member = frontier.pop(0)
        for relation_id, neighbor in adjacency.get(member, ()):
            if neighbor not in compatible:
                continue
            proposed_size = len(selected | {neighbor}) + len(relation_ids | {relation_id})
            if proposed_size > maximum_mumbranes:
                boundary.add(relation_id)
                continue
            relation_ids.add(relation_id)
            if neighbor not in selected:
                selected.add(neighbor)
                frontier.append(neighbor)
    selected_all = tuple(sorted(selected | relation_ids))
    cells = tuple(sorted(row.cell_id for row in index.minimap_cells if set(row.member_ids) & selected))
    payload = [index.generation_hash, request.request_hash, selected_all, cells, tuple(sorted(boundary)), not boundary]
    return CoverageCertificate(index.generation_hash, request.request_hash, selected_all, cells, tuple(sorted(boundary)), not boundary, stable_hash(payload))


__all__ = ["DerivedIndex", "build_index", "index_from_dict", "merge_indexes", "route", "terms"]
