"""Exact vector retrieval and Root-governed G7 activation for Parasite v0.7."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ltm.compiler.contracts import digest, plain
from topology_field_ir.codec import read_vector_sidecar
from topology_g6.schemas import ReasoningProblem
from topology_g7.optimize import reconcile
from topology_g7.schemas import ReconciliationProblem, SoftFactor, SoftVariable


def _sha256_file(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _unit(value: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(value))
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("FIELD_VECTOR_INVALID")
    return value / norm


def _cosine(left: np.ndarray, right: np.ndarray) -> float:
    return float(np.clip(np.dot(left, right), 0.0, 1.0))


@dataclass(frozen=True, slots=True)
class FieldMumbrane:
    mumbrane_id: str
    source_id: str
    source_sha256: str
    tier: str
    session_id: str | None
    text: str
    address_text: str
    content: np.ndarray
    slots: tuple[np.ndarray, ...]
    controls: tuple[str, ...]
    authority: float
    sequence: int
    raw: dict[str, Any]


@dataclass(frozen=True, slots=True)
class RetrievalHit:
    mumbrane: FieldMumbrane
    content_score: float
    slot_score: float
    authority_score: float
    recency: float
    score: float

    def public(self) -> dict[str, Any]:
        return {
            "mumbrane_id": self.mumbrane.mumbrane_id,
            "source_id": self.mumbrane.source_id,
            "tier": self.mumbrane.tier,
            "text": self.mumbrane.text,
            "content_score": self.content_score,
            "slot_score": self.slot_score,
            "authority_score": self.authority_score,
            "recency": self.recency,
            "score": self.score,
        }


class FieldEngine:
    """Ponytail: exact O(n) scan is the right index until 100k rows is measured slow."""

    def __init__(self, store, root: dict[str, Any]):
        self.store = store
        self.root = root
        self.policy = root["activation"]
        self.optimizer = root["optimizer"]
        self._validate_policy()

    def _validate_policy(self) -> None:
        policy = self.policy
        required = {
            "maximum_indexed_mumbranes", "retrieval_seed_count", "maximum_working_mumbranes",
            "maximum_selected_mumbranes", "maximum_relation_hops", "maximum_mumbranes_per_source",
            "minimum_retrieval_score", "content_similarity_weight", "slot_similarity_weight",
            "authority_weight", "tier_priors", "recency_half_life_turns",
        }
        if set(policy) != required:
            raise ValueError("ROOT_ACTIVATION_POLICY_INVALID")
        weights = [policy[name] for name in (
            "content_similarity_weight", "slot_similarity_weight", "authority_weight")]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0
               for value in weights) or not math.isclose(sum(weights), 1.0, abs_tol=1e-9):
            raise ValueError("ROOT_RETRIEVAL_WEIGHTS_INVALID")
        if set(policy["tier_priors"]) != {"primary", "weight", "secondary"}:
            raise ValueError("ROOT_TIER_PRIORS_INVALID")
        if any(not 0 <= float(value) <= 1 for value in policy["tier_priors"].values()):
            raise ValueError("ROOT_TIER_PRIORS_INVALID")
        for name in ("maximum_indexed_mumbranes", "retrieval_seed_count",
                     "maximum_working_mumbranes", "maximum_selected_mumbranes",
                     "maximum_mumbranes_per_source", "recency_half_life_turns"):
            if not isinstance(policy[name], int) or policy[name] <= 0:
                raise ValueError("ROOT_ACTIVATION_LIMIT_INVALID")
        if not 0 <= policy["minimum_retrieval_score"] <= 1:
            raise ValueError("ROOT_RETRIEVAL_THRESHOLD_INVALID")
        if (not isinstance(policy["maximum_relation_hops"], int) or
                not 0 <= policy["maximum_relation_hops"] <= 64 or
                policy["retrieval_seed_count"] > policy["maximum_working_mumbranes"] or
                policy["maximum_working_mumbranes"] > policy["maximum_indexed_mumbranes"]):
            raise ValueError("ROOT_ACTIVATION_LIMIT_INVALID")
        optimizer_required = {
            "lane", "maximum_steps", "maximum_evaluations", "learning_rate",
            "backtracking_retries", "convergence_tolerance", "accepted_energy_tolerance",
            "decision_margin", "activation_threshold", "response_support_threshold",
            "abstention_threshold", "query_centroid_weight",
        }
        path_required = {
            "maximum_hops", "beam_width", "maximum_paths", "allowed_operators",
            "query_anchor", "edge_prize", "node_cost", "edge_cost", "hub_penalty",
            "conflict_penalty", "minimum_shared_mention_tokens", "minimum_shared_mention_chars",
        }
        lane = self.optimizer.get("lane")
        expected = optimizer_required | (path_required if lane == "root-flow-energy/1" else set())
        if set(self.optimizer) != expected or lane not in {"g7-evidence-centroid/1", "root-flow-energy/1"}:
            raise ValueError("ROOT_OPTIMIZER_POLICY_INVALID")
        for name in ("maximum_steps", "maximum_evaluations", "backtracking_retries"):
            if not isinstance(self.optimizer[name], int) or self.optimizer[name] <= 0:
                raise ValueError("ROOT_OPTIMIZER_LIMIT_INVALID")
        for name in ("learning_rate", "convergence_tolerance"):
            value = self.optimizer[name]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError("ROOT_OPTIMIZER_VALUE_INVALID")
        for name in ("accepted_energy_tolerance", "decision_margin", "activation_threshold",
                     "response_support_threshold", "abstention_threshold", "query_centroid_weight"):
            value = self.optimizer[name]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError("ROOT_OPTIMIZER_VALUE_INVALID")
        if lane == "root-flow-energy/1":
            for name in ("maximum_hops", "beam_width", "maximum_paths",
                         "minimum_shared_mention_tokens", "minimum_shared_mention_chars"):
                if not isinstance(self.optimizer[name], int) or self.optimizer[name] <= 0:
                    raise ValueError("ROOT_PATH_LIMIT_INVALID")
            if self.optimizer["maximum_hops"] > 64 or self.optimizer["maximum_paths"] < self.optimizer["beam_width"]:
                raise ValueError("ROOT_PATH_LIMIT_INVALID")
            allowed = self.optimizer["allowed_operators"]
            active = set(self.root["compiler"]["active_relations"])
            if (not isinstance(allowed, list) or not allowed or len(allowed) != len(set(allowed)) or
                    not set(allowed) <= active):
                raise ValueError("ROOT_PATH_OPERATORS_INVALID")
            for name in ("query_anchor", "edge_prize", "node_cost", "edge_cost",
                         "hub_penalty", "conflict_penalty"):
                value = self.optimizer[name]
                if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                    raise ValueError("ROOT_PATH_FACTOR_INVALID")

    @staticmethod
    def _vector(path: Path, ref: dict[str, Any]) -> np.ndarray:
        row = read_vector_sidecar(path, ref["sidecar_sha256"], ref["row_index"], ref["row_sha256"])
        value = np.asarray(row, dtype=np.float64)
        if value.shape != (ref["dimension"],) or not np.isfinite(value).all():
            raise ValueError("FIELD_VECTOR_INVALID")
        return _unit(value)

    def _records(self, session_id: str) -> tuple[tuple[str, int, dict[str, Any]], ...]:
        evidence = self.store.data["evidence"]
        rows = []
        for tier, values in (("primary", evidence.get("primary", ())),
                             ("weight", evidence.get("base", ())),
                             ("secondary", evidence.get("sessions", {}).get(session_id, ()))):
            rows.extend((tier, index, row) for index, row in enumerate(values))
        return tuple(rows)

    def _load_record(self, tier: str, sequence: int, row: dict[str, Any]) -> tuple[tuple[FieldMumbrane, ...], tuple[dict[str, Any], ...]]:
        sidecar = Path(row["sidecar"])
        manifest = sidecar.with_name("manifest.json")
        if not sidecar.is_file() or not manifest.is_file():
            raise ValueError("FIELD_ARTIFACT_MISSING")
        if _sha256_file(sidecar) != row["sidecar_sha256"]:
            raise ValueError("FIELD_SIDECAR_HASH_MISMATCH")
        record = json.loads(manifest.read_text(encoding="utf-8"))
        bundle = record["bundle"]
        certificate = record["certificate"]
        if (digest(bundle) != row["bundle_fingerprint"] or
                digest(certificate) != record["certificate_fingerprint"] or
                not certificate["valid"] or certificate["bundle_fingerprint"] != row["bundle_fingerprint"] or
                bundle["root_sha256"] != self.store.data["root_sha256"] or
                bundle["sidecar_sha256"] != row["sidecar_sha256"] or
                bundle["manifest_sha256"] != row["manifest_sha256"]):
            raise ValueError("FIELD_MANIFEST_VERIFICATION_FAILED")
        source_id = bundle["mumbranes"][0]["grounding"]["source_id"]
        source = self.store.data["sources"].get(source_id)
        if not source or not source.get("active") or source["tier"] != tier:
            raise ValueError("FIELD_SOURCE_BINDING_INVALID")
        sequence = int(self.store.data["turns"].get(source_id, {}).get("sequence", sequence))
        output = []
        for mumbrane in bundle["mumbranes"]:
            refs = [mumbrane["address_vector"], mumbrane["content_vector"],
                    *(slot["vector"] for slot in mumbrane["slots"])]
            vector_policy = self.root["compiler"]["vector"]
            if any(ref["space_id"] != vector_policy["space_id"] or
                   ref["dimension"] != vector_policy["dimension"] for ref in refs):
                raise ValueError("FIELD_VECTOR_SPACE_MISMATCH")
            authority = dict(mumbrane["authority"])
            controls = tuple(sorted(item["label"] for item in mumbrane["controls"]))
            output.append(FieldMumbrane(
                mumbrane["mumbrane_id"], source_id, bundle["source_sha256"], tier,
                source.get("session_id"), mumbrane["grounding"]["text"],
                source.get("address_text", ""),
                self._vector(sidecar, mumbrane["content_vector"]),
                tuple(self._vector(sidecar, slot["vector"]) for slot in mumbrane["slots"]),
                controls, float(authority.get("authority", 1.0)), sequence, mumbrane,
            ))
        return tuple(output), tuple(bundle["relations"])

    @staticmethod
    def _address_aliases(value: str) -> tuple[str, ...]:
        def normalized(text: str) -> str:
            return " ".join(re.findall(r"[a-z0-9]+", html.unescape(text).casefold()))

        full = normalized(value)
        base = normalized(re.sub(r"\s*\([^)]*\)\s*$", "", html.unescape(value)))
        return tuple(sorted({item for item in (full, base) if len(item) >= 3}))

    @staticmethod
    def _normalized_text(value: str) -> str:
        return " ".join(re.findall(r"[a-z0-9]+", html.unescape(value).casefold()))

    def _address_bridges(self, hits: tuple[RetrievalHit, ...]) -> tuple[dict[str, Any], ...]:
        """Infer bounded, ephemeral source bridges from grounded address mentions."""
        by_source: dict[str, list[RetrievalHit]] = {}
        for hit in hits:
            by_source.setdefault(hit.mumbrane.source_id, []).append(hit)
        for values in by_source.values():
            values.sort(key=lambda hit: (int(hit.mumbrane.raw["ordinal"]), hit.mumbrane.mumbrane_id))
        edges = {}
        source_ids = sorted(by_source)
        for left_id in source_ids:
            for right_id in source_ids:
                if left_id == right_id:
                    continue
                aliases = self._address_aliases(by_source[right_id][0].mumbrane.address_text)
                if not aliases:
                    continue
                left_text = self._normalized_text(" ".join(hit.mumbrane.text for hit in by_source[left_id]))
                if not any(alias in left_text for alias in aliases):
                    continue
                for left in by_source[left_id]:
                    for right in by_source[right_id]:
                        candidate_id = digest(("working-address-bridge/1", left.mumbrane.mumbrane_id,
                                               right.mumbrane.mumbrane_id))
                        edges[candidate_id] = {
                            "candidate_id": candidate_id, "operator": "refers_to",
                            "source_mumbrane_id": left.mumbrane.mumbrane_id,
                            "target_mumbrane_id": right.mumbrane.mumbrane_id,
                            "score": 1.0, "ephemeral": True, "reason": "address-mention",
                        }
        return tuple(edges[key] for key in sorted(edges))

    def _mention_bridges(self, hits: tuple[RetrievalHit, ...]) -> tuple[dict[str, Any], ...]:
        """Create ephemeral source links from shared grounded proper-name mentions."""
        if self.optimizer.get("lane") != "root-flow-energy/1":
            return ()
        by_source: dict[str, list[RetrievalHit]] = {}
        for hit in hits:
            by_source.setdefault(hit.mumbrane.source_id, []).append(hit)
        minimum_tokens = int(self.optimizer["minimum_shared_mention_tokens"])
        minimum_chars = int(self.optimizer["minimum_shared_mention_chars"])

        def mentions(text: str) -> set[str]:
            values = set()
            pattern = rf"\b(?:[A-Z][\w'’-]*)(?:\s+(?:[A-Z][\w'’-]*)){{{minimum_tokens - 1},}}\b"
            stop = {"a", "an", "the", "this", "that", "he", "she", "it", "they", "his", "her"}
            for match in re.finditer(pattern, html.unescape(text)):
                value = self._normalized_text(match.group(0))
                if value not in stop and len(value.replace(" ", "")) >= minimum_chars:
                    values.add(value)
            return values

        names = {source: mentions(" ".join((rows[0].mumbrane.address_text,
                                             *(item.mumbrane.text for item in rows))))
                 for source, rows in by_source.items()}
        edges = {}
        for left in sorted(by_source):
            for right in sorted(by_source):
                shared = sorted(names[left] & names[right])
                if left == right or not shared:
                    continue
                left_id = min(item.mumbrane.mumbrane_id for item in by_source[left])
                right_id = min(item.mumbrane.mumbrane_id for item in by_source[right])
                candidate_id = digest(("working-shared-mention/1", left_id, right_id, shared))
                edges[candidate_id] = {
                    "candidate_id": candidate_id, "operator": "refers_to",
                    "source_mumbrane_id": left_id, "target_mumbrane_id": right_id,
                    "score": 0.9, "ephemeral": True, "reason": "shared-grounded-mention",
                    "shared_mentions": shared,
                }
        return tuple(edges[key] for key in sorted(edges))

    def _working_relations(self, relations: tuple[dict[str, Any], ...],
                           hits: tuple[RetrievalHit, ...]) -> tuple[dict[str, Any], ...]:
        selected_ids = {item.mumbrane.mumbrane_id for item in hits}
        values = {edge["candidate_id"]: edge for edge in relations
                  if edge["source_mumbrane_id"] in selected_ids and edge["target_mumbrane_id"] in selected_ids}
        values.update({edge["candidate_id"]: edge for edge in self._address_bridges(hits)})
        values.update({edge["candidate_id"]: edge for edge in self._mention_bridges(hits)})
        return tuple(values[key] for key in sorted(values))

    def catalog(self, session_id: str) -> tuple[tuple[FieldMumbrane, ...], tuple[dict[str, Any], ...], tuple[str, ...]]:
        mumbranes, relations, rejected = [], [], []
        for tier, sequence, row in self._records(session_id):
            try:
                loaded, edges = self._load_record(tier, sequence, row)
                mumbranes.extend(loaded)
                relations.extend(edges)
            except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                rejected.append(f"{row.get('bundle_fingerprint', 'unknown')}:{exc}")
        if len(mumbranes) > self.policy["maximum_indexed_mumbranes"]:
            raise ValueError("FIELD_INDEX_RESOURCE_EXHAUSTED")
        mumbranes.sort(key=lambda item: item.mumbrane_id)
        relations.sort(key=lambda item: item["candidate_id"])
        return tuple(mumbranes), tuple(relations), tuple(sorted(rejected))

    @staticmethod
    def _query(bundle: dict[str, Any], sidecar: Path) -> tuple[np.ndarray, tuple[np.ndarray, ...], tuple[dict[str, Any], ...]]:
        vectors, slots = [], []
        for mumbrane in bundle["mumbranes"]:
            vectors.append(FieldEngine._vector(sidecar, mumbrane["address_vector"]))
            slots.extend(FieldEngine._vector(sidecar, slot["vector"]) for slot in mumbrane["slots"])
        return _unit(np.mean(vectors, axis=0)), tuple(slots), tuple(bundle["mumbranes"])

    def build(self, *, session_id: str, query_bundle: dict[str, Any], query_sidecar: str | Path) -> dict[str, Any]:
        query, query_slots, query_rows = self._query(query_bundle, Path(query_sidecar))
        catalog, relations, rejected = self.catalog(session_id)
        current_sha = query_bundle["source_sha256"]
        session_rows = [item for item in catalog if item.tier == "secondary"]
        newest = max((item.sequence for item in session_rows), default=0)
        scored = []
        weights = self.policy
        for item in catalog:
            if item.source_sha256 == current_sha:
                continue
            content = _cosine(query, item.content)
            slot = float(np.mean([max(_cosine(left, right) for right in item.slots)
                                  for left in query_slots]))
            authority = item.authority * weights["tier_priors"][item.tier]
            recency = (0.5 ** ((newest - item.sequence) / weights["recency_half_life_turns"])
                       if item.tier == "secondary" else 1.0)
            score = recency * (weights["content_similarity_weight"] * content +
                               weights["slot_similarity_weight"] * slot +
                               weights["authority_weight"] * authority)
            if score >= weights["minimum_retrieval_score"]:
                scored.append(RetrievalHit(item, content, slot, authority, recency, score))
        scored.sort(key=lambda item: (-item.score, item.mumbrane.mumbrane_id))
        per_source: dict[str, int] = {}
        seeds = []
        for hit in scored:
            if per_source.get(hit.mumbrane.source_id, 0) >= weights["maximum_mumbranes_per_source"]:
                continue
            seeds.append(hit)
            per_source[hit.mumbrane.source_id] = per_source.get(hit.mumbrane.source_id, 0) + 1
            if len(seeds) == weights["retrieval_seed_count"]:
                break
        selected_ids = {item.mumbrane.mumbrane_id for item in seeds}
        relation_depth = {item.mumbrane.mumbrane_id: 0 for item in seeds}
        by_id = {item.mumbrane_id: item for item in catalog}
        expanded = list(seeds)
        if weights["maximum_relation_hops"]:
            # ponytail: bounded BFS is the smallest deterministic upgrade from one-pass expansion.
            frontier = set(selected_ids)
            for depth in range(1, weights["maximum_relation_hops"] + 1):
                next_frontier = set()
                for edge in relations:
                    left, right = edge["source_mumbrane_id"], edge["target_mumbrane_id"]
                    neighbor = right if left in frontier else (
                        left if edge["operator"] == "equals" and right in frontier else None
                    )
                    if neighbor and neighbor in by_id and neighbor not in selected_ids:
                        item = by_id[neighbor]
                        expanded.append(RetrievalHit(item, 0.0, 0.0,
                                                     item.authority * weights["tier_priors"][item.tier],
                                                     1.0, float(edge["score"])))
                        selected_ids.add(neighbor)
                        next_frontier.add(neighbor)
                        relation_depth[neighbor] = depth
                    if len(expanded) >= weights["maximum_working_mumbranes"]:
                        break
                if len(expanded) >= weights["maximum_working_mumbranes"] or not next_frontier:
                    break
                frontier = next_frontier
        expanded = expanded[:weights["maximum_working_mumbranes"]]
        field_relations = self._working_relations(relations, tuple(expanded))
        fingerprint = digest((query_bundle["source_sha256"], self.store.data["root_sha256"],
                              self.store.data["evidence"].get("generation"),
                              tuple((item.mumbrane.mumbrane_id, item.score) for item in expanded),
                              field_relations))
        return {
            "revision": "working-field/1", "fingerprint": fingerprint,
            "query_vector": query, "query_slots": query_slots, "query_mumbranes": query_rows,
            "hits": tuple(expanded), "relations": field_relations, "relation_depth": relation_depth,
            "rejected": rejected,
        }

    def build_stored_source(self, *, session_id: str, query_source_id: str) -> dict[str, Any]:
        """Run ordinary retrieval for a source already sealed in this workspace."""
        for _tier, _sequence, row in self._records(session_id):
            manifest = Path(row["sidecar"]).with_name("manifest.json")
            if not manifest.is_file():
                continue
            record = json.loads(manifest.read_text(encoding="utf-8"))
            bundle = record.get("bundle", {})
            mumbranes = bundle.get("mumbranes", ())
            if mumbranes and mumbranes[0].get("grounding", {}).get("source_id") == query_source_id:
                return self.build(session_id=session_id, query_bundle=bundle, query_sidecar=row["sidecar"])
        raise ValueError("FIELD_QUERY_SOURCE_MISSING")

    def build_all_field(self, *, session_id: str, query_source_id: str) -> dict[str, Any]:
        """Build the same field without retrieval threshold, top-k, or graph expansion.

        This is a diagnostic ablation: optimizer unary scores remain intact, but
        every session-visible Mumbrane is offered to G7.
        """
        catalog, relations, rejected = self.catalog(session_id)
        query_rows = tuple(item for item in catalog if item.source_id == query_source_id)
        if not query_rows:
            raise ValueError("FIELD_QUERY_SOURCE_MISSING")
        query = _unit(np.mean([item.content for item in query_rows], axis=0))
        query_slots = tuple(slot for item in query_rows for slot in item.slots)
        newest = max((item.sequence for item in catalog if item.tier == "secondary"), default=0)
        hits = []
        for item in catalog:
            if item.source_id == query_source_id:
                continue
            content = _cosine(query, item.content)
            slot = float(np.mean([max(_cosine(left, right) for right in item.slots) for left in query_slots]))
            authority = item.authority * self.policy["tier_priors"][item.tier]
            recency = 0.5 ** ((newest - item.sequence) / self.policy["recency_half_life_turns"]) if item.tier == "secondary" else 1.0
            score = recency * (self.policy["content_similarity_weight"] * content +
                               self.policy["slot_similarity_weight"] * slot +
                               self.policy["authority_weight"] * authority)
            hits.append(RetrievalHit(item, content, slot, authority, recency, score))
        hits.sort(key=lambda item: item.mumbrane.mumbrane_id)
        field_relations = self._working_relations(relations, tuple(hits))
        fingerprint = digest(("working-field-all/1", query_source_id, self.store.data["root_sha256"],
                              self.store.data["evidence"].get("generation"),
                              tuple((item.mumbrane.mumbrane_id, item.score) for item in hits), field_relations))
        return {"revision": "working-field-all/1", "fingerprint": fingerprint, "query_vector": query,
                "query_slots": query_slots, "query_mumbranes": tuple(item.raw for item in query_rows),
                "hits": tuple(hits), "relations": field_relations,
                "relation_depth": {item.mumbrane.mumbrane_id: 0 for item in hits}, "rejected": rejected}

    def _path_energy(self, path: tuple[str, ...], edge_ids: tuple[str, ...],
                     source_scores: dict[str, float], edge_by_id: dict[str, dict[str, Any]],
                     degrees: dict[str, int]) -> tuple[float, dict[str, float]]:
        policy = self.optimizer
        edge_score = sum(float(edge_by_id[item]["score"]) for item in edge_ids)
        conflicts = sum(edge_by_id[item]["operator"] == "opposes" for item in edge_ids)
        # Degree is charged logarithmically: a genuine bridge may have several
        # neighbors, while a dense mention hub cannot win merely by being dense.
        hub = sum(math.log1p(max(0, degrees.get(item, 0) - 1)) for item in path)
        components = {
            "query_anchor": -float(policy["query_anchor"]) * source_scores[path[0]],
            "edge_prize": -float(policy["edge_prize"]) * edge_score,
            "node_cost": float(policy["node_cost"]) * len(path),
            "edge_cost": float(policy["edge_cost"]) * len(edge_ids),
            "hub_penalty": float(policy["hub_penalty"]) * hub,
            "conflict_penalty": float(policy["conflict_penalty"]) * conflicts,
        }
        return sum(components.values()), components

    def _candidate_paths(self, field: dict[str, Any]) -> tuple[dict[str, Any], ...]:
        """Enumerate a deterministic beam of directed, connected source paths."""
        hits: tuple[RetrievalHit, ...] = field["hits"]
        source_scores: dict[str, float] = {}
        mumbrane_source = {}
        for hit in hits:
            source = hit.mumbrane.source_id
            source_scores[source] = max(source_scores.get(source, 0.0), float(hit.score))
            mumbrane_source[hit.mumbrane.mumbrane_id] = source
        allowed = set(self.optimizer["allowed_operators"])
        aggregated = {}
        for edge in field["relations"]:
            left = mumbrane_source.get(edge["source_mumbrane_id"])
            right = mumbrane_source.get(edge["target_mumbrane_id"])
            if not left or not right or left == right or edge["operator"] not in allowed:
                continue
            key = (left, right, edge["operator"])
            current = aggregated.get(key)
            if current is None or (-float(edge["score"]), edge["candidate_id"]) < (-float(current["score"]), current["candidate_id"]):
                aggregated[key] = edge
        edges = sorted(aggregated.values(), key=lambda edge: (
            mumbrane_source[edge["source_mumbrane_id"]],
            mumbrane_source[edge["target_mumbrane_id"]], edge["operator"], edge["candidate_id"]))
        edge_by_id = {edge["candidate_id"]: edge for edge in edges}
        outgoing: dict[str, list[tuple[str, str]]] = {}
        degrees = {source: 0 for source in source_scores}
        for edge in edges:
            left = mumbrane_source[edge["source_mumbrane_id"]]
            right = mumbrane_source[edge["target_mumbrane_id"]]
            outgoing.setdefault(left, []).append((right, edge["candidate_id"]))
            degrees[left] += 1
            degrees[right] += 1
        width = int(self.optimizer["beam_width"])
        anchors = sorted(source_scores, key=lambda source: (-source_scores[source], source))[:width]
        frontier = [(source,) for source in anchors]
        states: list[tuple[tuple[str, ...], tuple[str, ...]]] = [(path, ()) for path in frontier]
        ranked = []
        for path, edge_ids in states:
            energy, components = self._path_energy(path, edge_ids, source_scores, edge_by_id, degrees)
            ranked.append((energy, path, edge_ids, components))
        frontier_states = states
        for _depth in range(1, int(self.optimizer["maximum_hops"])):
            expanded = []
            for path, edge_ids in frontier_states:
                for target, edge_id in outgoing.get(path[-1], ()):
                    if target not in path:
                        candidate = (path + (target,), edge_ids + (edge_id,))
                        energy, components = self._path_energy(*candidate, source_scores, edge_by_id, degrees)
                        expanded.append((energy, candidate[0], candidate[1], components))
            expanded.sort(key=lambda row: (row[0], row[1], row[2]))
            frontier_states = [(row[1], row[2]) for row in expanded[:width]]
            ranked.extend(expanded[:width])
            if not frontier_states:
                break
        ranked.sort(key=lambda row: (row[0], row[1], row[2]))
        output = []
        for energy, path, edge_ids, components in ranked[:int(self.optimizer["maximum_paths"])]:
            output.append({
                "path_id": digest(("root-flow-path/1", path, edge_ids)),
                "source_ids": path, "edge_ids": edge_ids, "energy": energy,
                "components": components,
            })
        return tuple(output)

    def optimize(self, field: dict[str, Any]) -> dict[str, Any]:
        if self.optimizer["lane"] != "root-flow-energy/1":
            return self._optimize_centroid(field)
        paths = self._candidate_paths(field)
        if not paths:
            result = self._optimize_centroid(field)
            result["paths"] = ()
            return result
        winner = paths[0]
        retained = tuple(path for path in paths
                         if path["energy"] - winner["energy"] <= self.optimizer["decision_margin"])
        selected_sources = set(winner["source_ids"])
        path_hits = tuple(hit for hit in field["hits"] if hit.mumbrane.source_id in selected_sources)
        selected_ids = {hit.mumbrane.mumbrane_id for hit in path_hits}
        path_field = dict(field)
        path_field["hits"] = path_hits
        path_field["relations"] = tuple(edge for edge in field["relations"]
                                        if edge["source_mumbrane_id"] in selected_ids and
                                        edge["target_mumbrane_id"] in selected_ids)
        result = self._optimize_centroid(path_field)
        trace = {
            "revision": "root-flow-energy/1", "selected_path_id": winner["path_id"],
            "selected_source_ids": winner["source_ids"], "selected_edge_ids": winner["edge_ids"],
            "path_energy": winner["energy"], "components": winner["components"],
            "retained_path_ids": tuple(path["path_id"] for path in retained),
            "candidate_count": len(paths),
        }
        result["path_trace"] = trace
        result["paths"] = paths
        result["packet"]["path_trace"] = trace
        result["packet"]["fingerprint"] = digest({key: value for key, value in result["packet"].items()
                                                   if key != "fingerprint"})
        return result

    def _optimize_centroid(self, field: dict[str, Any]) -> dict[str, Any]:
        hits: tuple[RetrievalHit, ...] = field["hits"]
        variables = [SoftVariable(f"activation:{item.mumbrane.mumbrane_id}", "confidence", 0, 1,
                                  min(1.0, item.score)) for item in hits]
        max_score = max((item.score for item in hits), default=0.0)
        variables.append(SoftVariable("uncertainty", "uncertainty", 0, 1, 1.0 - max_score))
        factors = []
        for item in hits:
            variable = f"activation:{item.mumbrane.mumbrane_id}"
            factors.append(SoftFactor(f"retrieval:{item.mumbrane.mumbrane_id}", "evidence", (variable,),
                                      (min(1.0, item.score),), 4.0, item.mumbrane.authority, 1.0,
                                      item.mumbrane.source_id))
            factors.append(SoftFactor(f"authority:{item.mumbrane.mumbrane_id}", "evidence", (variable,),
                                      (self.policy["tier_priors"][item.mumbrane.tier],), 1.0,
                                      item.mumbrane.authority, 1.0, item.mumbrane.source_id))
        variables_by_id = {item.variable_id for item in variables}
        for edge in field["relations"]:
            left = f"activation:{edge['source_mumbrane_id']}"
            right = f"activation:{edge['target_mumbrane_id']}"
            if left not in variables_by_id or right not in variables_by_id:
                continue
            target = 0.0 if edge["operator"] == "opposes" else 1.0
            factors.append(SoftFactor(f"relation:{edge['candidate_id']}", "coupling", (left, right),
                                      (target,), 2.0, 1.0, float(edge["score"]), edge["candidate_id"]))
        factors.append(SoftFactor("field:uncertainty", "uncertainty", ("uncertainty",),
                                  (1.0 - max_score,), 4.0, 1.0, 1.0, "root"))
        hard = ReasoningProblem(field["fingerprint"], "field_query", (), (), "supported")
        problem = ReconciliationProblem(field["fingerprint"], "field_query", hard,
                                        tuple(variables), tuple(factors), (), ())
        result = reconcile(problem, self.optimizer)
        values = dict(result.final_state.confidence_values)
        ordered = sorted(((item, values.get(f"activation:{item.mumbrane.mumbrane_id}", 0.0))
                          for item in hits), key=lambda row: (-row[1], row[0].mumbrane.mumbrane_id))
        selected = tuple(row for row in ordered
                         if row[1] >= self.optimizer["activation_threshold"])[
                   :self.policy["maximum_selected_mumbranes"]]
        conflicts = tuple(edge for edge in field["relations"] if edge["operator"] == "opposes" and
                          values.get(f"activation:{edge['source_mumbrane_id']}", 0) >= self.optimizer["activation_threshold"] and
                          values.get(f"activation:{edge['target_mumbrane_id']}", 0) >= self.optimizer["activation_threshold"])
        query_evidence = tuple(row for row in field["query_mumbranes"]
                               if "speech_act:question" not in {item["label"] for item in row["controls"]})
        best = max(selected[0][1] if selected else 0.0, 1.0 if query_evidence else 0.0)
        if conflicts:
            disposition = "conflict"
        elif ((not query_evidence and result.final_state.uncertainty >= self.optimizer["abstention_threshold"]) or
              best < self.optimizer["response_support_threshold"]):
            disposition = "unsupported"
        else:
            disposition = "supported"
        query = field["query_vector"]
        if selected:
            centroid = _unit(sum((score * hit.mumbrane.content for hit, score in selected),
                                 np.zeros_like(query)))
            query_weight = self.optimizer["query_centroid_weight"]
            equilibrium = _unit(query_weight * query + (1.0 - query_weight) * centroid)
        else:
            equilibrium = query
        equilibrium_hash = hashlib.sha256(np.asarray(equilibrium, dtype="<f4").tobytes()).hexdigest()
        evidence = []
        for row in query_evidence:
            evidence.append({"evidence_id": row["mumbrane_id"],
                             "source_id": row["grounding"]["source_id"], "tier": "secondary",
                             "text": row["grounding"]["text"], "activation": 1.0,
                             "retrieval_score": 1.0, "current_turn": True})
        for hit, score in selected:
            evidence.append({"evidence_id": hit.mumbrane.mumbrane_id,
                             "source_id": hit.mumbrane.source_id, "tier": hit.mumbrane.tier,
                             "text": hit.mumbrane.text, "activation": score,
                             "retrieval_score": hit.score})
        packet = {
            "revision": "evidence-packet/1", "disposition": disposition,
            "query_text": " ".join(row["grounding"]["text"] for row in field["query_mumbranes"]),
            "working_field_fingerprint": field["fingerprint"],
            "root_sha256": self.store.data["root_sha256"],
            "evidence_generation": self.store.data["evidence"].get("generation"),
            "evidence": evidence, "conflicts": plain(conflicts),
            "initial_energy": result.initial_energy, "final_energy": result.final_energy,
            "uncertainty": result.final_state.uncertainty,
            "equilibrium_sha256": equilibrium_hash,
        }
        packet["fingerprint"] = digest(packet)
        return {"packet": packet, "result": result, "selected": selected,
                "equilibrium": equilibrium, "equilibrium_sha256": equilibrium_hash}

    @staticmethod
    def public_field(field: dict[str, Any]) -> dict[str, Any]:
        return {
            "revision": field["revision"], "fingerprint": field["fingerprint"],
            "hits": [item.public() for item in field["hits"]],
            "relation_depth": field.get("relation_depth", {}),
            "relations": plain(field["relations"]), "rejected": field["rejected"],
        }


__all__ = ["FieldEngine", "FieldMumbrane", "RetrievalHit"]
