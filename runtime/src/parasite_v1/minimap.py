"""Immutable sparse field artifacts and deterministic minimap planning for Root v6."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from .contracts import (
    ExclusionCertificate,
    IdentityPostingManifest,
    InferenceWorkCounters,
    PromptBoundary,
    PromptMumbrane,
    RequestMinimap,
    RootProgram,
    SourceSpan,
    canonical,
    digest,
)
from .field import LoadedMumbrane
from .frontier import optimize_frontier, verify_frontier_independent


def _sha_file(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(canonical(value), encoding="utf-8")
    os.replace(temporary, path)


def _span(text: str) -> SourceSpan:
    encoded = text.encode()
    return SourceSpan(0, len(text), 0, len(encoded), text)


@dataclass(frozen=True, slots=True)
class _Node:
    mumbrane_id: str
    source_id: str
    tier: str
    scope_id: str
    confidence: float
    authority: float
    polarity: str
    modality: str
    inbound_texts: tuple[str, ...]
    outbound_texts: tuple[str, ...]
    inbound_keys: tuple[str, ...]
    outbound_keys: tuple[str, ...]
    content_row: int
    inbound_start: int
    inbound_end: int
    outbound_start: int
    outbound_end: int
    context_start: int
    context_end: int
    relation_families: tuple[str, ...] = ()


class MinimapFieldStore:
    """V6 sparse sidecars plus content-addressed identity posting blocks.

    This is deliberately independent of the historical dense FieldStore.  It is the
    v6 storage path used by both the benchmark and future request orchestration.
    """

    def __init__(self, workspace: str | Path, root: RootProgram):
        if root.revision not in {"parasite-root/vector-native-6", "parasite-root/vector-native-7", "parasite-root/vector-native-12", "parasite-root/vector-native-13", "parasite-root/vector-native-14", "parasite-root/vector-native-15"}:
            raise ValueError("MINIMAP_ROOT_REQUIRED")
        self.workspace = Path(workspace)
        self.root = root
        self.workspace.mkdir(parents=True, exist_ok=True)
        self._manifest: dict[str, Any] | None = None
        self._generation: str | None = None
        self._nodes_by_id: dict[str, _Node] = {}

    def _artifact_path(self, value: str | Path) -> Path:
        """Resolve a sealed vector path after a workspace directory is moved."""
        path = Path(value)
        if path.exists():
            return path
        if not path.is_absolute():
            return self.workspace / path
        for index in range(len(path.parts) - 1, -1, -1):
            if path.parts[index] == "vectors":
                relocated = self.workspace.joinpath(*path.parts[index:]).resolve()
                if relocated.is_relative_to(self.workspace) and relocated.exists():
                    return relocated
        return path

    def publish(self, mumbranes: tuple[LoadedMumbrane, ...], *, parent: str | None = None) -> str:
        if len(mumbranes) > self.root.field_limit:
            raise ValueError("FIELD_LIMIT_EXCEEDED")
        ordered = tuple(sorted(mumbranes, key=lambda item: item.mumbrane_id))
        nodes, arrays = self._sparsify(ordered)
        vectors_payload = self.workspace / "vectors" / f".{os.getpid()}.npz"
        vectors_payload.parent.mkdir(parents=True, exist_ok=True)
        with vectors_payload.open("wb") as handle:
            np.savez(handle, **arrays)
            handle.flush()
            os.fsync(handle.fileno())
        vector_sha = _sha_file(vectors_payload)
        vectors = self.workspace / "vectors" / f"{vector_sha}.npz"
        if not vectors.exists():
            os.replace(vectors_payload, vectors)
        else:
            vectors_payload.unlink(missing_ok=True)
        inbound, outbound = self._posting_blocks(nodes)
        base = {
            "revision": "minimap-field/1", "root_sha256": self.root.sha256,
            "parent_generation_sha256": parent, "vector_sha256": vector_sha,
            "vector_path": str(vectors), "nodes": nodes,
            "inbound_blocks": inbound, "outbound_blocks": outbound,
        }
        generation = digest(base)
        manifest = {**base, "generation_sha256": generation}
        _atomic_json(self.workspace / "generations" / generation / "manifest.json", manifest)
        _atomic_json(self.workspace / "active.json", {"generation_sha256": generation})
        self.open(generation)
        return generation

    def open(self, generation: str | None = None) -> str:
        if generation is None:
            generation = json.loads((self.workspace / "active.json").read_text(encoding="utf-8"))["generation_sha256"]
        path = self.workspace / "generations" / generation / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        base = {key: value for key, value in manifest.items() if key != "generation_sha256"}
        if digest(base) != generation or manifest["root_sha256"] != self.root.sha256:
            raise ValueError("MINIMAP_MANIFEST_CORRUPT")
        if _sha_file(self._artifact_path(manifest["vector_path"])) != manifest["vector_sha256"]:
            raise ValueError("VECTOR_HASH_MISMATCH")
        self._manifest, self._generation = manifest, generation
        self._nodes_by_id = {item["mumbrane_id"]: _Node(**item) for item in manifest["nodes"]}
        return generation

    @property
    def generation(self) -> str:
        if self._generation is None:
            return self.open()
        return self._generation

    def posting_manifest(self) -> IdentityPostingManifest:
        manifest = self._require()
        inbound = tuple(sorted((str(key), str(value)) for key, value in manifest["inbound_blocks"].items()))
        outbound = tuple(sorted((str(key), str(value)) for key, value in manifest["outbound_blocks"].items()))
        base = {"generation_sha256": self.generation, "inbound_blocks": inbound, "outbound_blocks": outbound}
        return IdentityPostingManifest(**base, manifest_sha256=digest(base))

    def lookup(self, direction: str, identity_key: str) -> tuple[tuple[str, ...], str]:
        manifest = self._require()
        blocks = manifest[f"{direction}_blocks"]
        shard = self._shard(identity_key)
        checksum = blocks.get(shard)
        if checksum is None:
            return (), ""
        path = self.workspace / "postings" / direction / f"{checksum}.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        if digest(payload) != checksum:
            raise ValueError("POSTING_BLOCK_CORRUPT")
        return tuple(payload.get(identity_key, ())), checksum

    def metadata(self, mumbrane_id: str) -> _Node:
        self._require()
        try:
            return self._nodes_by_id[mumbrane_id]
        except KeyError as exc:
            raise ValueError("MUMBRANE_NOT_FOUND") from exc

    def load(self, identifiers: tuple[str, ...]) -> tuple[LoadedMumbrane, ...]:
        manifest = self._require()
        by_id = self._nodes_by_id
        if len(identifiers) > int(self.root.minimap_value("active_window_limit")):
            raise ValueError("ACTIVE_WINDOW_LIMIT_EXCEEDED")
        nodes = [by_id[item] for item in identifiers]
        with np.load(self._artifact_path(manifest["vector_path"]), allow_pickle=False) as values:
            self._validate_sparse(values, len(by_id))
            output = []
            for item in nodes:
                inbound = values["inbound_values"][item.inbound_start:item.inbound_end]
                outbound = values["outbound_values"][item.outbound_start:item.outbound_end]
                context = values["context_values"][item.context_start:item.context_end]
                text = f"{item.mumbrane_id}."
                output.append(LoadedMumbrane(
                    item.mumbrane_id, item.source_id, digest(item.source_id.encode()), item.tier,
                    None, _span(text), values["content"][item.content_row], inbound, outbound,
                    context, item.authority, item.confidence, True, item.polarity, item.modality,
                    item.scope_id, None, None, tuple(_span(value) for value in item.inbound_texts),
                    tuple(_span(value) for value in item.outbound_texts), (), ("conditional",),
                    False, "none", (*item.inbound_texts, *item.outbound_texts), (), (),
                    item.inbound_texts, item.outbound_texts, item.inbound_keys, item.outbound_keys,
                ))
        return tuple(output)

    def all_ids(self) -> tuple[str, ...]:
        return tuple(item["mumbrane_id"] for item in self._require()["nodes"])

    def _require(self) -> dict[str, Any]:
        if self._manifest is None:
            self.open()
        assert self._manifest is not None
        return self._manifest

    def _posting_blocks(self, nodes: tuple[dict[str, Any], ...]) -> tuple[dict[str, str], dict[str, str]]:
        results = []
        for direction in ("inbound", "outbound"):
            shards: dict[str, dict[str, list[str]]] = {}
            for item in nodes:
                for key in item[f"{direction}_keys"]:
                    shard = self._shard(key)
                    shards.setdefault(shard, {}).setdefault(key, []).append(item["mumbrane_id"])
            checksums = {}
            for shard, rows in shards.items():
                payload = {key: tuple(sorted(value)) for key, value in sorted(rows.items())}
                checksum = digest(payload)
                path = self.workspace / "postings" / direction / f"{checksum}.json"
                if not path.exists():
                    _atomic_json(path, payload)
                checksums[shard] = checksum
            results.append(checksums)
        return results[0], results[1]

    def _sparsify(self, mumbranes: tuple[LoadedMumbrane, ...]) -> tuple[tuple[dict[str, Any], ...], dict[str, np.ndarray]]:
        content, inbound, outbound, context = [], [], [], []
        nodes = []
        for index, item in enumerate(mumbranes):
            values = {"content_row": index}
            content.append(np.asarray(item.content, dtype=np.float32))
            for name, target, rows in (
                ("inbound", inbound, item.inbound), ("outbound", outbound, item.outbound),
                ("context", context, item.context),
            ):
                values[f"{name}_start"] = len(target)
                target.extend(np.asarray(rows, dtype=np.float32))
                values[f"{name}_end"] = len(target)
            nodes.append({
                "mumbrane_id": item.mumbrane_id, "source_id": item.source_id, "tier": item.tier,
                "scope_id": item.scope_id, "confidence": item.confidence, "authority": item.authority,
                "polarity": item.polarity, "modality": item.modality,
                "relation_families": item.relation_families,
                "inbound_texts": item.inbound_identity_texts,
                "outbound_texts": item.outbound_identity_texts,
                "inbound_keys": item.inbound_identity_keys,
                "outbound_keys": item.outbound_identity_keys, **values,
            })
        empty = lambda values: np.asarray(values, dtype=np.float32).reshape((-1, 384))
        arrays = {"content": empty(content), "inbound_values": empty(inbound),
                  "outbound_values": empty(outbound), "context_values": empty(context)}
        return tuple(nodes), arrays

    @staticmethod
    def _validate_sparse(values: Any, count: int) -> None:
        if set(values.files) != {"content", "inbound_values", "outbound_values", "context_values"}:
            raise ValueError("SPARSE_VECTOR_SCHEMA_INVALID")
        if values["content"].shape != (count, 384):
            raise ValueError("VECTOR_DIMENSION_INVALID")
        for name in values.files:
            if (
                values[name].dtype != np.float32
                or values[name].ndim != 2
                or values[name].shape[1] != 384
                or not np.isfinite(values[name]).all()
            ):
                raise ValueError("VECTOR_DIMENSION_INVALID")
            if len(values[name]) and not np.allclose(np.linalg.norm(values[name], axis=1), 1.0, atol=1e-5):
                raise ValueError("VECTOR_NORM_INVALID")

    @staticmethod
    def _shard(key: str) -> str:
        return hashlib.sha256(key.encode()).hexdigest()[0]


def build_minimap(store: MinimapFieldStore, start_key: str, goal_key: str) -> RequestMinimap:
    """Independently address the full field through postings, not through vector scans."""
    root = store.root
    work = InferenceWorkCounters()
    visited_blocks: set[str] = set()

    def lookup(direction: str, key: str) -> tuple[str, ...]:
        nonlocal work
        rows, checksum = store.lookup(direction, key)
        if checksum:
            visited_blocks.add(checksum)
        work = replace(work, posting_visits=work.posting_visits + len(rows))
        return rows

    def node(identifier: str) -> _Node:
        nonlocal work
        work = replace(work, metadata_loads=work.metadata_loads + 1)
        return store.metadata(identifier)

    def walk(direction: str, first: str, terminal: str) -> tuple[str, ...]:
        path: list[str] = []
        key = first
        for _ in range(int(root.frontier_value("maximum_path_length"))):
            candidates = lookup(direction, key)
            if not candidates:
                raise ValueError("FRONTIER_EXHAUSTED")
            if len(candidates) != 1:
                raise ValueError("FRONTIER_BRANCHING_UNSUPPORTED")
            identifier = candidates[0]
            if identifier in path:
                raise ValueError("UNSUPPORTED_CYCLE")
            current = node(identifier)
            path.append(identifier)
            keys = current.outbound_keys if direction == "inbound" else current.inbound_keys
            if terminal in keys:
                return tuple(path)
            if len(keys) != 1:
                raise ValueError("FRONTIER_BRANCHING_UNSUPPORTED")
            key = keys[0]
        raise ValueError("PATH_LIMIT_EXCEEDED")

    forward = walk("inbound", start_key, goal_key)
    backward = walk("outbound", goal_key, start_key)
    backward = tuple(reversed(backward))
    unresolved = () if forward == backward else ("FORWARD_BACKWARD_DISAGREEMENT",)
    transitions = tuple(pairwise(forward))
    reasons = tuple((identifier, "forward_backward_exact_identity") for identifier in forward)
    certificate_base = {
        "generation_sha256": store.generation, "visited_blocks": tuple(sorted(visited_blocks)),
        "excluded_count": len(store.all_ids()) - len(forward),
        "boundary_keys": (start_key, goal_key), "unresolved_exclusions": unresolved,
    }
    certificate = ExclusionCertificate(**certificate_base, certificate_sha256=digest(certificate_base))
    base = {
        "generation_sha256": store.generation, "start_key": start_key, "goal_key": goal_key,
        "active_mumbrane_ids": forward, "transitions": transitions,
        "inclusion_reasons": reasons, "exclusion_certificate": certificate, "work": work,
    }
    return RequestMinimap(**base, minimap_sha256=digest(base))


def build_open_minimap(store: MinimapFieldStore, start_key: str) -> RequestMinimap:
    """Bounded exact-identity expansion for a Root v14 open-ended request."""
    root = store.root
    if root.revision not in {"parasite-root/vector-native-14", "parasite-root/vector-native-15"}:
        raise ValueError("OPEN_MINIMAP_ROOT_REQUIRED")
    work = InferenceWorkCounters()
    visited_blocks: set[str] = set()
    active: set[str] = set()
    transitions: set[tuple[str, str]] = set()
    reasons: dict[str, str] = {}

    def lookup(direction: str, key: str) -> tuple[str, ...]:
        nonlocal work
        rows, checksum = store.lookup(direction, key)
        if checksum:
            visited_blocks.add(checksum)
        work = replace(work, posting_visits=work.posting_visits + len(rows))
        return rows

    def node(identifier: str) -> _Node:
        nonlocal work
        work = replace(work, metadata_loads=work.metadata_loads + 1)
        return store.metadata(identifier)

    frontier: list[tuple[str, tuple[str, ...], frozenset[str]]] = [
        (start_key, (), frozenset({start_key}))
    ]
    for _depth in range(root.maximum_depth):
        next_frontier: list[tuple[str, tuple[str, ...], frozenset[str]]] = []
        for identity_key, path, seen_keys in frontier:
            for identifier in lookup("inbound", identity_key):
                if identifier in path:
                    raise ValueError("UNSUPPORTED_CYCLE")
                current = node(identifier)
                current_path = (*path, identifier)
                active.add(identifier)
                reasons.setdefault(identifier, "open_goal_exact_identity_reachable")
                if len(active) > int(root.minimap_value("active_window_limit")):
                    raise ValueError("OPEN_MINIMAP_LIMIT_EXCEEDED")
                if len(current_path) > 1:
                    transitions.add((current_path[-2], identifier))
                for outbound in current.outbound_keys:
                    if outbound in seen_keys:
                        raise ValueError("UNSUPPORTED_CYCLE")
                    next_frontier.append((outbound, current_path, seen_keys | {outbound}))
            if root.revision == "parasite-root/vector-native-15":
                for identifier in lookup("outbound", identity_key):
                    current = node(identifier)
                    if not set(current.relation_families) & {"identity", "membership", "attribute", "authorship", "kinship", "location"}:
                        continue
                    if identifier in path:
                        raise ValueError("UNSUPPORTED_CYCLE")
                    current_path = (*path, identifier)
                    active.add(identifier)
                    reasons.setdefault(identifier, "open_goal_typed_reverse_relation")
                    if len(active) > int(root.minimap_value("active_window_limit")):
                        raise ValueError("OPEN_MINIMAP_LIMIT_EXCEEDED")
                    if len(current_path) > 1:
                        transitions.add((current_path[-2], identifier))
                    for inbound_key in current.inbound_keys:
                        if inbound_key not in seen_keys:
                            next_frontier.append((inbound_key, current_path, seen_keys | {inbound_key}))
        frontier = next_frontier
        if not frontier:
            break
    if not active:
        raise ValueError("OPEN_GOAL_UNREACHABLE")
    ordered = tuple(sorted(active))
    certificate_base = {
        "generation_sha256": store.generation, "visited_blocks": tuple(sorted(visited_blocks)),
        "excluded_count": len(store.all_ids()) - len(ordered),
        "boundary_keys": (start_key, "*"), "unresolved_exclusions": (),
    }
    certificate = ExclusionCertificate(**certificate_base, certificate_sha256=digest(certificate_base))
    base = {
        "generation_sha256": store.generation, "start_key": start_key, "goal_key": "*",
        "active_mumbrane_ids": ordered, "transitions": tuple(sorted(transitions)),
        "inclusion_reasons": tuple(sorted(reasons.items())),
        "exclusion_certificate": certificate, "work": work,
    }
    return RequestMinimap(**base, minimap_sha256=digest(base))


def execute_minimap(
    store: MinimapFieldStore, minimap: RequestMinimap,
) -> tuple[Any, Any, InferenceWorkCounters]:
    """Materialize only the certified minimap and reuse the tested frontier optimiser."""
    if minimap.exclusion_certificate.unresolved_exclusions:
        raise ValueError(minimap.exclusion_certificate.unresolved_exclusions[0])
    values = store.load(minimap.active_mumbrane_ids)
    first, last = values[0], values[-1]
    start_key, goal_key = minimap.start_key, minimap.goal_key
    start_slot = first.inbound_identity_keys.index(start_key)
    goal_slot = last.outbound_identity_keys.index(goal_key)
    prompt_text = f"Given {first.inbound_identity_texts[start_slot]}, what follows at {last.outbound_identity_texts[goal_slot]}?"
    boundary = PromptBoundary(
        f"minimap:{minimap.minimap_sha256[:12]}", digest(prompt_text.encode()), prompt_text,
        (_span(first.inbound_identity_texts[start_slot]),), (_span(last.outbound_identity_texts[goal_slot]),),
        (), "global", None, (), "brief", "m" * 64,
    )
    rows = (
        PromptMumbrane("minimap-start", boundary.request_id, "start", boundary.start_spans[0],
                       tuple(float(value) for value in first.inbound[start_slot]), 0.0, "m" * 64,
                       first.inbound_identity_texts[start_slot], start_key),
        PromptMumbrane("minimap-goal", boundary.request_id, "goal", boundary.goal_spans[0],
                       tuple(float(value) for value in last.outbound[goal_slot]), 0.0, "m" * 64,
                       last.outbound_identity_texts[goal_slot], goal_key),
    )
    proposal = optimize_frontier(store.root, boundary, store.generation, values, rows)
    _oracle, result = verify_frontier_independent(proposal, store.root, boundary, store.generation, values, rows)
    work = replace(minimap.work, vector_loads=len(values), optimizer_evaluations=len(values),
                   oracle_evaluations=len(values), transition_evaluations=max(0, len(values) - 1))
    return proposal, result, work
