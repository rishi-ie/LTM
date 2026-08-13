"""Locked F4 causal, lifecycle, isolation, and opaque-world panel."""

from __future__ import annotations

from copy import deepcopy

INSTRUCTIONS = ["emit_unit", "emit_atom", "emit_coordinate", "bind_one", "bind_each", "copy_string", "copy_enum", "copy_scalar", "use_constant", "require_field", "require_tier", "require_scope", "archive_provenance"]
CAUSAL_FAMILIES = ("weight_authority", "weight_operator", "weight_port", "weight_coordinate", "secondary_authority", "secondary_operator", "secondary_polarity", "tier_weight", "decision_policy", "propagation")


def _projection(secondary=False):
    return {"operator": "if_all_then", "input_role": "premise", "output_role": "conclusion", "coordinates": ["scope", "polarity", "authority", "source"] + (["session"] if secondary else []), "authority_mode": "copy_scalar", "authority_constant": None, "polarity_default": "positive", "input_order": "unordered"}


def root_template(family="weight_operator", side="high", variant=0):
    template = {
        "root_template_revision": "root-bootstrap/2", "profile_id": f"opaque:{family}:{side}:{variant}", "primitive_bank": "parasite-primitives/1",
        "tenant_id": "tenant-a", "reality_id": "reality-a", "source_id": f"root:{family}:{side}:{variant}", "source_text": "opaque structured Root source",
        "dimensions": [{"name": "scope", "type": "enum"}, {"name": "session", "type": "scalar"}, {"name": "polarity", "type": "enum"}, {"name": "authority", "type": "scalar"}, {"name": "source", "type": "provenance"}],
        "tier_contracts": {
            "primary": {"scope": "reality", "kinds": {
                "identity": {"primitive": "identity", "unit_class": "identity", "required_fields": ["name"], "optional_fields": []},
                "fact": {"primitive": "fact", "unit_class": "content", "required_fields": ["atom"], "optional_fields": ["polarity", "authority", "confidence"]},
                "rule": {"primitive": "rule", "unit_class": "operator", "required_fields": ["inputs", "outcome"], "optional_fields": ["polarity", "authority", "confidence"]}}, "projection": _projection()},
            "weight": {"scope": "reality", "kinds": {
                "fact": {"primitive": "fact", "unit_class": "content", "required_fields": ["atom"], "optional_fields": ["polarity", "authority", "confidence"]},
                "rule": {"primitive": "rule", "unit_class": "operator", "required_fields": ["inputs", "outcome"], "optional_fields": ["polarity", "authority", "confidence"]}}, "projection": _projection()},
            "secondary": {"scope": "session", "kinds": {
                "fact": {"primitive": "fact", "unit_class": "context", "required_fields": ["atom"], "optional_fields": ["polarity", "authority", "confidence"]},
                "rule": {"primitive": "rule", "unit_class": "operator", "required_fields": ["inputs", "outcome"], "optional_fields": ["polarity", "authority", "confidence"]}}, "projection": _projection(True)},
        },
        "optimizer": {"lane": "signed_energy_v1", "candidate_threshold": .5, "alternative_margin": .1, "path_decay": 1.0, "maximum_sweeps": 16, "primary_weight": 1.0, "weight_weight": 1.0, "secondary_weight": 1.0, "disclosure": "full"},
        "instructions": list(INSTRUCTIONS), "resource_limits": {"maximum_units": 4096, "maximum_ports": 8192, "maximum_operations": 256},
    }
    high = side == "high"
    tier = "secondary" if family.startswith("secondary_") else "weight"
    projection = template["tier_contracts"][tier]["projection"]
    if family in {"weight_authority", "secondary_authority"} and not high:
        projection.update(authority_mode="use_constant", authority_constant=.4)
    elif family in {"weight_operator", "secondary_operator"}:
        projection["operator"] = "if_any_then" if high else "if_all_then"
    elif family == "weight_port":
        projection["input_role"] = "evidence" if high else "premise"
    elif family == "weight_coordinate" and high:
        template["dimensions"].append({"name": "confidence", "type": "scalar"})
        projection["coordinates"].append("confidence")
    elif family == "secondary_polarity":
        projection["polarity_default"] = "positive" if high else "negative"
    elif family == "tier_weight":
        template["optimizer"]["weight_weight"] = 1.0 if high else .5
    elif family == "decision_policy":
        template["optimizer"]["candidate_threshold"] = .5 if high else .8
    elif family == "propagation":
        template["optimizer"]["maximum_sweeps"] = 8 if high else 1
    return template


def primary_source(prefix="base"):
    return {"document_revision": "primary-source/2", "tenant_id": "tenant-a", "reality_id": "reality-a", "source_id": f"primary:{prefix}", "source_text": "opaque Primary base", "units": [{"source_unit_id": "identity", "kind": "identity", "name": "Parasite F4"}]}


def document(prefix, tier, revision, operations, *, parent=None, session="session-a", mode="patch", source=None):
    return {"document_revision": "reality-source/1", "tenant_id": "tenant-a", "reality_id": "reality-a", "tier": tier, "session_id": None if tier == "weight" else session, "source_id": source or f"source:{prefix}", "source_revision": revision, "parent_revision": parent, "source_text": f"opaque source {prefix}", "mode": mode, "operations": operations}


def put_fact(operation_id, unit_id, atom, polarity="positive", authority=1.0, **extra):
    return {"operation_id": operation_id, "op": "put", "source_unit_id": unit_id, "kind": "fact", "atom": atom, "polarity": polarity, "authority": authority, **extra}


def put_rule(operation_id, unit_id, inputs, outcome, polarity="positive", authority=1.0, **extra):
    return {"operation_id": operation_id, "op": "put", "source_unit_id": unit_id, "kind": "rule", "inputs": inputs, "outcome": outcome, "polarity": polarity, "authority": authority, **extra}


def retract(operation_id, target, reason="explicit correction"):
    return {"operation_id": operation_id, "op": "retract", "target_unit_id": target, "reason": reason}


def query(prefix, target, session="session-a"):
    return {"query_id": f"query:{prefix}", "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "target": target}


def causal_cases():
    rows = []
    for family in CAUSAL_FAMILIES:
        for scenario in range(8):
            prefix = f"causal:{family}:{scenario}"; tier = "secondary" if family.startswith("secondary_") else "weight"; target = f"{prefix}:goal"
            operations = []
            if family in {"weight_operator", "secondary_operator", "weight_port"}:
                inputs = [f"{prefix}:e{i}" for i in range(2 + scenario % 2)]
                operations = [put_fact("op:f", "fact", inputs[0]), put_rule("op:r", "rule", inputs, target)]
            elif family == "propagation":
                previous = f"{prefix}:seed"; operations = [put_fact("op:seed", "seed", previous)]
                for hop in range(3):
                    outcome = target if hop == 2 else f"{prefix}:hop:{hop}"
                    operations.append(put_rule(f"op:r:{hop}", f"rule:{hop}", [previous], outcome)); previous = outcome
            else:
                authority = .6 if family in {"weight_authority", "secondary_authority", "decision_policy"} else .8 if family == "tier_weight" else 1.0
                operation = put_fact("op:fact", "fact", target, authority=authority)
                if family == "secondary_polarity": operation.pop("polarity")
                if family == "weight_coordinate": operation["confidence"] = .75
                operations = [operation]
            for extra in range(scenario % 3):
                operations.append(put_fact(f"op:x:{extra}", f"extra:{extra}", f"{prefix}:extra:{extra}", polarity="negative" if extra % 2 else "positive", confidence=.8))
            doc = document(prefix, tier, "r1", operations)
            for side in ("low", "high"):
                rows.append({"case_id": f"causal-{family}-{scenario}-{side}", "category": "causal", "family": family, "pair_id": f"{family}-{scenario}", "side": side, "root": root_template(family, side, scenario), "primary": primary_source(prefix), "documents": [doc], "query": query(prefix, target), "expected_change": "topology" if family in {"weight_port", "weight_coordinate"} else "both" if family in {"weight_operator", "secondary_operator", "secondary_polarity", "weight_authority", "secondary_authority"} else "behavior"})
    return rows


def revision_cases():
    rows = []
    families = ("initial", "append", "patch", "correct", "retract_fact", "retract_rule", "replace", "clear_rollback")
    for family in families:
        for variant in range(8):
            prefix = f"revision:{family}:{variant}"; target = f"{prefix}:goal"; source = f"source:{prefix}"; steps = []
            if family == "retract_rule":
                seed = f"{prefix}:seed"; first = document(prefix, "weight", "r1", [put_fact("op:s", "seed", seed), put_rule("op:r", "rule", [seed], target)], source=source)
            else:
                first = document(prefix, "secondary" if family == "clear_rollback" else "weight", "r1", [put_fact("op:1", "fact:old", target)], source=source)
            steps.append({"action": "apply", "document": first}); steps.append({"action": "ask", "query": query(prefix + ":before", target)})
            if family == "append":
                steps.append({"action": "apply", "document": document(prefix + ":two", "weight", "r1", [put_fact("op:2", "fact:two", f"{prefix}:second")], source=source + ":two")})
            elif family == "patch":
                steps.append({"action": "apply", "document": document(prefix, "weight", "r2", [put_fact("op:2", "fact:new", f"{prefix}:new")], parent="r1", source=source)})
            elif family == "correct":
                steps.append({"action": "apply", "document": document(prefix, "weight", "r2", [retract("op:x", "fact:old"), put_fact("op:2", "fact:new", target, "negative")], parent="r1", source=source)})
                steps.append({"action": "ask", "query": query(prefix + ":after", target)})
            elif family == "retract_fact":
                steps.append({"action": "apply", "document": document(prefix, "weight", "r2", [retract("op:x", "fact:old")], parent="r1", source=source)})
                steps.append({"action": "ask", "query": query(prefix + ":after", target)})
            elif family == "retract_rule":
                steps.append({"action": "apply", "document": document(prefix, "weight", "r2", [retract("op:x", "rule")], parent="r1", source=source)}); steps.append({"action": "ask", "query": query(prefix + ":after", target)})
            elif family == "replace":
                steps.append({"action": "apply", "document": document(prefix, "weight", "r2", [put_fact("op:2", "other", f"{prefix}:other")], parent="r1", mode="replace_source", source=source)}); steps.append({"action": "ask", "query": query(prefix + ":after", target)})
            elif family == "clear_rollback":
                steps.append({"action": "mark_state", "name": "before_clear"}); steps.append({"action": "clear", "session": "session-a", "reason": "explicit clear"}); steps.append({"action": "ask", "query": query(prefix + ":cleared", target)}); steps.append({"action": "rollback", "name": "before_clear"}); steps.append({"action": "ask", "query": query(prefix + ":rollback", target)})
            rows.append({"case_id": f"revision-{family}-{variant}", "category": "revision", "family": family, "root": root_template("weight_operator", "high", variant), "primary": primary_source(prefix), "steps": steps})
    return rows


def integrated_cases(category="integrated", count=48):
    rows = []
    for index in range(count):
        family = index % 6; prefix = f"{category}:{index}:x{(index * 7919) % 104729}"; target = f"{prefix}:goal"; docs = []
        if family == 0:
            docs = [document(prefix, "weight", "r1", [put_fact("op:f", "fact", target)])]
        elif family == 1:
            seed = f"{prefix}:seed"; mid = f"{prefix}:mid"; docs = [document(prefix, "weight", "r1", [put_fact("op:s", "seed", seed), put_rule("op:1", "r1", [seed], mid), put_rule("op:2", "r2", [mid], target)])]
        elif family == 2:
            context = f"{prefix}:context"; docs = [document(prefix + ":w", "weight", "r1", [put_rule("op:r", "rule", [context], target)]), document(prefix + ":s", "secondary", "r1", [put_fact("op:c", "context", context)])]
        elif family == 3:
            base = f"{prefix}:base"; task = f"{prefix}:task"; docs = [document(prefix + ":w", "weight", "r1", [put_fact("op:b", "base", base), put_rule("op:r", "rule", [base, task], target)]), document(prefix + ":s", "secondary", "r1", [put_fact("op:t", "task", task)])]
        elif family == 4:
            docs = [document(prefix + ":p", "weight", "r1", [put_fact("op:p", "positive", target, authority=.8)]), document(prefix + ":n", "secondary", "r1", [put_fact("op:n", "negative", target, "negative", .8)])]
        else:
            docs = [document(prefix, "weight", "r1", [put_fact("op:x", "other", f"{prefix}:other")])]
        rows.append({"case_id": f"{category}-{index}", "category": category, "family": str(family), "root": root_template("weight_operator", "high", index), "primary": primary_source(prefix), "documents": docs, "query": query(prefix, target)})
    return rows


def invalid_cases():
    attacks = ("cross_reality", "weight_session", "secondary_session", "bad_root", "bad_revision", "cross_tier_retract")
    rows = []
    for attack in attacks:
        for variant in range(8):
            prefix = f"invalid:{attack}:{variant}"; root = root_template("weight_operator", "high", variant); initial = document(prefix, "weight", "r1", [put_fact("op:1", "fact", f"{prefix}:goal")]); bad = deepcopy(initial); setup = []
            if attack == "cross_reality": bad["reality_id"] = "reality-b"
            elif attack == "weight_session": bad["session_id"] = "session-a"
            elif attack == "secondary_session": bad["tier"] = "secondary"; bad["session_id"] = None
            elif attack == "bad_root": root["tier_contracts"]["weight"]["projection"]["operator"] = "execute_python"
            elif attack == "bad_revision": setup = [initial]; bad = document(prefix, "weight", "r3", [put_fact("op:2", "new", f"{prefix}:new")], parent="wrong")
            else:
                setup = [initial]; bad = document(prefix, "secondary", "r1", [retract("op:x", "fact")], source=initial["source_id"])
            rows.append({"case_id": f"invalid-{attack}-{variant}", "category": "invalid", "attack": attack, "root": root, "primary": primary_source(prefix), "setup": setup, "invalid_document": bad})
    return rows


def lifecycle_cases():
    rows = []
    modes = ("determinism", "restart", "rollback", "corruption")
    for mode in modes:
        for variant in range(8):
            base = integrated_cases("life", 48)[variant * 6 + variant % 6]
            rows.append({**base, "case_id": f"lifecycle-{mode}-{variant}", "category": "lifecycle", "mode": mode})
    return rows


def holdout_cases():
    return integrated_cases("holdout", 32)


def panel():
    rows = causal_cases() + revision_cases() + integrated_cases() + invalid_cases() + lifecycle_cases() + holdout_cases()
    assert len(rows) == 384 and len({row["case_id"] for row in rows}) == 384
    return rows


def preflight():
    return causal_cases()[:4] + revision_cases()[:4] + integrated_cases()[:4] + invalid_cases()[:4] + lifecycle_cases()[:4] + holdout_cases()[:4]
