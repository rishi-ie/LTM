"""Independent structured-world oracle; imports no F4 compiler or runtime."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import struct
from typing import Any

from ltm_r2.codebook import AXIS_CODES, ROLE_CODES
from ltm_r2.codec import digest, unpack_program

ATOM, FACT, IDENTITY = 6801, 6802, 6803
OPERATORS = {"if_all_then": 6810, "if_any_then": 6811}


def _f32(value): return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def normalized_root(root: dict[str, Any]) -> dict[str, Any]:
    value = json.loads(json.dumps(root, sort_keys=True, separators=(",", ":")))
    value["dimensions"] = sorted(value["dimensions"], key=lambda row: row["name"])
    value["instructions"] = sorted(value["instructions"])
    for contract in value["tier_contracts"].values():
        contract["projection"]["coordinates"] = sorted(contract["projection"]["coordinates"])
        for kind in contract["kinds"].values():
            kind["required_fields"] = sorted(kind["required_fields"])
            kind["optional_fields"] = sorted(kind["optional_fields"])
    return value


def hashes(root: dict[str, Any]) -> tuple[str, str, str, dict[str, str]]:
    root = normalized_root(root)
    sections = ("dimensions", "tier_contracts", "optimizer", "instructions", "resource_limits")
    root_hash = digest({name: root[name] for name in ("root_template_revision", "primitive_bank", *sections, "tenant_id", "reality_id")})
    contract_hash = digest({"bank": root["primitive_bank"], "dimensions": root["dimensions"], "tiers": root["tier_contracts"], "instructions": root["instructions"]})
    optimizer_hash = digest(tuple(sorted(root["optimizer"].items())))
    return root_hash, contract_hash, optimizer_hash, {name: digest(root[name]) for name in sections}


def empty_model() -> dict[str, Any]:
    return {"weight_sources": {}, "secondary_sources": {}, "tombstones": [], "revision_log": []}


def apply_document(model: dict[str, Any], document: dict[str, Any]) -> None:
    scope = model["weight_sources"] if document["tier"] == "weight" else model["secondary_sources"].setdefault(document["session_id"], {})
    previous = scope.get(document["source_id"])
    active = {} if previous is None or document["mode"] == "replace_source" else deepcopy(previous["active"])
    if document["mode"] == "replace_source" and previous:
        for unit_id in previous["active"]:
            model["tombstones"].append((document["tier"], document["session_id"], document["source_id"], unit_id))
    for operation in document["operations"]:
        if operation["op"] == "retract":
            active.pop(operation["target_unit_id"], None)
            model["tombstones"].append((document["tier"], document["session_id"], document["source_id"], operation["target_unit_id"]))
    for operation in document["operations"]:
        if operation["op"] == "put":
            active[operation["source_unit_id"]] = {key: value for key, value in operation.items() if key not in {"operation_id", "op"}}
    scope[document["source_id"]] = {"revision": document["source_revision"], "source_text": document["source_text"], "active": active}
    model["revision_log"].append((document["tier"], document["session_id"], document["source_id"], document["source_revision"]))


def clear_session(model: dict[str, Any], session: str) -> None:
    for source_id, source in model["secondary_sources"].get(session, {}).items():
        for unit_id in source["active"]:
            model["tombstones"].append(("secondary", session, source_id, unit_id))
    model["secondary_sources"][session] = {}
    model["revision_log"].append(("secondary", session, "*", "clear"))


def _records(root: dict[str, Any], primary: dict[str, Any], model: dict[str, Any], session: str):
    records = []
    identities = []

    def add(tier, source_id, rows):
        contract = root["tier_contracts"][tier]
        kinds = contract["kinds"]
        projection = contract["projection"]
        for row in rows:
            primitive = kinds[row["kind"]]["primitive"]
            uid = f"{tier}:{source_id}:{row['source_unit_id']}"
            if primitive == "identity":
                identities.append(uid); continue
            polarity = 1 if row.get("polarity", projection["polarity_default"]) == "positive" else -1
            authority = _f32(row.get("authority", 1.0)) if projection["authority_mode"] == "copy_scalar" else _f32(projection["authority_constant"])
            if primitive == "fact":
                records.append((uid, tier, "fact", polarity, authority, row["atom"], (), "", ""))
            else:
                inputs = list(row["inputs"])
                if projection["input_order"] == "unordered": inputs.sort()
                records.append((uid, tier, "rule", polarity, authority, "", tuple(inputs), row["outcome"], projection["operator"]))

    add("primary", primary["source_id"], primary["units"])
    for source_id, source in sorted(model["weight_sources"].items()): add("weight", source_id, source["active"].values())
    for source_id, source in sorted(model["secondary_sources"].get(session, {}).items()): add("secondary", source_id, source["active"].values())
    return records, identities


def evaluate(root: dict[str, Any], primary: dict[str, Any], model: dict[str, Any], query: dict[str, Any]) -> dict[str, Any]:
    root_hash, contract_hash, optimizer_hash, _sections = hashes(root)
    records, identities = _records(root, primary, model, query["session_id"])
    keys = {row[5] for row in records if row[2] == "fact"} | {row[7] for row in records if row[2] == "rule"}
    for row in records: keys.update(row[6])
    optimizer = root["optimizer"]
    if query["target"] not in keys:
        solved = {"disposition": "unknown", "selected": None, "reason": "TARGET_UNSUPPORTED", "states": (), "trace": (), "support": (), "opposition": (), "tension": 0.0}
    else:
        states = {(key, polarity): 0.0 for key in keys for polarity in (-1, 1)}; sources = {key: set() for key in states}
        for uid, tier, kind, polarity, authority, atom, _inputs, _outcome, _operator in records:
            if kind != "fact": continue
            score = authority * float(optimizer[f"{tier}_weight"]); state = (atom, polarity)
            if score > states[state]: states[state], sources[state] = score, {uid}
        trace = []
        for depth in range(int(optimizer["maximum_sweeps"])):
            nxt = dict(states); nxt_sources = {key: set(value) for key, value in sources.items()}
            for uid, tier, kind, polarity, authority, _atom, inputs, outcome, operator in records:
                if kind != "rule": continue
                values = [states[(key, 1)] for key in inputs]; base = max(values) if operator == "if_any_then" else min(values)
                score = min(1.0, base * authority * float(optimizer[f"{tier}_weight"]) * (float(optimizer["path_decay"]) ** depth)); key = (outcome, polarity)
                if score > nxt[key]: nxt[key], nxt_sources[key] = score, {uid} | set().union(*(sources[(atom, 1)] for atom in inputs))
            delta = max((abs(nxt[key] - states[key]) for key in states), default=0.0); states, sources = nxt, nxt_sources; trace.append(digest((depth, tuple(sorted(states.items())))))
            if delta < 1e-12: break
        target = query["target"]; positive, negative = states[(target, 1)], states[(target, -1)]; threshold, margin = float(optimizer["candidate_threshold"]), float(optimizer["alternative_margin"])
        if max(positive, negative) < threshold: disposition, selected, reason = "unknown", None, "INSUFFICIENT_SUPPORT"
        elif positive >= threshold and negative >= threshold and abs(positive - negative) <= margin: disposition, selected, reason = "alternatives", None, "CONFLICT_WITHIN_MARGIN"
        elif abs(positive - negative) > margin: disposition, selected, reason = "candidate", 1 if positive > negative else -1, "VERIFIED"
        else: disposition, selected, reason = "unknown", None, "INSUFFICIENT_MARGIN"
        chosen = selected or (1 if positive >= negative else -1)
        solved = {"disposition": disposition, "selected": selected, "reason": reason, "states": tuple((key, states[(key, 1)], states[(key, -1)]) for key in sorted(keys)), "trace": tuple(trace), "support": tuple(sorted(sources[(target, chosen)])), "opposition": tuple(sorted(sources[(target, -chosen)])), "tension": min(positive, negative)}
    labels = {row[0]: row[1] for row in records}
    return {"identity": identities[0] if identities else None, **solved, "contributors": tuple((uid, labels[uid]) for uid in sorted(set(solved["support"]) | set(solved["opposition"]))), "root_hash": root_hash, "compiler_contract_hash": contract_hash, "optimizer_hash": optimizer_hash, "query_id": query["query_id"], "session_id": query["session_id"]}


def static_model(documents: list[dict[str, Any]]) -> dict[str, Any]:
    model = empty_model()
    for document in documents: apply_document(model, document)
    return model


def verify_packed(runtime_path: Path, root: dict[str, Any], primary: dict[str, Any], model: dict[str, Any]) -> bool:
    try:
        data = json.loads((runtime_path / "state.json").read_text()); state = data["states"][data["active_state"]]
        expected_weight = {source: value["active"] for source, value in model["weight_sources"].items()}
        expected_secondary = {session: {source: value["active"] for source, value in sources.items()} for session, sources in model["secondary_sources"].items()}
        if {source: value["active"] for source, value in state["weight_sources"].items()} != expected_weight: return False
        if {session: {source: value["active"] for source, value in sources.items()} for session, sources in state["secondary_sources"].items()} != expected_secondary: return False
        root_hash, contract_hash, _optimizer_hash, _sections = hashes(root)
        if state["root_hash"] != root_hash: return False
        expected = {("primary", None, primary["source_id"]): primary["units"]}
        for source, rows in expected_weight.items(): expected[("weight", None, source)] = list(rows.values())
        for session, sources in expected_secondary.items():
            for source, rows in sources.items(): expected[("secondary", session, source)] = list(rows.values())
        program_records = [("primary", None, primary["source_id"], runtime_path / "primaries" / data["active_primary"], data["primaries"][data["active_root"]]["program_hash"])]
        for record in state["programs"]: program_records.append((record["tier"], record["session_id"], record["source_id"], runtime_path / "states" / state["generation"] / record["path"], record["program_hash"]))
        for tier, session, source, path, program_hash in program_records:
            program = unpack_program(path)
            if program.substrate_sha256 != program_hash: return False
            rows = expected[(tier, session, source)]; contract = root["tier_contracts"][tier]; kinds = contract["kinds"]; projection = contract["projection"]
            if tier == "primary": source_text = primary["source_text"]
            elif tier == "weight": source_text = model["weight_sources"][source]["source_text"]
            else: source_text = model["secondary_sources"][session][source]["source_text"]
            archived = json.dumps({"source_text": source_text, "units": rows}, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            if program.source_archive != ((source, archived),): return False
            actual_units = [unit for unit in program.units if unit.semantic_code != ATOM]
            if len(actual_units) != len(rows): return False
            by_id = {f"{tier}:{source}:{row['source_unit_id']}": row for row in rows}
            coords = {(coordinate.unit_index, coordinate.axis_code): coordinate for coordinate in program.coordinates}
            for index, unit in enumerate(program.units):
                if unit.semantic_code == ATOM: continue
                row = by_id.get(unit.unit_id)
                if row is None: return False
                primitive = kinds[row["kind"]]["primitive"]
                semantic = IDENTITY if primitive == "identity" else FACT if primitive == "fact" else OPERATORS[projection["operator"]]
                if unit.semantic_code != semantic: return False
                if primitive != "identity":
                    actual_axes = {coordinate.axis_code for coordinate in program.coordinates[unit.coordinate_start:unit.coordinate_start + unit.coordinate_count]}
                    if actual_axes != {AXIS_CODES[name] for name in projection["coordinates"]}: return False
                    ports = program.ports[unit.port_start:unit.port_start + unit.port_count]
                    roles = [port.role_code for port in ports]
                    if primitive == "fact" and roles != [ROLE_CODES[projection["output_role"]]]: return False
                    if primitive == "rule" and (roles.count(ROLE_CODES[projection["input_role"]]) != len(row["inputs"]) or roles.count(ROLE_CODES[projection["output_role"]]) != 1): return False
                normalized = json.loads(json.dumps(row, sort_keys=True, separators=(",", ":")))
                if primitive == "rule" and projection["input_order"] == "unordered": normalized["inputs"] = sorted(normalized["inputs"])
                if unit.semantic_sha256 != digest((tier, row["kind"], normalized, contract_hash)): return False
        return set(expected) == {(tier, session, source) for tier, session, source, _path, _hash in program_records}
    except Exception:
        return False
