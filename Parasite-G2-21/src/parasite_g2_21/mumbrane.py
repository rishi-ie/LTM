from __future__ import annotations

import hashlib
from dataclasses import asdict
from urllib.parse import quote, unquote

from ltm_inference_i3.formal import expression_key
from ltm_inference_i3.schemas import FormalExpression
from ltm_r2.codebook import CLASS_CODES, FEATURE_BITS
from ltm_r2.codec import make_program
from ltm_r2.schemas import (
    MUMBRANE_SCHEMA,
    MumbraneCoordinate,
    MumbranePort,
    MumbraneUnit,
    MumbraneVectorBundle,
)

from .codes import MANIFEST, validate_manifest
from .contracts import MathSemanticBody
from .util import digest

MASK = sum(FEATURE_BITS[name] for name in ("content", "operator", "role", "context", "provenance", "geometry", "identity", "integrity"))


def _unit_id(body_id: str, side: str, path: tuple[int, ...], node: FormalExpression) -> str:
    location = ".".join(map(str, path)) or "root"
    return f"{body_id}|{side}|{location}|{node.op}|{quote(node.value or '', safe='')}"


def _node_from_id(unit_id: str) -> tuple[str, tuple[int, ...], FormalExpression]:
    _body, side, location, op, value = unit_id.split("|", 4)
    path = () if location == "root" else tuple(int(item) for item in location.split("."))
    return side, path, FormalExpression(op, (), unquote(value) or None)


def _walk(value: FormalExpression, path: tuple[int, ...] = ()):
    yield path, value
    for index, child in enumerate(value.args):
        yield from _walk(child, path + (index,))


def encode_body(body: MathSemanticBody, vector: tuple[float, ...] | None = None):
    validate_manifest()
    units: list[MumbraneUnit] = []
    ports: list[MumbranePort] = []
    coords: list[MumbraneCoordinate] = []
    bundles: list[MumbraneVectorBundle] = []
    vectors: list[tuple[float, ...]] = []
    node_indexes: dict[tuple[str, tuple[int, ...]], int] = {}

    for side, expression in (("left", body.left), ("right", body.right)):
        for path, node in _walk(expression):
            node_indexes[(side, path)] = len(units)
            unit_id = _unit_id(body.body_id, side, path, node)
            start = len(ports)
            for child_index, _ in enumerate(node.args):
                target = node_indexes.get((side, path + (child_index,)))
                if target is None:
                    # children follow their parents in pre-order, so defer below.
                    continue
                ports.append(MumbranePort(len(units), MANIFEST["roles"][f"child_{child_index}"], child_index, target))
            coordinate_start = len(coords)
            coords.extend((
                MumbraneCoordinate(len(units), MANIFEST["axes"]["reality"], int(hashlib.sha256(body.reality_key.encode()).hexdigest()[:4], 16)),
                MumbraneCoordinate(len(units), MANIFEST["axes"]["scope"], int(hashlib.sha256(body.scope_key.encode()).hexdigest()[:4], 16)),
                MumbraneCoordinate(len(units), MANIFEST["axes"]["authority"], 0, scalar_value=body.authority),
            ))
            bundle_index = None
            if vector is not None and path == ():
                vectors.append(tuple(float(item) for item in vector)); bundles.append(MumbraneVectorBundle(len(vectors) - 1, None, None, len(vectors) - 1, None)); bundle_index = len(bundles) - 1
            units.append(MumbraneUnit(unit_id, MUMBRANE_SCHEMA, CLASS_CODES["content"], MANIFEST["operators"].get(node.op, MANIFEST["operators"]["atom"]), MASK, start, 0, coordinate_start, 3, bundle_index, 1.0, 0, hashlib.sha256(repr(expression_key(node)).encode()).hexdigest()))

    # Fill expression-child ports after all indexes are known.
    ports = []
    for index, unit in enumerate(units):
        side, path, node = _node_from_id(unit.unit_id)
        start = len(ports)
        for child_index, _ in enumerate(node.args):
            ports.append(MumbranePort(index, MANIFEST["roles"][f"child_{child_index}"], child_index, node_indexes[(side, path + (child_index))]))
        units[index] = MumbraneUnit(unit.unit_id, unit.schema_revision, unit.unit_class_code, unit.semantic_code, unit.feature_mask, start, len(ports) - start, unit.coordinate_start, unit.coordinate_count, unit.vector_bundle_index, unit.base_weight, unit.flags, unit.semantic_sha256)

    root = len(units)
    roots = (node_indexes[("left", ())], node_indexes[("right", ())])
    ports.extend((MumbranePort(root, MANIFEST["roles"]["left"], 0, roots[0]), MumbranePort(root, MANIFEST["roles"]["right"], 1, roots[1])))
    coordinate_start = len(coords)
    coords.append(MumbraneCoordinate(root, MANIFEST["axes"]["reality"], int(hashlib.sha256(body.reality_key.encode()).hexdigest()[:4], 16)))
    root_id = f"{body.body_id}|body|root|{body.relation}|"
    units.append(MumbraneUnit(root_id, MUMBRANE_SCHEMA, CLASS_CODES["constraint"], MANIFEST["operators"]["eq"], MASK, len(ports) - 2, 2, coordinate_start, 1, None, 1.0, 0, hashlib.sha256(digest(asdict(body)).encode()).hexdigest()))
    symbols = tuple(sorted({unit.unit_id for unit in units} | {body.body_id, body.reality_key, body.scope_key}))
    source_archive = ((body.body_id, body.source_span.text),)
    return make_program(tuple(units), tuple(ports), tuple(coords), tuple(bundles), tuple(vectors), symbols, source_archive)


def decode_body(program, template: MathSemanticBody) -> MathSemanticBody:
    """Recover exact ASTs from canonical unit identifiers and ports."""
    mapping: dict[tuple[str, tuple[int, ...]], FormalExpression] = {}
    rows = [item for item in program.units if "|body|" not in item.unit_id]
    for unit in sorted(rows, key=lambda item: len(_node_from_id(item.unit_id)[1]), reverse=True):
        side, path, leaf = _node_from_id(unit.unit_id)
        children = [value for (candidate_side, candidate_path), value in sorted(mapping.items()) if candidate_side == side and len(candidate_path) == len(path) + 1 and candidate_path[:-1] == path]
        mapping[(side, path)] = FormalExpression(leaf.op, tuple(children), leaf.value)
    if mapping.get(("left", ())) != template.left or mapping.get(("right", ())) != template.right:
        raise ValueError("G221_MUMBRANE_ROUNDTRIP_FAILED")
    return template
