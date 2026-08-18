"""ISLQ-2 evidence-derived unknown and witness-scoped lowering repair."""

from __future__ import annotations

import itertools
import math
import os
import resource
import time
from dataclasses import dataclass, replace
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
from .islq import RELATIONS, _case_rows, _hypotheses, _identity_weight
from .jtrq import _install_socket_guard, _write
from .jtrq2 import PairEncoder
from .qualify import _runtime_hashes
from .rdfq2 import model_manifest

EXPERIMENT = "ISLQ-2"
TEMPERATURE = 0.1
CLASSIFICATIONS = {
    "pass": "ISLQ-2-A — WITNESS-SCOPED PIPELINE PASS",
    "semantic": "ISLQ-2-B — WITNESS-SCOPED PIPELINE FAILURE",
}


@dataclass(frozen=True, slots=True)
class ISLQ2Result:
    experiment_id: str
    classification: str
    first_failed_gate: str | None
    cases: int
    controls: int
    case_accuracy: float
    control_accuracy: float
    projection_agreement: float
    bea_agreement: float
    replay_agreement: float
    incorrect_accepted_answers: int
    request_time_model_calls: int
    network_calls: int
    runtime_v19_changed: bool
    elapsed_seconds: float
    peak_rss_bytes: int
    result_sha256: str

    def payload(self):
        value = plain(self)
        value.pop("result_sha256")
        return value


def _acyclic(rules):
    graph = {}
    for _sentence, left, right in rules:
        graph.setdefault(left, set()).add(right)

    def visit(node, active, done):
        if node in active:
            return False
        if node in done:
            return True
        active.add(node)
        if any(not visit(child, active, done) for child in graph.get(node, ())):
            return False
        active.remove(node)
        done.add(node)
        return True

    return all(visit(node, set(), set()) for node in graph)


def _reachable_with_paths(atoms, rules):
    positive = {dimension: () for dimension, polarity in atoms if polarity > 0}
    negative = {dimension: () for dimension, polarity in atoms if polarity < 0}
    for _depth in range(3):
        changed = False
        for sentence, left, right in rules:
            if left in positive and right not in positive:
                positive[right] = positive[left] + (sentence,)
                changed = True
        if not changed:
            break
    return positive, negative


def _relation_with_path(left_h, right_h, rules):
    if left_h.kind not in {"fact", "conjunction"} or right_h.kind not in {"fact", "conjunction"}:
        return None, ()
    left_atoms, right_atoms = set(left_h.atoms), set(right_h.atoms)
    if left_atoms == right_atoms:
        return "same_meaning", ()
    positive, negative = _reachable_with_paths(left_atoms, rules)
    contradiction_paths = []
    for dimension, polarity in right_atoms:
        if polarity > 0 and dimension in negative:
            contradiction_paths.extend(negative[dimension])
        elif polarity < 0 and dimension in positive:
            contradiction_paths.extend(positive[dimension])
    if contradiction_paths or any((dimension, -polarity) in left_atoms for dimension, polarity in right_atoms):
        return "contradicts", tuple(dict.fromkeys(contradiction_paths))
    paths = []
    for dimension, polarity in right_atoms:
        source = positive if polarity > 0 else negative
        if dimension not in source:
            return None, ()
        paths.extend(source[dimension])
    return "entails", tuple(dict.fromkeys(paths))


def _project(sentences, active):
    compiled = [_hypotheses(sentence, active) for sentence in sentences]
    hypotheses = [item[0] for item in compiled]
    spans = [item[1] for item in compiled]
    document_frequency = {
        serial: sum(any(span["serial"] == serial for span in group) for group in spans)
        for serial in {span["serial"] for group in spans for span in group}
    }
    pairs = [(i, j) for i in range(len(sentences)) for j in range(len(sentences)) if i != j]
    relation_minima = {(i, j, relation): math.inf for i, j in pairs for relation in RELATIONS}
    unknown_minima = {(i, j): math.inf for i, j in pairs}
    witnesses = {}
    unknown_witnesses = {}
    state_rows = []
    for state in itertools.product(*hypotheses):
        state_hash = digest(("islq2-state/1", tuple(item.hypothesis_sha256 for item in state)))
        state_rows.append(state_hash)
        base = sum(-math.log(max(item.score, 1e-12)) for item in state)
        rules = tuple((index, *item.rule) for index, item in enumerate(state) if item.rule is not None)
        if not _acyclic(rules):
            continue
        for i, j in pairs:
            relation, proof_path = _relation_with_path(state[i], state[j], rules)
            weight, serial = _identity_weight(
                spans[i], spans[j], state[i], state[j], document_frequency, len(sentences),
            )
            if relation is None or weight <= 0:
                if base < unknown_minima[(i, j)]:
                    unknown_minima[(i, j)] = base
                    unknown_witnesses[(i, j)] = (state_hash, "no_relation")
                continue
            energy = base - math.log(weight)
            key = (i, j, relation)
            if energy < relation_minima[key]:
                relation_minima[key] = energy
                witnesses[key] = {
                    "state_sha256": state_hash,
                    "identity_serial": serial,
                    "identity_weight": weight,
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
                "opposing_mass": float(max(probability[index] for index in range(3) if index != relation_index)),
                "unknown_mass": float(probability[3]),
                "witness": witness,
                "trace_sha256": digest(("islq2-relation/1", trace)),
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
        atom_id = bea_digest(("islq2-relation-atom/1", case_id, key))
        atoms[key] = FieldAtom(
            atom_id,
            "relation",
            tuple(str(value) for value in key),
            "Relation",
            f"{key[2]}({key[0]},{key[1]})",
        )
        span = SourceSpan(0, len(sources[key[0]]), 0, len(sources[key[0]].encode()), sources[key[0]])
        for polarity, confidence, label in (
            (1, item["positive_mass"], "positive"),
            (-1, item["opposing_mass"], "opposing"),
        ):
            factor_id = bea_digest(("islq2-witness-factor/1", item["trace_sha256"], label, item["witness"]))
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
                SignedLiteral(atom_id, polarity),
                f"source-{key[0]}",
                source_hashes[key[0]],
                f"group-{key[0]}",
                1.0,
                confidence,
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
        bea_digest(("islq2-witness-lowering/1", case_id, projection["state_sha256"])),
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
        "islq2",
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
    from .islq2_verify import verify_lowering, verify_projection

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
        raise FileExistsError("ISLQ2_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    repo = Path(__file__).resolve().parents[5]
    runtime_before = _runtime_hashes(repo)
    model = model_manifest(model_path)
    panel = _case_rows()
    panel_hash = digest(("islq2-repair-panel/1", panel))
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
            case_id = item.get("control_id", row["case_id"]).replace("islq-", "islq2-", 1)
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
    _write(destination / "panel.json", {"schema": "islq2-repair-panel/1", "rows": panel})
    _write(destination / "executions.json", tuple(executions))
    _write(destination / "counterexamples.json", tuple(
        item for item in executions if not item["result"]["correct"]
    ))
    _write(destination / "manifests.json", {
        "model": model["manifest_sha256"],
        "panel": panel_hash,
        "runtime": digest(runtime_before),
        "architecture": bytes_digest((repo / "architecture/semantic-ltm.md").read_bytes()),
        "predecessor_result": "89523041894bac3a8ff0c179ff27ccad4e3a2910d3b188c196e9d810b0c18edb",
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
    result = replace(base, result_sha256=digest(("islq2-result/1", base.payload())))
    _write(destination / "result.json", result)
    return plain(result)
