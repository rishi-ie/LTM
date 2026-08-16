"""Closed Root-v2 compiler and signed field used by the F4 experiment."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Iterable

from ltm_r2.codebook import AXIS_CODES, CLASS_CODES, ROLE_CODES, feature_mask
from ltm_r2.codec import digest, make_program, pack_program, unpack_program
from ltm_r2.schemas import MUMBRANE_SCHEMA, MumbraneCoordinate, MumbranePort, MumbraneProgram, MumbraneUnit

PRIMITIVE_BANK = "parasite-primitives/1"
INSTRUCTIONS = frozenset({"emit_unit", "emit_atom", "emit_coordinate", "bind_one", "bind_each", "copy_string", "copy_enum", "copy_scalar", "use_constant", "require_field", "require_tier", "require_scope", "archive_provenance"})
TIERS = ("primary", "weight", "secondary")
TIER_FLAGS = {"root": 1, "primary": 2, "secondary": 4, "weight": 8}
SCOPES = {"primary": "reality", "weight": "reality", "secondary": "session"}
DIMENSION_TYPES = {"scope": "enum", "session": "scalar", "polarity": "enum", "authority": "scalar", "confidence": "scalar", "source": "provenance"}
PRIMITIVES = {"identity", "fact", "rule"}
OPERATORS = {"if_all_then": 6810, "if_any_then": 6811}
OPERATORS_BY_CODE = {value: key for key, value in OPERATORS.items()}
ROOT_DECLARATION, ATOM, FACT, IDENTITY = 6800, 6801, 6802, 6803
REQUIRED_OPTIMIZER = frozenset({"lane", "candidate_threshold", "alternative_margin", "path_decay", "maximum_sweeps", "primary_weight", "weight_weight", "secondary_weight", "disclosure"})
REQUIRED_LIMITS = frozenset({"maximum_units", "maximum_ports", "maximum_operations"})


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def semantic_document_hash(document: dict[str, Any]) -> str:
    value = json.loads(canonical(document))
    if isinstance(value.get("operations"), list):
        for operation in value["operations"]:
            if isinstance(operation.get("inputs"), list):
                operation["inputs"] = sorted(operation["inputs"])
        value["operations"] = sorted(value["operations"], key=lambda row: row.get("operation_id", ""))
    if isinstance(value.get("units"), list):
        for unit in value["units"]:
            if isinstance(unit.get("inputs"), list):
                unit["inputs"] = sorted(unit["inputs"])
        value["units"] = sorted(value["units"], key=lambda row: row.get("source_unit_id", ""))
    return digest(value)


@dataclass(frozen=True, slots=True)
class TierContract:
    scope: str
    kinds: tuple[tuple[str, str, str, tuple[str, ...], tuple[str, ...]], ...]
    operator: str
    input_role: str
    output_role: str
    coordinates: tuple[str, ...]
    authority_mode: str
    authority_constant: float | None
    polarity_default: str
    input_order: str

    def kind_map(self) -> dict[str, tuple[str, str, tuple[str, ...], tuple[str, ...]]]:
        return {name: (primitive, unit_class, required, optional) for name, primitive, unit_class, required, optional in self.kinds}


@dataclass(frozen=True, slots=True)
class BootstrapProfile:
    profile_id: str
    primitive_bank: str
    dimensions: tuple[tuple[str, str], ...]
    tiers: tuple[tuple[str, TierContract], ...]
    optimizer: tuple[tuple[str, Any], ...]
    resource_limits: tuple[tuple[str, int], ...]
    root_hash: str
    compiler_contract_hash: str
    optimizer_hash: str
    section_hashes: tuple[tuple[str, str], ...]

    def tier(self, name: str) -> TierContract:
        try:
            return dict(self.tiers)[name]
        except KeyError as exc:
            raise ValueError("TIER_CONTRACT_MISSING") from exc

    def optimizer_dict(self) -> dict[str, Any]:
        return dict(self.optimizer)

    def limits_dict(self) -> dict[str, int]:
        return dict(self.resource_limits)


def _validate_projection(row: Any, dimensions: set[str]) -> None:
    required = {"operator", "input_role", "output_role", "coordinates", "authority_mode", "authority_constant", "polarity_default", "input_order"}
    if not isinstance(row, dict) or set(row) != required:
        raise ValueError("ROOT_PROJECTION_INCOMPLETE")
    if row["operator"] not in OPERATORS or row["input_role"] not in ROLE_CODES or row["output_role"] not in ROLE_CODES or row["input_role"] == row["output_role"]:
        raise ValueError("ROOT_PRIMITIVE_UNKNOWN")
    coordinates = row["coordinates"]
    if not isinstance(coordinates, list) or len(coordinates) != len(set(coordinates)) or not {"scope", "polarity", "authority", "source"} <= set(coordinates) or not set(coordinates) <= dimensions:
        raise ValueError("ROOT_COORDINATE_SCHEMA_INVALID")
    if row["authority_mode"] not in {"copy_scalar", "use_constant"}:
        raise ValueError("ROOT_PROJECTION_INVALID")
    constant = row["authority_constant"]
    if row["authority_mode"] == "use_constant" and (not isinstance(constant, (int, float)) or not 0 <= float(constant) <= 1):
        raise ValueError("ROOT_PROJECTION_INVALID")
    if row["authority_mode"] == "copy_scalar" and constant is not None:
        raise ValueError("ROOT_PROJECTION_INVALID")
    if row["polarity_default"] not in {"positive", "negative"} or row["input_order"] not in {"ordered", "unordered"}:
        raise ValueError("ROOT_PROJECTION_INVALID")


def _validate_root(template: dict[str, Any]) -> None:
    required = {"root_template_revision", "profile_id", "primitive_bank", "dimensions", "tier_contracts", "optimizer", "instructions", "resource_limits", "tenant_id", "reality_id", "source_id", "source_text"}
    if set(template) != required:
        raise ValueError("ROOT_TEMPLATE_INCOMPLETE")
    if template["root_template_revision"] != "root-bootstrap/2" or template["primitive_bank"] != PRIMITIVE_BANK:
        raise ValueError("ROOT_META_SCHEMA_INVALID")
    if not all(isinstance(template[name], str) and template[name] for name in ("profile_id", "tenant_id", "reality_id", "source_id", "source_text")):
        raise ValueError("ROOT_IDENTITY_INVALID")
    if not isinstance(template["instructions"], list) or not template["instructions"] or set(template["instructions"]) - INSTRUCTIONS:
        raise ValueError("ROOT_INSTRUCTION_INVALID")
    dimensions = template["dimensions"]
    if not isinstance(dimensions, list) or not dimensions:
        raise ValueError("ROOT_DIMENSIONS_REQUIRED")
    names: set[str] = set()
    for row in dimensions:
        if not isinstance(row, dict) or set(row) != {"name", "type"} or row.get("name") in names or DIMENSION_TYPES.get(row.get("name")) != row.get("type"):
            raise ValueError("ROOT_DIMENSION_INVALID")
        names.add(row["name"])
    if not {"scope", "session", "polarity", "authority", "source"} <= names:
        raise ValueError("ROOT_DIMENSIONS_REQUIRED")
    tiers = template["tier_contracts"]
    if not isinstance(tiers, dict) or set(tiers) != set(TIERS):
        raise ValueError("ROOT_TIER_CONTRACTS_REQUIRED")
    for tier, contract in tiers.items():
        if not isinstance(contract, dict) or set(contract) != {"scope", "kinds", "projection"} or contract["scope"] != SCOPES[tier]:
            raise ValueError("ROOT_SCOPE_INVALID")
        kinds = contract["kinds"]
        required_primitives = {"identity", "fact", "rule"} if tier == "primary" else {"fact", "rule"}
        if not isinstance(kinds, dict) or {row.get("primitive") for row in kinds.values() if isinstance(row, dict)} != required_primitives:
            raise ValueError("ROOT_KIND_SCHEMA_INVALID")
        for name, kind in kinds.items():
            if not isinstance(name, str) or not isinstance(kind, dict) or set(kind) != {"primitive", "unit_class", "required_fields", "optional_fields"} or kind["primitive"] not in PRIMITIVES or kind["unit_class"] not in CLASS_CODES or not isinstance(kind["required_fields"], list) or not isinstance(kind["optional_fields"], list) or set(kind["required_fields"]) & set(kind["optional_fields"]):
                raise ValueError("ROOT_KIND_SCHEMA_INVALID")
        _validate_projection(contract["projection"], names)
        if tier == "secondary" and "session" not in contract["projection"]["coordinates"]:
            raise ValueError("ROOT_COORDINATE_SCHEMA_INVALID")
    optimizer = template["optimizer"]
    if not isinstance(optimizer, dict) or set(optimizer) != REQUIRED_OPTIMIZER or optimizer["lane"] != "signed_energy_v1" or optimizer["disclosure"] not in {"conflict", "full"}:
        raise ValueError("ROOT_OPTIMIZER_INCOMPLETE")
    for name in ("candidate_threshold", "alternative_margin", "path_decay", "primary_weight", "weight_weight", "secondary_weight"):
        if not isinstance(optimizer[name], (int, float)) or not 0 <= float(optimizer[name]) <= 1:
            raise ValueError("ROOT_OPTIMIZER_INVALID")
    if not isinstance(optimizer["maximum_sweeps"], int) or not 1 <= optimizer["maximum_sweeps"] <= 256:
        raise ValueError("ROOT_OPTIMIZER_INVALID")
    limits = template["resource_limits"]
    if not isinstance(limits, dict) or set(limits) != REQUIRED_LIMITS or not all(isinstance(value, int) and 1 <= value <= 1_000_000 for value in limits.values()):
        raise ValueError("ROOT_RESOURCE_LIMITS_INVALID")


def _normalized_root(template: dict[str, Any]) -> dict[str, Any]:
    value = json.loads(canonical(template))
    value["dimensions"] = sorted(value["dimensions"], key=lambda row: row["name"])
    value["instructions"] = sorted(value["instructions"])
    for contract in value["tier_contracts"].values():
        contract["projection"]["coordinates"] = sorted(contract["projection"]["coordinates"])
        for kind in contract["kinds"].values():
            kind["required_fields"] = sorted(kind["required_fields"])
            kind["optional_fields"] = sorted(kind["optional_fields"])
    return value


def _root_program(template: dict[str, Any]) -> MumbraneProgram:
    declarations = {name: template[name] for name in ("dimensions", "tier_contracts", "optimizer", "instructions", "resource_limits")}
    declarations["meta"] = {"revision": template["root_template_revision"], "primitive_bank": template["primitive_bank"]}
    units = tuple(MumbraneUnit(f"root:{name}", MUMBRANE_SCHEMA, CLASS_CODES["constraint"], ROOT_DECLARATION, feature_mask("context", "provenance", "identity", "integrity"), 0, 0, 0, 0, None, 1.0, TIER_FLAGS["root"], digest((name, value))) for name, value in sorted(declarations.items()))
    return make_program(units, (), (), (), (), tuple(sorted({unit.unit_id for unit in units} | {"root"})), ((template["source_id"], canonical(template)),))


def compile_root(template: dict[str, Any], destination: Path | None = None) -> tuple[BootstrapProfile, MumbraneProgram]:
    _validate_root(template)
    normalized = _normalized_root(template)
    program = _root_program(normalized)
    if destination is not None:
        pack_program(destination, program)
        program = unpack_program(destination)
    archived = json.loads(program.source_archive[0][1])
    _validate_root(archived)
    if program.substrate_sha256 != _root_program(archived).substrate_sha256:
        raise ValueError("ROOT_MUMBRANE_VERIFICATION_FAILED")
    sections = ("dimensions", "tier_contracts", "optimizer", "instructions", "resource_limits")
    root_hash = digest({name: archived[name] for name in ("root_template_revision", "primitive_bank", *sections, "tenant_id", "reality_id")})
    tier_rows = []
    for tier in TIERS:
        row = archived["tier_contracts"][tier]
        projection = row["projection"]
        kinds = tuple(sorted((name, item["primitive"], item["unit_class"], tuple(item["required_fields"]), tuple(item["optional_fields"])) for name, item in row["kinds"].items()))
        tier_rows.append((tier, TierContract(row["scope"], kinds, projection["operator"], projection["input_role"], projection["output_role"], tuple(projection["coordinates"]), projection["authority_mode"], None if projection["authority_constant"] is None else float(projection["authority_constant"]), projection["polarity_default"], projection["input_order"])))
    contract_payload = {"bank": archived["primitive_bank"], "dimensions": archived["dimensions"], "tiers": archived["tier_contracts"], "instructions": archived["instructions"]}
    optimizer = tuple(sorted(archived["optimizer"].items()))
    profile = BootstrapProfile(archived["profile_id"], archived["primitive_bank"], tuple((row["name"], row["type"]) for row in archived["dimensions"]), tuple(tier_rows), optimizer, tuple(sorted(archived["resource_limits"].items())), root_hash, digest(contract_payload), digest(optimizer), tuple((name, digest(archived[name])) for name in sections))
    return profile, program


def validate_primary(profile: BootstrapProfile, source: dict[str, Any], tenant: str, reality: str) -> None:
    required = {"document_revision", "tenant_id", "reality_id", "source_id", "source_text", "units"}
    if set(source) != required or source["document_revision"] != "primary-source/2":
        raise ValueError("PRIMARY_DOCUMENT_INVALID")
    if source["tenant_id"] != tenant or source["reality_id"] != reality:
        raise ValueError("REALITY_OR_TENANT_ISOLATION")
    if not isinstance(source["units"], list) or not source["units"]:
        raise ValueError("PRIMARY_DOCUMENT_INVALID")
    _validate_units(profile, "primary", source["units"])


def validate_reality_document(profile: BootstrapProfile, document: dict[str, Any], tenant: str, reality: str) -> None:
    required = {"document_revision", "tenant_id", "reality_id", "tier", "session_id", "source_id", "source_revision", "parent_revision", "source_text", "mode", "operations"}
    if set(document) != required or document["document_revision"] != "reality-source/1" or document["tier"] not in {"weight", "secondary"} or document["mode"] not in {"patch", "replace_source"}:
        raise ValueError("REALITY_DOCUMENT_INVALID")
    if document["tenant_id"] != tenant or document["reality_id"] != reality:
        raise ValueError("REALITY_OR_TENANT_ISOLATION")
    if not all(isinstance(document[name], str) and document[name] for name in ("source_id", "source_revision", "source_text")):
        raise ValueError("REALITY_DOCUMENT_INVALID")
    if document["tier"] == "weight" and document["session_id"] is not None:
        raise ValueError("WEIGHT_SCOPE_INVALID")
    if document["tier"] == "secondary" and (not isinstance(document["session_id"], str) or not document["session_id"]):
        raise ValueError("SECONDARY_SCOPE_INVALID")
    operations = document["operations"]
    if not isinstance(operations, list) or not operations or len(operations) > profile.limits_dict()["maximum_operations"]:
        raise ValueError("REALITY_OPERATIONS_INVALID")
    operation_ids: set[str] = set()
    puts = []
    for operation in operations:
        if not isinstance(operation, dict) or not isinstance(operation.get("operation_id"), str) or not operation["operation_id"] or operation["operation_id"] in operation_ids or operation.get("op") not in {"put", "retract"}:
            raise ValueError("REALITY_OPERATION_INVALID")
        operation_ids.add(operation["operation_id"])
        if operation["op"] == "retract":
            if set(operation) != {"operation_id", "op", "target_unit_id", "reason"} or not all(isinstance(operation[name], str) and operation[name] for name in ("target_unit_id", "reason")):
                raise ValueError("RETRACTION_INVALID")
        else:
            row = {key: value for key, value in operation.items() if key not in {"operation_id", "op"}}
            puts.append(row)
    _validate_units(profile, document["tier"], puts)


def _validate_units(profile: BootstrapProfile, tier: str, rows: list[dict[str, Any]]) -> None:
    kinds = profile.tier(tier).kind_map()
    identities: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("kind") not in kinds or not isinstance(row.get("source_unit_id"), str) or not row["source_unit_id"] or row["source_unit_id"] in identities:
            raise ValueError("SOURCE_KIND_INVALID")
        identities.add(row["source_unit_id"])
        primitive, _unit_class, required, optional = kinds[row["kind"]]
        if set(required) - set(row):
            raise ValueError("SOURCE_FIELD_REQUIRED")
        if set(row) - ({"source_unit_id", "kind"} | set(required) | set(optional)):
            raise ValueError("SOURCE_FIELD_UNKNOWN")
        if primitive == "identity" and not isinstance(row.get("name"), str):
            raise ValueError("SOURCE_FIELD_TYPE_INVALID")
        if primitive == "fact" and not isinstance(row.get("atom"), str):
            raise ValueError("SOURCE_FIELD_TYPE_INVALID")
        if primitive == "rule" and (not isinstance(row.get("inputs"), list) or not row["inputs"] or not all(isinstance(value, str) and value for value in row["inputs"]) or not isinstance(row.get("outcome"), str) or not row["outcome"]):
            raise ValueError("SOURCE_FIELD_TYPE_INVALID")
        for scalar in ("authority", "confidence"):
            if scalar in row and (not isinstance(row[scalar], (int, float)) or not 0 <= float(row[scalar]) <= 1):
                raise ValueError("SOURCE_FIELD_TYPE_INVALID")
        if "polarity" in row and row["polarity"] not in {"positive", "negative"}:
            raise ValueError("SOURCE_FIELD_TYPE_INVALID")


def compile_units(profile: BootstrapProfile, tier: str, source_id: str, source_text: str, rows: list[dict[str, Any]], *, session_id: str | None = None, destination: Path | None = None) -> tuple[MumbraneProgram, dict[str, Any]]:
    _validate_units(profile, tier, rows)
    contract = profile.tier(tier)
    if (tier == "secondary") != (session_id is not None):
        raise ValueError("SOURCE_SCOPE_INVALID")
    kind_map = contract.kind_map()
    atoms: set[str] = set()
    for row in rows:
        primitive = kind_map[row["kind"]][0]
        if primitive == "fact":
            atoms.add(row["atom"])
        elif primitive == "rule":
            atoms.update(row["inputs"])
            atoms.add(row["outcome"])
    units: list[MumbraneUnit] = []
    ports: list[MumbranePort] = []
    coordinates: list[MumbraneCoordinate] = []
    atom_indexes: dict[str, int] = {}
    for atom in sorted(atoms):
        atom_indexes[atom] = len(units)
        units.append(MumbraneUnit(f"atom:{atom}", MUMBRANE_SCHEMA, CLASS_CODES["content"], ATOM, feature_mask("content", "identity", "integrity"), 0, 0, 0, 0, None, 1.0, TIER_FLAGS[tier], digest(("atom", atom))))
    trace = []
    for row in sorted(rows, key=lambda item: item["source_unit_id"]):
        kind = row["kind"]
        primitive, unit_class, _required, _optional = kind_map[kind]
        uid = f"{tier}:{source_id}:{row['source_unit_id']}"
        if primitive == "identity":
            units.append(MumbraneUnit(uid, MUMBRANE_SCHEMA, CLASS_CODES[unit_class], IDENTITY, feature_mask("identity", "provenance", "integrity"), len(ports), 0, len(coordinates), 0, None, 1.0, TIER_FLAGS[tier], digest((tier, kind, row, profile.compiler_contract_hash))))
            trace.append((uid, "emit_unit", primitive))
            continue
        index = len(units)
        port_start = len(ports)
        if primitive == "fact":
            ports.append(MumbranePort(index, ROLE_CODES[contract.output_role], 0, atom_indexes[row["atom"]]))
            semantic = FACT
        else:
            inputs = list(row["inputs"])
            if contract.input_order == "unordered":
                inputs.sort()
            for ordinal, atom in enumerate(inputs):
                ports.append(MumbranePort(index, ROLE_CODES[contract.input_role], ordinal, atom_indexes[atom]))
            ports.append(MumbranePort(index, ROLE_CODES[contract.output_role], len(inputs), atom_indexes[row["outcome"]]))
            semantic = OPERATORS[contract.operator]
        coordinate_start = len(coordinates)
        polarity = row.get("polarity", contract.polarity_default)
        authority = float(row.get("authority", 1.0)) if contract.authority_mode == "copy_scalar" else float(contract.authority_constant)
        for axis in contract.coordinates:
            if axis == "scope":
                coordinates.append(MumbraneCoordinate(index, AXIS_CODES[axis], 2 if tier == "secondary" else 1))
            elif axis == "session":
                coordinates.append(MumbraneCoordinate(index, AXIS_CODES[axis], 0, 0.0 if session_id is None else float(int(digest(session_id)[:6], 16))))
            elif axis == "polarity":
                coordinates.append(MumbraneCoordinate(index, AXIS_CODES[axis], 1 if polarity == "positive" else 2))
            elif axis == "authority":
                coordinates.append(MumbraneCoordinate(index, AXIS_CODES[axis], 0, authority))
            elif axis == "confidence":
                if "confidence" not in row:
                    raise ValueError("SOURCE_FIELD_REQUIRED")
                coordinates.append(MumbraneCoordinate(index, AXIS_CODES[axis], 0, float(row["confidence"])))
            elif axis == "source":
                coordinates.append(MumbraneCoordinate(index, AXIS_CODES[axis], 1))
        mask = feature_mask("operator", "role", "context", "provenance", "identity", "integrity") if primitive == "rule" else feature_mask("content", "context", "provenance", "identity", "integrity")
        normalized_row = json.loads(canonical(row))
        if primitive == "rule" and contract.input_order == "unordered":
            normalized_row["inputs"] = sorted(normalized_row["inputs"])
        units.append(MumbraneUnit(uid, MUMBRANE_SCHEMA, CLASS_CODES[unit_class], semantic, mask, port_start, len(ports) - port_start, coordinate_start, len(coordinates) - coordinate_start, None, authority, TIER_FLAGS[tier], digest((tier, kind, normalized_row, profile.compiler_contract_hash))))
        trace.extend(((uid, "emit_unit", primitive), (uid, "emit_coordinate", tuple(contract.coordinates)), (uid, "bind_each" if primitive == "rule" else "bind_one", contract.input_role if primitive == "rule" else contract.output_role)))
    limits = profile.limits_dict()
    if len(units) > limits["maximum_units"] or len(ports) > limits["maximum_ports"]:
        raise ValueError("ROOT_RESOURCE_LIMIT_EXCEEDED")
    program = make_program(tuple(units), tuple(ports), tuple(coordinates), (), (), tuple(sorted({unit.unit_id for unit in units} | {tier})), ((source_id, canonical({"source_text": source_text, "units": rows})),))
    if destination is not None:
        pack_program(destination, program)
        program = unpack_program(destination)
    signature = projection_signature(program)
    meta = {"tier": tier, "program_hash": program.substrate_sha256, "projection_signature": signature, "trace": tuple(trace), "unit_count": len(rows)}
    return program, meta


def compile_primary(profile: BootstrapProfile, source: dict[str, Any], *, tenant: str, reality: str, destination: Path | None = None) -> tuple[MumbraneProgram, dict[str, Any]]:
    validate_primary(profile, source, tenant, reality)
    program, meta = compile_units(profile, "primary", source["source_id"], source["source_text"], source["units"], destination=destination)
    source_hash = semantic_document_hash(source)
    generation = digest((profile.root_hash, profile.compiler_contract_hash, source_hash, program.substrate_sha256))
    return program, {**meta, "source_hash": source_hash, "primary_generation": generation}


def compile_document(profile: BootstrapProfile, document: dict[str, Any], *, tenant: str, reality: str, destination: Path | None = None) -> tuple[MumbraneProgram, dict[str, Any]]:
    validate_reality_document(profile, document, tenant, reality)
    rows = [{key: value for key, value in operation.items() if key not in {"operation_id", "op"}} for operation in document["operations"] if operation["op"] == "put"]
    program, meta = compile_units(profile, document["tier"], document["source_id"], document["source_text"], rows, session_id=document["session_id"], destination=destination)
    return program, {**meta, "source_hash": semantic_document_hash(document)}


def projection_signature(program: MumbraneProgram) -> str:
    return digest({"units": [(unit.unit_id, unit.unit_class_code, unit.semantic_code, unit.coordinate_count, unit.port_count) for unit in program.units], "ports": [(program.units[port.source_unit_index].unit_id, port.role_code, port.ordinal, program.units[port.target_unit_index].unit_id) for port in program.ports], "coordinates": [(program.units[coordinate.unit_index].unit_id, coordinate.axis_code, coordinate.value_code, coordinate.scalar_value) for coordinate in program.coordinates]})


@dataclass(frozen=True, slots=True)
class Record:
    unit_id: str
    tier: str
    kind: str
    polarity: int
    authority: float
    atom: str = ""
    inputs: tuple[str, ...] = ()
    outcome: str = ""
    operator: str = ""


def records_from_program(profile: BootstrapProfile, tier: str, program: MumbraneProgram) -> tuple[list[Record], list[str]]:
    contract = profile.tier(tier)
    atoms = {index: unit.unit_id.removeprefix("atom:") for index, unit in enumerate(program.units) if unit.semantic_code == ATOM}
    identities: list[str] = []
    records: list[Record] = []
    coordinates = {(coordinate.unit_index, coordinate.axis_code): coordinate for coordinate in program.coordinates}
    for index, unit in enumerate(program.units):
        if unit.semantic_code == IDENTITY:
            identities.append(unit.unit_id)
            continue
        if unit.semantic_code not in {FACT, *OPERATORS.values()}:
            continue
        try:
            polarity = 1 if coordinates[(index, AXIS_CODES["polarity"])].value_code == 1 else -1
            authority = float(coordinates[(index, AXIS_CODES["authority"])].scalar_value)
            scope = coordinates[(index, AXIS_CODES["scope"])].value_code
        except KeyError as exc:
            raise ValueError("COMPILED_COORDINATE_MISSING") from exc
        if scope != (2 if tier == "secondary" else 1):
            raise ValueError("COMPILED_SCOPE_INVALID")
        selected = program.ports[unit.port_start:unit.port_start + unit.port_count]
        outputs = [atoms.get(port.target_unit_index) for port in selected if port.role_code == ROLE_CODES[contract.output_role]]
        if len(outputs) != 1 or outputs[0] is None:
            raise ValueError("COMPILED_OUTPUT_INVALID")
        if unit.semantic_code == FACT:
            records.append(Record(unit.unit_id, tier, "fact", polarity, authority, atom=outputs[0]))
        else:
            inputs = tuple(atoms[port.target_unit_index] for port in selected if port.role_code == ROLE_CODES[contract.input_role] and port.target_unit_index in atoms)
            if not inputs:
                raise ValueError("COMPILED_INPUT_INVALID")
            records.append(Record(unit.unit_id, tier, "rule", polarity, authority, inputs=inputs, outcome=outputs[0], operator=OPERATORS_BY_CODE[unit.semantic_code]))
    return records, identities


def execute(profile: BootstrapProfile, programs: Iterable[tuple[str, MumbraneProgram]], request: dict[str, Any]) -> dict[str, Any]:
    records: list[Record] = []
    identities: list[str] = []
    program_hashes = []
    tier_hashes: dict[str, list[str]] = {tier: [] for tier in TIERS}
    for tier, program in programs:
        parsed, names = records_from_program(profile, tier, program)
        records.extend(parsed)
        identities.extend(names)
        program_hashes.append((tier, program.substrate_sha256))
        tier_hashes[tier].append(program.substrate_sha256)
    target = str(request["target"])
    keys = {record.atom for record in records if record.kind == "fact"} | {record.outcome for record in records if record.kind == "rule"}
    for record in records:
        keys.update(record.inputs)
    optimizer = profile.optimizer_dict()
    field_hash = digest(tuple(sorted(program_hashes)))
    if target not in keys:
        solved = {"disposition": "unknown", "selected": None, "reason": "TARGET_UNSUPPORTED", "states": (), "trace": (), "support": (), "opposition": (), "tension": 0.0}
    else:
        states = {(key, polarity): 0.0 for key in keys for polarity in (-1, 1)}
        sources = {key: set() for key in states}
        for record in records:
            if record.kind != "fact":
                continue
            score = record.authority * float(optimizer[f"{record.tier}_weight"])
            state = (record.atom, record.polarity)
            if score > states[state]:
                states[state] = score
                sources[state] = {record.unit_id}
        trace = []
        for depth in range(int(optimizer["maximum_sweeps"])):
            nxt = dict(states)
            nxt_sources = {key: set(value) for key, value in sources.items()}
            for record in records:
                if record.kind != "rule":
                    continue
                values = [states[(key, 1)] for key in record.inputs]
                base = max(values) if record.operator == "if_any_then" else min(values)
                score = min(1.0, base * record.authority * float(optimizer[f"{record.tier}_weight"]) * (float(optimizer["path_decay"]) ** depth))
                outcome = (record.outcome, record.polarity)
                if score > nxt[outcome]:
                    nxt[outcome] = score
                    nxt_sources[outcome] = {record.unit_id} | set().union(*(sources[(key, 1)] for key in record.inputs))
            delta = max((abs(nxt[key] - states[key]) for key in states), default=0.0)
            states, sources = nxt, nxt_sources
            trace.append(digest((depth, tuple(sorted(states.items())))))
            if delta < 1e-12:
                break
        positive, negative = states[(target, 1)], states[(target, -1)]
        threshold, margin = float(optimizer["candidate_threshold"]), float(optimizer["alternative_margin"])
        if max(positive, negative) < threshold:
            disposition, selected, reason = "unknown", None, "INSUFFICIENT_SUPPORT"
        elif positive >= threshold and negative >= threshold and abs(positive - negative) <= margin:
            disposition, selected, reason = "alternatives", None, "CONFLICT_WITHIN_MARGIN"
        elif abs(positive - negative) > margin:
            disposition, selected, reason = "candidate", 1 if positive > negative else -1, "VERIFIED"
        else:
            disposition, selected, reason = "unknown", None, "INSUFFICIENT_MARGIN"
        chosen = selected or (1 if positive >= negative else -1)
        solved = {"disposition": disposition, "selected": selected, "reason": reason, "states": tuple((key, states[(key, 1)], states[(key, -1)]) for key in sorted(keys)), "trace": tuple(trace), "support": tuple(sorted(sources[(target, chosen)])), "opposition": tuple(sorted(sources[(target, -chosen)])), "tension": min(positive, negative)}
    labels = {record.unit_id: record.tier for record in records}
    contributors = tuple((unit_id, labels[unit_id]) for unit_id in sorted(set(solved["support"]) | set(solved["opposition"])))
    response = {"identity": identities[0] if identities else None, **solved, "contributors": contributors, "root_hash": profile.root_hash, "compiler_contract_hash": profile.compiler_contract_hash, "optimizer_hash": profile.optimizer_hash, "tier_hashes": tuple((tier, digest(tuple(sorted(values)))) for tier, values in sorted(tier_hashes.items())), "field_hash_before": field_hash, "field_hash_after": field_hash, "query_id": str(request["query_id"]), "session_id": request.get("session_id")}
    return {**response, "certificate_hash": digest(response)}
