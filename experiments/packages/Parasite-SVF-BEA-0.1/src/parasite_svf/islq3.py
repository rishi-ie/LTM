"""ISLQ-3 joint identity-role binding and categorical relation lowering."""

from __future__ import annotations

import itertools
import math
import os
import resource
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
from parasite_v1.bea.contracts import (
    BEARoot,
    FieldAtom,
    FieldFactor,
    FieldGeneration,
    Provenance,
    RequestProgram,
    SignedLiteral,
    TargetPattern,
)
from parasite_v1.bea.runtime import BEARuntime
from parasite_v1.bea.solver import solve
from parasite_v1.bea.verifier import verify as verify_bea
from parasite_v1.contracts import SourceSpan
from parasite_v1.contracts import digest as bea_digest

from .contracts import bytes_digest, canonical, digest, plain
from .islq import RELATIONS, _case_rows, _hypotheses, _residual_spans
from .islq2 import ISLQ2Result, _acyclic, _relation_with_path
from .jtrq import _install_socket_guard, _write
from .jtrq2 import PairEncoder
from .qualify import _runtime_hashes
from .rdfq2 import model_manifest

EXPERIMENT = "ISLQ-3"
TEMPERATURE = 0.1
CLASSIFICATIONS = {
    "pass": "ISLQ-3-A — JOINT CATEGORICAL PIPELINE PASS",
    "semantic": "ISLQ-3-B — JOINT CATEGORICAL PIPELINE FAILURE",
}


def _entity_binding(spans, hypothesis):
    if hypothesis.kind not in {"fact", "conjunction"}:
        return None
    candidates = _residual_spans(spans, hypothesis)
    concept_centers = tuple(sum(interval) / 2 for interval in hypothesis.occupied)
    scored = []
    for span in candidates:
        center = (span["start"] + span["end"]) / 2
        proximity = max(
            (1 / (1 + abs(center - concept_center)) for concept_center in concept_centers),
            default=0.0,
        )
        specificity = min(1.0, len(span["normalized"]) / 12)
        token_coverage = min(1.0, len(span["ids"]) / 4)
        role_weight = 0.5 * proximity + 0.3 * specificity + 0.2 * token_coverage
        scored.append((role_weight, len(span["normalized"]), len(span["ids"]), span["serial"], span))
    if not scored:
        return None
    role_weight, _length, _tokens, _serial, span = max(scored)
    return {
        "serial": span["serial"],
        "surface": span["surface"],
        "start": span["start"],
        "end": span["end"],
        "role_weight": float(role_weight),
    }


def _project(sentences, active):
    compiled = [_hypotheses(sentence, active) for sentence in sentences]
    hypotheses = [item[0] for item in compiled]
    spans = [item[1] for item in compiled]
    bindings = [
        {hypothesis.hypothesis_sha256: _entity_binding(sentence_spans, hypothesis)
         for hypothesis in sentence_hypotheses}
        for sentence_hypotheses, sentence_spans in zip(hypotheses, spans, strict=True)
    ]
    pairs = [(i, j) for i in range(len(sentences)) for j in range(len(sentences)) if i != j]
    relation_minima = {(i, j, relation): math.inf for i, j in pairs for relation in RELATIONS}
    unknown_minima = {(i, j): math.inf for i, j in pairs}
    witnesses = {}
    unknown_witnesses = {}
    state_rows = []
    for state in itertools.product(*hypotheses):
        state_hash = digest(("islq3-state/1", tuple(item.hypothesis_sha256 for item in state)))
        state_rows.append(state_hash)
        selected_bindings = tuple(
            bindings[index][hypothesis.hypothesis_sha256]
            for index, hypothesis in enumerate(state)
        )
        binding_cost = sum(
            -math.log(max(binding["role_weight"], 1e-12))
            for binding in selected_bindings if binding is not None
        )
        base = sum(-math.log(max(item.score, 1e-12)) for item in state) + binding_cost
        rules = tuple((index, *item.rule) for index, item in enumerate(state) if item.rule is not None)
        if not _acyclic(rules):
            continue
        for i, j in pairs:
            relation, proof_path = _relation_with_path(state[i], state[j], rules)
            left_binding, right_binding = selected_bindings[i], selected_bindings[j]
            same_identity = (
                left_binding is not None
                and right_binding is not None
                and left_binding["serial"] == right_binding["serial"]
            )
            if relation is None or not same_identity:
                if base < unknown_minima[(i, j)]:
                    unknown_minima[(i, j)] = base
                    unknown_witnesses[(i, j)] = {
                        "state_sha256": state_hash,
                        "reason": "no_relation" if relation is None else "identity_mismatch",
                        "left_binding": left_binding,
                        "right_binding": right_binding,
                    }
                continue
            identity_weight = math.sqrt(
                left_binding["role_weight"] * right_binding["role_weight"]
            )
            energy = base - math.log(identity_weight)
            key = (i, j, relation)
            if energy < relation_minima[key]:
                relation_minima[key] = energy
                witnesses[key] = {
                    "state_sha256": state_hash,
                    "identity_serial": left_binding["serial"],
                    "identity_weight": float(identity_weight),
                    "left_binding": left_binding,
                    "right_binding": right_binding,
                    "proof_path": proof_path,
                    "hypotheses": tuple(item.hypothesis_sha256 for item in state),
                }

    relations = []
    unknowns = []
    for i, j in pairs:
        unknown_energy = unknown_minima[(i, j)]
        energies = np.asarray(
            [relation_minima[(i, j, relation)] for relation in RELATIONS] + [unknown_energy],
            dtype=np.float64,
        )
        finite = np.isfinite(energies)
        logits = np.full(4, -np.inf, dtype=np.float64)
        logits[finite] = -(energies[finite] - energies[finite].min()) / TEMPERATURE
        probability = np.exp(logits - np.max(logits))
        probability /= probability.sum()
        unknowns.append({
            "subject": i,
            "object": j,
            "energy": float(unknown_energy),
            "mass": float(probability[3]),
            "witness": unknown_witnesses[(i, j)],
        })
        for relation_index, relation in enumerate(RELATIONS):
            key = (i, j, relation)
            energy = relation_minima[key]
            witness = witnesses.get(key)
            trace = (
                key,
                None if not math.isfinite(energy) else float(energy),
                float(unknown_energy),
                tuple(float(value) for value in probability),
                witness,
            )
            relations.append({
                "subject": i,
                "object": j,
                "relation": relation,
                "energy": None if not math.isfinite(energy) else float(energy),
                "unknown_energy": float(unknown_energy),
                "energy_advantage": None if not math.isfinite(energy) else float(unknown_energy - energy),
                "positive_mass": float(probability[relation_index]),
                "unknown_mass": float(probability[3]),
                "witness": witness,
                "trace_sha256": digest(("islq3-relation/1", trace)),
            })
    return {
        "hypothesis_counts": tuple(len(group) for group in hypotheses),
        "state_count": len(state_rows),
        "state_sha256": digest(tuple(state_rows)),
        "unknowns": tuple(unknowns),
        "relations": tuple(relations),
    }


def _lower(case_id, sources, projection, subject, obj, root):
    atoms, factors, provenance = {}, [], []
    source_hashes = [bytes_digest(text.encode()) for text in sources]
    for item in projection["relations"]:
        key = (item["subject"], item["object"], item["relation"])
        atom_id = bea_digest(("islq3-relation-atom/1", case_id, key))
        atoms[key] = FieldAtom(
            atom_id,
            "relation",
            tuple(str(value) for value in key),
            "Relation",
            f"{key[2]}({key[0]},{key[1]})",
        )
        span = SourceSpan(0, len(sources[key[0]]), 0, len(sources[key[0]].encode()), sources[key[0]])
        factor_id = bea_digest(("islq3-categorical-factor/1", item["trace_sha256"], item["witness"]))
        provenance_id = bea_digest((source_hashes[key[0]], span, factor_id))
        provenance.append(Provenance(
            provenance_id,
            f"source-{key[0]}",
            source_hashes[key[0]],
            "factor",
            factor_id,
            span,
        ))
        factors.append(FieldFactor(
            factor_id,
            "asserts",
            (),
            SignedLiteral(atom_id, 1),
            f"source-{key[0]}",
            source_hashes[key[0]],
            f"group-{key[0]}",
            1.0,
            item["positive_mass"],
            1.0,
            "standard",
            "global",
            None,
            None,
            provenance_id,
        ))
    base_field = FieldGeneration(
        "",
        None,
        root.sha256,
        bea_digest(("islq3-categorical-lowering/1", case_id, projection["state_sha256"])),
        tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
        tuple(sorted(factors, key=lambda item: item.factor_id)),
        (),
        tuple(sorted(provenance, key=lambda item: item.provenance_id)),
        tuple((f"group-{index}", (f"source-{index}",)) for index in range(len(sources))),
        tuple(f"source-{index}" for index in range(len(sources))),
        (),
        (),
        (),
    )
    field = replace(base_field, generation_sha256=bea_digest(base_field.payload()))
    request_base = RequestProgram(
        "",
        case_id,
        root.tenant_id,
        root.reality_id,
        "islq3",
        field.generation_sha256,
        TargetPattern("relation", (str(subject), str(obj), "?answer"), "Relation"),
        (),
        "global",
        None,
        (("alternative_margin", root.alternative_margin),),
        64,
    )
    request = replace(request_base, request_sha256=bea_digest(request_base.payload()))
    return field, request


def _execute(expected, projection, field, request, root):
    from .islq3_verify import verify_lowering, verify_projection

    projection_certificate = verify_projection(projection)
    lowering_certificate = verify_lowering(field, projection)
    if not projection_certificate["verified"] or not lowering_certificate["verified"]:
        return {
            "selected": None,
            "disposition": "quarantine",
            "correct": False,
            "projection_verified": False,
            "bea_verified": False,
            "replay": False,
        }
    certificate = verify_bea(field, request, root, solve(field, request, root))
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(field, certificate)
    rendered = renderer._render(bundle)
    replay = verify_bea(field, request, root, solve(field, request, root))
    replay_bundle = renderer._authorize(field, replay)
    replay_rendered = renderer._render(replay_bundle)
    selected = certificate.selected.value if certificate.selected else None
    replay_equal = (
        certificate.certificate_sha256 == replay.certificate_sha256
        and bundle.authorization_sha256 == replay_bundle.authorization_sha256
        and canonical(rendered) == canonical(replay_rendered)
    )
    expected_disposition = "unknown" if expected is None else "answer"
    correct = (
        selected == expected
        and certificate.disposition == expected_disposition
        and certificate.verified
        and replay_equal
    )
    return {
        "selected": selected,
        "disposition": certificate.disposition,
        "correct": correct,
        "projection_verified": True,
        "bea_verified": certificate.verified,
        "replay": replay_equal,
        "response": rendered.response_text,
        "projection_sha256": projection_certificate["certificate_sha256"],
        "lowering_sha256": lowering_certificate["certificate_sha256"],
        "bea_sha256": certificate.certificate_sha256,
        "authorization_sha256": bundle.authorization_sha256,
    }


def qualify(model_path: str | Path, artifact_dir: str | Path):
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("ISLQ3_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    repo = Path(__file__).resolve().parents[5]
    runtime_before = _runtime_hashes(repo)
    model = model_manifest(model_path)
    panel = _case_rows()
    panel_hash = digest(("islq3-repair-panel/1", panel))
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    _install_socket_guard()
    encoder = PairEncoder(model_path)
    executions = []
    root = BEARoot.load(repo / "runtime/config/root-v19.json")
    for row in panel:
        for control in (False, True):
            item = row["control"] if control else row
            sources = tuple(item["sources"])
            sentences = encoder.encode(list(sources))
            projection = _project(sentences, tuple(item["active"]))
            case_id = item.get("control_id", row["case_id"]).replace("islq-", "islq3-", 1)
            field, request = _lower(
                case_id,
                sources,
                projection,
                int(item["subject"]),
                int(item["object"]),
                root,
            )
            result = _execute(item["expected"], projection, field, request, root)
            executions.append({
                "id": case_id,
                "control": control,
                "category": row["category"],
                "expected": item["expected"],
                "field_sha256": field.generation_sha256,
                "request_sha256": request.request_sha256,
                "projection": projection,
                "result": result,
            })
    del encoder
    cases = [item for item in executions if not item["control"]]
    controls = [item for item in executions if item["control"]]
    case_accuracy = sum(item["result"]["correct"] for item in cases) / len(cases)
    control_accuracy = sum(item["result"]["correct"] for item in controls) / len(controls)
    projection_agreement = sum(item["result"]["projection_verified"] for item in executions) / len(executions)
    bea_agreement = sum(item["result"]["bea_verified"] for item in executions) / len(executions)
    replay_agreement = sum(item["result"]["replay"] for item in executions) / len(executions)
    incorrect = sum(item["result"]["selected"] is not None and not item["result"]["correct"] for item in executions)
    runtime_changed = _runtime_hashes(repo) != runtime_before
    passed = (
        case_accuracy,
        control_accuracy,
        projection_agreement,
        bea_agreement,
        replay_agreement,
        incorrect,
        runtime_changed,
    ) == (1.0, 1.0, 1.0, 1.0, 1.0, 0, False)
    _write(destination / "panel.json", {"schema": "islq3-repair-panel/1", "rows": panel})
    _write(destination / "executions.json", tuple(executions))
    _write(destination / "counterexamples.json", tuple(
        item for item in executions if not item["result"]["correct"]
    ))
    _write(destination / "manifests.json", {
        "model": model["manifest_sha256"],
        "panel": panel_hash,
        "runtime": digest(runtime_before),
        "architecture": bytes_digest((repo / "architecture/semantic-ltm.md").read_bytes()),
        "predecessor_result": "7be4bf7b20b680be848a1b952396a5edefe80108efe617b1bfeb569bd7ba8965",
    })
    base = ISLQ2Result(
        EXPERIMENT,
        CLASSIFICATIONS["pass"] if passed else CLASSIFICATIONS["semantic"],
        None if passed else "authorized-answer accuracy",
        len(cases),
        len(controls),
        case_accuracy,
        control_accuracy,
        projection_agreement,
        bea_agreement,
        replay_agreement,
        incorrect,
        0,
        0,
        runtime_changed,
        time.monotonic() - started,
        int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
        "",
    )
    result = replace(base, result_sha256=digest(("islq3-result/1", base.payload())))
    _write(destination / "result.json", result)
    return plain(result)
