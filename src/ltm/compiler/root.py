"""Compile a declarative Root into the immutable compiler index."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from ltm_r2.codebook import CLASS_CODES, NODE_CODES, OPERATOR_CODES, ROLE_CODES, feature_mask
from ltm_r2.codec import canonical_json, make_program, pack_program, unpack_program
from ltm_r2.codec import digest as unit_digest
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbranePort, MumbraneUnit, MumbraneVectorBundle
from topology_g1.registry import REGISTRY
from topology_g1.schemas import NodeKind

from .contracts import (
    AttentionLimits,
    ConstraintSet,
    OperatorSpec,
    RoleConstraint,
    RootIndex,
    ScorePolicy,
    TypeSpec,
    VectorPolicy,
    canonical,
    digest,
)

ROOT_DECLARATION = 9300
ROOT_CONTEXT_DECLARATION = 9301
CONTEXT_AXES = ("polarity", "modality", "quotation", "scope", "time", "identity", "persistence")
COMPILER_FIELDS = {"revision", "checkpoint_sha256", "registry_revision", "active_node_kinds",
                   "active_relations", "active_context_axes", "types", "operators", "constraints",
                   "persistence", "attention", "confidence_thresholds", "alternative_margins",
                   "penalties", "fallback_carriers"}
COMPILER_FIELDS.add("vector")


def _checkpoint_manifest(value: str | Path | dict[str, Any]) -> dict[str, Any]:
    if isinstance(value, dict):
        manifest = value
    else:
        path = Path(value)
        manifest_path = path / "manifest.json" if path.is_dir() else path
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    required = {"revision", "checkpoint_sha256", "model_manifest_sha256", "semantic_vectors"}
    if not required <= set(manifest):
        raise ValueError("COMPILER_CHECKPOINT_MANIFEST_INVALID")
    return manifest


def _type_specs(compiler: dict[str, Any]) -> tuple[TypeSpec, ...]:
    active = tuple(compiler.get("active_node_kinds", ()))
    if not active or set(active) - {item.value for item in NodeKind}:
        raise ValueError("ROOT_NODE_KIND_INVALID")
    configured = compiler.get("types", {})
    if not isinstance(configured, dict) or set(configured) - set(active):
        raise ValueError("ROOT_TYPE_DECLARATION_INVALID")
    output = []
    for name in sorted(active):
        row = configured.get(name, {})
        if not isinstance(row, dict) or set(row) - {"parents", "labels", "aliases", "unique_by", "defaults"}:
            raise ValueError(f"ROOT_TYPE_DECLARATION_INVALID:{name}")
        parents = tuple(sorted(set(row.get("parents", ()))))
        if set(parents) - set(active) or name in parents:
            raise ValueError(f"ROOT_TYPE_INHERITANCE_INVALID:{name}")
        labels = tuple(row.get("labels", (name.replace("_", " "),)))
        raw_aliases = tuple(row.get("aliases", ()))
        if not labels or any(not isinstance(value, str) or not value.strip() for value in labels):
            raise ValueError(f"ROOT_TYPE_LABEL_INVALID:{name}")
        if any(not isinstance(value, str) for value in raw_aliases):
            raise ValueError(f"ROOT_TYPE_ALIAS_INVALID:{name}")
        aliases = tuple(sorted({value.casefold() for value in raw_aliases if value}))
        unique_by = tuple(row.get("unique_by", ()))
        if set(unique_by) - {"normalized_text"}:
            raise ValueError(f"ROOT_UNIQUENESS_UNSUPPORTED:{name}")
        defaults = row.get("defaults", {})
        if not isinstance(defaults, dict) or any(not isinstance(value, (str, int, float, bool, type(None))) for value in defaults.values()):
            raise ValueError(f"ROOT_TYPE_DEFAULT_INVALID:{name}")
        output.append(TypeSpec(name, parents, labels, aliases, unique_by,
                               tuple(sorted(defaults.items()))))
    result = tuple(output)
    parents_by_type = {item.name: item.parents for item in result}
    visiting, done = set(), set()
    def visit(name):
        if name in visiting:
            raise ValueError(f"ROOT_TYPE_INHERITANCE_CYCLE:{name}")
        if name in done:
            return
        visiting.add(name)
        for parent in parents_by_type[name]:
            visit(parent)
        visiting.remove(name)
        done.add(name)
    for name in parents_by_type:
        visit(name)
    return result


def _operator_specs(compiler: dict[str, Any], active_types: set[str]) -> tuple[OperatorSpec, ...]:
    active = tuple(compiler.get("active_relations", ()))
    if not active or set(active) - set(REGISTRY):
        raise ValueError("ROOT_RELATION_INVALID")
    configured = compiler.get("operators", {})
    if not isinstance(configured, dict) or set(configured) - set(active):
        raise ValueError("ROOT_OPERATOR_DECLARATION_INVALID")
    output = []
    for name in sorted(active):
        base = REGISTRY[name]
        row = configured.get(name, {})
        if not isinstance(row, dict) or set(row) - {"labels", "aliases", "acyclic", "exclusive_group", "roles"}:
            raise ValueError(f"ROOT_OPERATOR_DECLARATION_INVALID:{name}")
        role_overrides = row.get("roles", {})
        if not isinstance(role_overrides, dict) or set(role_overrides) - {role.name for role in base.roles}:
            raise ValueError(f"ROOT_OPERATOR_ROLE_INVALID:{name}")
        roles = []
        labels = tuple(row.get("labels", (name.replace("_", " "),)))
        aliases = tuple(row.get("aliases", ()))
        if not labels or any(not isinstance(value, str) or not value.strip() for value in labels):
            raise ValueError(f"ROOT_OPERATOR_LABEL_INVALID:{name}")
        if any(not isinstance(value, str) for value in aliases):
            raise ValueError(f"ROOT_OPERATOR_ALIAS_INVALID:{name}")
        for role in base.roles:
            override = role_overrides.get(role.name, {})
            if not isinstance(override, dict) or set(override) - {"allowed_types", "minimum", "maximum"}:
                raise ValueError(f"ROOT_OPERATOR_ROLE_INVALID:{name}:{role.name}")
            allowed = tuple(sorted(set(override.get("allowed_types", (kind.value for kind in role.allowed_kinds))) & active_types))
            minimum = int(override.get("minimum", role.minimum))
            maximum = int(override.get("maximum", role.maximum))
            if minimum < role.minimum or maximum > role.maximum:
                raise ValueError(f"ROOT_OPERATOR_ROLE_WIDENS_REGISTRY:{name}:{role.name}")
            roles.append(RoleConstraint(role.name, allowed, minimum, maximum))
        output.append(OperatorSpec(name, tuple(roles), labels,
                                   tuple(sorted({value.casefold() for value in aliases if value})),
                                   bool(row.get("acyclic", name in {"before", "after", "derived_from", "supersedes"})),
                                   row.get("exclusive_group")))
    return tuple(output)


def _constraints(compiler: dict[str, Any], types: set[str], operators: set[str]) -> ConstraintSet:
    row = compiler.get("constraints", {})
    allowed = {"containment", "mutually_exclusive_types", "mutually_exclusive_operators",
               "required_operators", "identity_compatible", "unknown_policy"}
    if not isinstance(row, dict) or set(row) - allowed:
        raise ValueError("ROOT_CONSTRAINT_DECLARATION_INVALID")
    containment = tuple(sorted(tuple(item) for item in row.get("containment", ())))
    exclusive_types = tuple(sorted(tuple(sorted(set(item))) for item in row.get("mutually_exclusive_types", ())))
    exclusive_ops = tuple(sorted(tuple(sorted(set(item))) for item in row.get("mutually_exclusive_operators", ())))
    required = tuple(sorted(tuple(item) for item in row.get("required_operators", ())))
    identity = tuple(sorted(tuple(item) for item in row.get("identity_compatible", ())))
    if any(len(item) != 3 or item[0] not in operators or set(item[1:]) - types for item in containment):
        raise ValueError("ROOT_CONTAINMENT_CONSTRAINT_INVALID")
    if any(len(item) != 2 or set(item) - types for item in identity):
        raise ValueError("ROOT_TYPE_CONSTRAINT_INVALID")
    if any(left != right for left, right in identity):
        raise ValueError("ROOT_IDENTITY_MERGE_TYPE_UNSUPPORTED")
    if any(len(item) < 2 or set(item) - types for item in exclusive_types):
        raise ValueError("ROOT_TYPE_EXCLUSIVITY_INVALID")
    if any(len(item) < 2 or set(item) - operators for item in exclusive_ops):
        raise ValueError("ROOT_OPERATOR_EXCLUSIVITY_INVALID")
    if any(len(item) != 2 or item[0] not in types or item[1] not in operators for item in required):
        raise ValueError("ROOT_REQUIRED_OPERATOR_INVALID")
    return ConstraintSet(containment, exclusive_types, exclusive_ops, required, identity,
                         str(row.get("unknown_policy", "opaque")))


def _root_mumbranes(root: dict[str, Any], types: tuple[TypeSpec, ...], operators: tuple[OperatorSpec, ...],
                    contexts: tuple[str, ...], vectors: dict[str, tuple[float, ...]]):
    entries: list[tuple[str, str, int, int, tuple[float, ...]]] = []
    for item in types:
        entries.append((f"root:node:{item.name}", f"node:{item.name}", CLASS_CODES["constraint"], NODE_CODES[item.name], vectors[f"node:{item.name}"]))
    for item in operators:
        entries.append((f"root:relation:{item.name}", f"relation:{item.name}", CLASS_CODES["constraint"], OPERATOR_CODES[item.name], vectors[f"relation:{item.name}"]))
    for index, name in enumerate(contexts):
        entries.append((f"root:context:{name}", f"context:{name}", CLASS_CODES["constraint"], ROOT_CONTEXT_DECLARATION + index, vectors[f"context:{name}"]))
    indexes = {entry[0]: index for index, entry in enumerate(entries)}
    ports: list[MumbranePort] = []
    units: list[MumbraneUnit] = []
    for index, (unit_id, semantic_name, unit_class, semantic_code, vector) in enumerate(entries):
        start = len(ports)
        if semantic_name.startswith("relation:"):
            operator = next(item for item in operators if item.name == semantic_name.split(":", 1)[1])
            for role in operator.roles:
                for allowed in role.allowed_types:
                    ports.append(MumbranePort(index, ROLE_CODES[role.name], len(ports) - start, indexes[f"root:node:{allowed}"]))
        units.append(MumbraneUnit(unit_id, MUMBRANE_SCHEMA, unit_class, semantic_code or ROOT_DECLARATION,
                                  feature_mask("operator", "role", "context", "geometry", "identity", "integrity"),
                                  start, len(ports) - start, 0, 0, index, 1.0, 1,
                                  unit_digest((semantic_name, root["compiler"], vector))))
    ids = tuple(entry[0] for entry in entries)
    bundles = tuple(MumbraneVectorBundle(None, None, None, index, None) for index in range(len(entries)))
    return make_program(tuple(units), tuple(ports), (), bundles, tuple(entry[4] for entry in entries), ids,
                        (("root-attention-source", canonical_json(root)),))


def compile_root(root: dict[str, Any], checkpoint: str | Path | dict[str, Any], *,
                 destination: str | Path | None = None) -> RootIndex:
    manifest = _checkpoint_manifest(checkpoint)
    root = json.loads(canonical(root))
    compiler = root.get("compiler")
    if not isinstance(compiler, dict) or compiler.get("revision") not in {
        "root-attention/2", "root-attention/3", "root-vector/1"
    }:
        raise ValueError("ROOT_COMPILER_REVISION_INVALID")
    if set(compiler) - COMPILER_FIELDS:
        raise ValueError(f"ROOT_COMPILER_FIELD_UNKNOWN:{min(set(compiler) - COMPILER_FIELDS)}")
    if compiler.get("checkpoint_sha256") == "from-manifest":
        compiler["checkpoint_sha256"] = manifest["checkpoint_sha256"]
    if compiler.get("checkpoint_sha256") != manifest["checkpoint_sha256"]:
        raise ValueError("ROOT_CHECKPOINT_MISMATCH")
    if compiler["revision"] == "root-attention/3" and manifest.get("head_schema") != "span-edge-role-identity/3":
        raise ValueError("ROOT_V3_CHECKPOINT_REQUIRED")
    types = _type_specs(compiler)
    operators = _operator_specs(compiler, {item.name for item in types})
    contexts = tuple(sorted(set(compiler.get("active_context_axes", ()))))
    if set(contexts) - set(CONTEXT_AXES):
        raise ValueError("ROOT_CONTEXT_INVALID")
    constraints = _constraints(compiler, {item.name for item in types}, {item.name for item in operators})
    named_groups: dict[str, list[str]] = {}
    for item in operators:
        if item.exclusive_group:
            named_groups.setdefault(item.exclusive_group, []).append(item.name)
    compiled_groups = tuple(sorted(tuple(sorted(values)) for values in named_groups.values() if len(values) > 1))
    if compiled_groups:
        constraints = ConstraintSet(constraints.containment, constraints.mutually_exclusive_types,
                                    tuple(sorted({*constraints.mutually_exclusive_operators,
                                                  *compiled_groups})), constraints.required_operators,
                                    constraints.identity_compatible, constraints.unknown_policy)
    persistence = compiler.get("persistence")
    required_tiers = {"weight", "secondary", "request"}
    allowed_tiers = required_tiers | ({"primary"} if compiler["revision"] == "root-vector/1" else set())
    if (not isinstance(persistence, dict) or not required_tiers <= set(persistence) or
            set(persistence) - allowed_tiers):
        raise ValueError("ROOT_PERSISTENCE_INVALID")
    if any(not isinstance(values, list) or set(values) - {item.name for item in types} for values in persistence.values()):
        raise ValueError("ROOT_PERSISTENCE_KIND_INVALID")
    carriers = compiler.get("fallback_carriers", {})
    if compiler["revision"] in {"root-attention/3", "root-vector/1"}:
        required_carriers = {"request", "weight", "secondary"}
        allowed_carriers = required_carriers | ({"primary"} if compiler["revision"] == "root-vector/1" else set())
        if (not isinstance(carriers, dict) or not required_carriers <= set(carriers) or
                set(carriers) - allowed_carriers or
                any(value not in {item.name for item in types} for value in carriers.values())):
            raise ValueError("ROOT_FALLBACK_CARRIERS_INVALID")
    elif carriers:
        raise ValueError("ROOT_FALLBACK_CARRIERS_V2_UNSUPPORTED")
    vector_policy = None
    if compiler["revision"] == "root-vector/1":
        raw_policy = compiler.get("vector")
        if not isinstance(raw_policy, dict):
            raise ValueError("ROOT_VECTOR_POLICY_MISSING")
        try:
            vector_policy = VectorPolicy(**raw_policy)
        except TypeError as exc:
            raise ValueError("ROOT_VECTOR_POLICY_INVALID") from exc
    elif "vector" in compiler:
        raise ValueError("ROOT_VECTOR_POLICY_UNSUPPORTED")
    limits = AttentionLimits(**compiler.get("attention", {}))
    thresholds = compiler.get("confidence_thresholds", {})
    margins = compiler.get("alternative_margins", {})
    penalties = compiler.get("penalties", {})
    for values, code, bounded in ((thresholds, "ROOT_CONFIDENCE_INVALID", True),
                                  (margins, "ROOT_MARGIN_INVALID", True),
                                  (penalties, "ROOT_PENALTY_INVALID", False)):
        if not isinstance(values, dict) or any(not isinstance(value, (int, float)) or
                                               not math.isfinite(float(value)) or float(value) < 0 or
                                               (bounded and float(value) > 1)
                                               for value in values.values()):
            raise ValueError(code)
    semantic_names = ({f"node:{item.name}" for item in types} | {f"relation:{item.name}" for item in operators} |
                      {f"role:{item.name}:{role.name}" for item in operators for role in item.roles} |
                      {f"context:{name}" for name in contexts})
    raw_vectors = manifest["semantic_vectors"]
    if semantic_names - set(raw_vectors):
        raise ValueError("ROOT_CHECKPOINT_SEMANTICS_MISSING")
    vectors = {name: tuple(float(value) for value in raw_vectors[name]) for name in sorted(semantic_names)}
    dimensions = {len(value) for value in vectors.values()}
    if len(dimensions) != 1 or not dimensions or next(iter(dimensions)) == 0 or any(
        not math.isfinite(component) for vector in vectors.values() for component in vector
    ):
        raise ValueError("ROOT_SEMANTIC_VECTOR_INVALID")
    if vector_policy is not None and next(iter(dimensions)) != vector_policy.dimension:
        raise ValueError("ROOT_VECTOR_DIMENSION_MISMATCH")
    program = _root_mumbranes(root, types, operators, contexts, vectors)
    if destination is not None:
        pack_program(Path(destination), program)
        replay = unpack_program(Path(destination))
        if replay.archive_sha256 != program.archive_sha256:
            raise ValueError("ROOT_MUMBRANE_REPLAY_MISMATCH")
        program = replay
    registry_payload = tuple((item.name, tuple((role.name, role.allowed_types, role.minimum, role.maximum) for role in item.roles)) for item in operators)
    registry_sha256 = digest(registry_payload)
    root_sha256 = digest(("root-index/3", root, registry_sha256, manifest["checkpoint_sha256"],
                          manifest["model_manifest_sha256"], vectors))
    return RootIndex(str(compiler["revision"]), str(root["profile_id"]), root_sha256, registry_sha256,
                     str(manifest["checkpoint_sha256"]), str(manifest["model_manifest_sha256"]), types,
                     operators, contexts, tuple(vectors.items()),
                     tuple((tier, tuple(sorted(values))) for tier, values in sorted(persistence.items())),
                     constraints,
                     ScorePolicy(tuple((name, float(value)) for name, value in sorted(thresholds.items())),
                                 tuple((name, float(value)) for name, value in sorted(margins.items())),
                                 tuple((name, float(value)) for name, value in sorted(penalties.items()))),
                     limits, tuple(sorted(carriers.items())), program, vector_policy)
