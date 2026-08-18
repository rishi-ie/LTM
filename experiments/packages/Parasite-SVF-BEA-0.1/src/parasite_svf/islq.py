"""ISLQ-1 quick end-to-end identity-serial latent qualification."""

from __future__ import annotations

import itertools
import math
import os
import resource
import time
import unicodedata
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
from .jtrq import _dtw, _install_socket_guard, _write
from .jtrq2 import PairEncoder
from .odq import CONCEPTS
from .qualify import _runtime_hashes
from .rdfq2 import model_manifest

EXPERIMENT = "ISLQ-1"
RELATIONS = ("same_meaning", "entails", "contradicts")
STRUCTURAL = frozenset({
    "a", "all", "an", "and", "according", "confirms", "every", "is", "not",
    "of", "record", "register", "reports", "states", "that", "the", "to",
})
UNKNOWN_PENALTY = 0.5
TEMPERATURE = 0.1
CLASSIFICATIONS = {
    "pass": "ISLQ-1-A — BOUNDED IDENTITY-SERIAL PIPELINE PASS",
    "semantic": "ISLQ-1-B — IDENTITY-SERIAL PIPELINE FAILURE",
    "integrity": "ISLQ-1-C — EXPERIMENT INTEGRITY FAILURE",
    "execution": "ISLQ-1-D — EXECUTION INCOMPLETE",
}


@dataclass(frozen=True, slots=True)
class Hypothesis:
    kind: str
    atoms: tuple[tuple[str, int], ...]
    rule: tuple[str, str] | None
    score: float
    occupied: tuple[tuple[int, int], ...]
    hypothesis_sha256: str


@dataclass(frozen=True, slots=True)
class ISLQResult:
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


def _norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _case_rows():
    names = (
        "Iris North", "Felix Grant", "Maya Frost", "Jonas Reed",
        "Talia Brooks", "Hugo Price", "Elena Shaw", "Damon West",
        "Priya Cole", "Miles Ford", "Clara Ross", "Simon Gray",
        "Lena Wood", "Oscar Bell", "Nadia Stone", "Elias Hart",
        "Mira Lane", "Theo Marsh", "Sara Blake", "Julian Cross",
        "Aisha Wells", "Roman Fields", "Leah Crane", "Calvin Snow",
        "Rina Park", "Adrian Lake", "Eva Rivers", "Martin Dean",
        "Nina Rose", "Victor King", "Sonia Vale", "Arthur Quinn",
    )
    categories = (
        "same", "conjunction_entails", "contradiction", "direction_reversal",
        "one_hop", "two_hop", "missing_premise", "identity_distractor",
    )
    rows = []
    for category_index, category in enumerate(categories):
        for offset in range(4):
            index = category_index * 4 + offset
            entity = names[index]
            other = names[(index + 7) % len(names)]
            a, b, c = tuple(CONCEPTS[(index + step * 3) % 12][step % 2] for step in range(3))
            active = tuple(CONCEPTS[(index + step * 3) % 12][0] for step in range(3))
            # Use the registered aliases while retaining canonical dimension IDs.
            if category == "same":
                sources = (f"{entity} is {a}.", f"The record confirms {entity} is {a}.")
                expected, subject, obj = "same_meaning", 0, 1
                control = (f"Nova Lane is {a}.", f"The record confirms Nova Lane is {a}.")
                control_expected, control_subject, control_object = "same_meaning", 0, 1
            elif category == "conjunction_entails":
                sources = (f"{entity} is {a} and {b}.", f"{entity} is {a}.")
                expected, subject, obj = "entails", 0, 1
                control = sources
                control_expected, control_subject, control_object = None, 1, 0
            elif category == "contradiction":
                sources = (f"{entity} is {a}.", f"{entity} is not {a}.")
                expected, subject, obj = "contradicts", 0, 1
                control = (f"{entity} is {a}.", f"{entity} is {a}.")
                control_expected, control_subject, control_object = "same_meaning", 0, 1
            elif category == "direction_reversal":
                sources = (f"{entity} is {a}.", f"{entity} is {a} and {b}.")
                expected, subject, obj = None, 0, 1
                control = sources
                control_expected, control_subject, control_object = "entails", 1, 0
            elif category == "one_hop":
                sources = (f"{entity} is {a}.", f"Every {a} is {b}.", f"{entity} is {b}.")
                expected, subject, obj = "entails", 0, 2
                control = (sources[0], sources[2])
                control_expected, control_subject, control_object = None, 0, 1
            elif category == "two_hop":
                sources = (f"{entity} is {a}.", f"Every {a} is {b}.",
                           f"Every {b} is {c}.", f"{entity} is {c}.")
                expected, subject, obj = "entails", 0, 3
                control = (sources[0], sources[1], sources[3])
                control_expected, control_subject, control_object = None, 0, 2
            elif category == "missing_premise":
                sources = (f"{entity} is {a}.", f"Every {a} is {b}.", f"{entity} is {c}.")
                expected, subject, obj = None, 0, 2
                control = (sources[0], sources[1], f"Every {b} is {c}.", sources[2])
                control_expected, control_subject, control_object = "entails", 0, 3
            else:
                sources = (f"The Atlas register states {entity} is {a}.",
                           f"The Atlas register states {other} is {a}.")
                expected, subject, obj = None, 0, 1
                control = (sources[0], f"The Atlas register states {entity} is {a}.")
                control_expected, control_subject, control_object = "same_meaning", 0, 1
            rows.append({
                "case_id": f"islq-{category}-{offset}", "category": category,
                "sources": sources, "active": active, "subject": subject, "object": obj,
                "expected": expected,
                "control": {
                    "control_id": f"islq-{category}-{offset}-control", "sources": control,
                    "active": active, "subject": control_subject, "object": control_object,
                    "expected": control_expected,
                },
            })
    return tuple(rows)


def _word_boundary(text, left, right):
    return (left == 0 or not text[left - 1].isalnum()) and (right == len(text) or not text[right].isalnum())


def _spans(sentence):
    rows = []
    for start in range(len(sentence["ids"])):
        for count in range(1, 5):
            end = start + count
            if end > len(sentence["ids"]):
                continue
            left, right = sentence["offsets"][start][0], sentence["offsets"][end - 1][1]
            surface = sentence["text"][left:right]
            if not any(char.isalnum() for char in surface) or not _word_boundary(sentence["text"], left, right):
                continue
            normalized = _norm(surface)
            serial = digest(("islq-identity-serial/1", normalized, sentence["ids"][start:end], count))
            rows.append({
                "start": start, "end": end, "char_start": left, "char_end": right,
                "surface": surface, "normalized": normalized, "serial": serial,
                "ids": sentence["ids"][start:end], "vectors": sentence["vectors"][start:end],
            })
    return rows


def _hypotheses(sentence, active):
    spans = _spans(sentence)
    aliases = {canonical: tuple(_norm(alias) for alias in CONCEPTS[index])
               for index, (canonical, *_rest) in enumerate(CONCEPTS) if canonical in active}
    found = {}
    for dimension in active:
        candidates = [span for span in spans if span["normalized"] in aliases[dimension]]
        found[dimension] = min(candidates, key=lambda span: (span["start"], span["end"])) if candidates else None
    operators = {}
    for operator, words in {
        "negation": {"not"}, "conjunction": {"and"}, "universal": {"every", "all"},
    }.items():
        candidates = [span for span in spans if span["normalized"] in words]
        operators[operator] = min(candidates, key=lambda span: (span["start"], span["end"])) if candidates else None

    def activation(item):
        return 0.99 if item is not None else 0.01

    values = []
    neg, conj, universal = (activation(operators[item]) for item in ("negation", "conjunction", "universal"))
    for dimension in active:
        concept = found[dimension]
        present = activation(concept)
        occupied = ((concept["start"], concept["end"]),) if concept else ()
        for polarity, score in (
            (1, present * (1 - neg) * (1 - universal) * (1 - conj)),
            (-1, present * neg * (1 - universal)),
        ):
            used = occupied + (((operators["negation"]["start"], operators["negation"]["end"]),)
                               if polarity < 0 and operators["negation"] else ())
            values.append(("fact", ((dimension, polarity),), None, max(1e-9, score), used))
    for left_index, left in enumerate(active):
        for right in active[left_index + 1:]:
            a, b = found[left], found[right]
            used = tuple((item["start"], item["end"]) for item in (a, b, operators["conjunction"]) if item)
            score = activation(a) * activation(b) * conj * (1 - universal)
            values.append(("conjunction", ((left, 1), (right, 1)), None, max(1e-9, score), used))
    for left in active:
        for right in active:
            if left == right:
                continue
            a, b = found[left], found[right]
            forward = 0.99 if a and b and a["start"] < b["start"] else 0.01
            used = tuple((item["start"], item["end"]) for item in (a, b, operators["universal"]) if item)
            score = activation(a) * activation(b) * universal * forward
            values.append(("rule", (), (left, right), max(1e-9, score), used))
    executable = any(found.values())
    values.append(("unknown", (), None, 0.01 if executable else 0.99, ()))
    output = []
    for kind, atoms, rule, score, occupied in values:
        base = Hypothesis(kind, tuple(sorted(atoms)), rule, float(score), tuple(sorted(occupied)), "")
        output.append(replace(base, hypothesis_sha256=digest(("islq-hypothesis/1", plain(base)))))
    return tuple(output), spans


def _residual_spans(spans, hypothesis):
    return tuple(span for span in spans
                 if span["normalized"] not in STRUCTURAL
                 and not any(not (span["end"] <= left or span["start"] >= right)
                             for left, right in hypothesis.occupied)
                 and not any(word in STRUCTURAL for word in span["normalized"].split()))


def _identity_weight(left_spans, right_spans, left_h, right_h, document_frequency, sentence_count):
    left = _residual_spans(left_spans, left_h)
    right = _residual_spans(right_spans, right_h)
    best, witness = 0.0, None
    for a in left:
        for b in right:
            if a["serial"] != b["serial"]:
                continue
            df = document_frequency.get(a["serial"], sentence_count)
            idf = math.log((sentence_count + 1) / (df + 1)) / math.log(sentence_count + 1)
            concept_positions_a = [sum(interval) / 2 for interval in left_h.occupied]
            concept_positions_b = [sum(interval) / 2 for interval in right_h.occupied]
            center_a, center_b = (a["start"] + a["end"]) / 2, (b["start"] + b["end"]) / 2
            proximity_a = max((1 / (1 + abs(center_a - value)) for value in concept_positions_a), default=0)
            proximity_b = max((1 / (1 + abs(center_b - value)) for value in concept_positions_b), default=0)
            specificity = min(1.0, (len(a["normalized"]) + len(b["normalized"])) / 24)
            alignment = math.exp(-_dtw(a["vectors"], b["vectors"])[0] / 0.1)
            weight = min(1.0, 0.35 + 0.20 * idf + 0.20 * ((proximity_a + proximity_b) / 2)
                         + 0.15 * specificity + 0.10 * alignment)
            if (weight, -len(a["ids"]), a["serial"]) > (best, -len(witness["ids"]) if witness else 0,
                                                          witness["serial"] if witness else ""):
                best, witness = weight, a
    return best, None if witness is None else witness["serial"]


def _reachable(atoms, rules):
    positive = {dimension for dimension, polarity in atoms if polarity > 0}
    negative = {dimension for dimension, polarity in atoms if polarity < 0}
    for _ in range(3):
        before = set(positive)
        for left, right in rules:
            if left in positive:
                positive.add(right)
        if positive == before:
            break
    return positive, negative


def _relation(left_h, right_h, rules):
    if left_h.kind not in {"fact", "conjunction"} or right_h.kind not in {"fact", "conjunction"}:
        return None
    left_atoms, right_atoms = set(left_h.atoms), set(right_h.atoms)
    if left_atoms == right_atoms:
        return "same_meaning"
    positive, negative = _reachable(left_atoms, rules)
    if any((dimension, -polarity) in left_atoms or (polarity > 0 and dimension in negative)
           or (polarity < 0 and dimension in positive) for dimension, polarity in right_atoms):
        return "contradicts"
    if all((polarity > 0 and dimension in positive) or (polarity < 0 and dimension in negative)
           for dimension, polarity in right_atoms):
        return "entails"
    return None


def _project(sentences, active):
    compiled = [_hypotheses(sentence, active) for sentence in sentences]
    hypotheses = [item[0] for item in compiled]
    spans = [item[1] for item in compiled]
    df = {}
    for serial in {span["serial"] for group in spans for span in group}:
        df[serial] = sum(any(span["serial"] == serial for span in group) for group in spans)
    state_rows = []
    relation_minima = {(i, j, relation): math.inf
                       for i in range(len(sentences)) for j in range(len(sentences)) if i != j
                       for relation in RELATIONS}
    witnesses = {}
    best_base = math.inf
    for state in itertools.product(*hypotheses):
        base = sum(-math.log(max(item.score, 1e-12)) for item in state)
        best_base = min(best_base, base)
        rules = tuple(item.rule for item in state if item.rule is not None)
        if any(left == right for left, right in rules):
            continue
        state_hash = digest(("islq-state/1", tuple(item.hypothesis_sha256 for item in state)))
        for i in range(len(sentences)):
            for j in range(len(sentences)):
                if i == j:
                    continue
                relation = _relation(state[i], state[j], rules)
                if relation is None:
                    continue
                weight, serial = _identity_weight(spans[i], spans[j], state[i], state[j], df, len(sentences))
                if weight <= 0:
                    continue
                energy = base - math.log(weight)
                key = (i, j, relation)
                if energy < relation_minima[key]:
                    relation_minima[key] = energy
                    witnesses[key] = (state_hash, serial, weight)
        state_rows.append(state_hash)
    relations = []
    unknown_energy = best_base + UNKNOWN_PENALTY
    for i in range(len(sentences)):
        for j in range(len(sentences)):
            if i == j:
                continue
            energies = np.asarray([relation_minima[(i, j, relation)] for relation in RELATIONS] + [unknown_energy])
            finite = np.isfinite(energies)
            logits = np.full(4, -np.inf)
            logits[finite] = -(energies[finite] - energies[finite].min()) / TEMPERATURE
            probability = np.exp(logits - np.max(logits))
            probability /= probability.sum()
            for relation_index, relation in enumerate(RELATIONS):
                key = (i, j, relation)
                relations.append({
                    "subject": i, "object": j, "relation": relation,
                    "energy": None if not math.isfinite(relation_minima[key]) else relation_minima[key],
                    "positive_mass": float(probability[relation_index]),
                    "opposing_mass": float(max(probability[index] for index in range(3) if index != relation_index)),
                    "witness": witnesses.get(key),
                    "trace_sha256": digest(("islq-relation/1", key, tuple(float(x) for x in probability), witnesses.get(key))),
                })
    return {
        "hypothesis_counts": tuple(len(group) for group in hypotheses),
        "state_count": len(state_rows), "state_sha256": digest(tuple(state_rows)),
        "relations": tuple(relations),
    }


def _lower(case_id, sources, projection, subject, obj, root):
    atoms, factors, provenance = {}, [], []
    source_hashes = [bytes_digest(text.encode()) for text in sources]
    for item in projection["relations"]:
        key = (item["subject"], item["object"], item["relation"])
        atom_id = bea_digest(("islq-relation-atom/1", case_id, key))
        atoms[key] = FieldAtom(atom_id, "relation", tuple(str(value) for value in key), "Relation",
                               f"{key[2]}({key[0]},{key[1]})")
        span = SourceSpan(0, len(sources[key[0]]), 0, len(sources[key[0]].encode()), sources[key[0]])
        for polarity, confidence, label in (
            (1, item["positive_mass"], "positive"), (-1, item["opposing_mass"], "opposing"),
        ):
            factor_id = bea_digest(("islq-factor/1", item["trace_sha256"], label))
            provenance_id = bea_digest((source_hashes[key[0]], span, factor_id))
            provenance.append(Provenance(provenance_id, f"source-{key[0]}", source_hashes[key[0]],
                                         "factor", factor_id, span))
            factors.append(FieldFactor(
                factor_id, "asserts", (), SignedLiteral(atom_id, polarity), f"source-{key[0]}",
                source_hashes[key[0]], f"group-{key[0]}", 1.0, confidence, 1.0,
                "standard", "global", None, None, provenance_id,
            ))
    for left, middle, right in itertools.permutations(range(len(sources)), 3):
        for first_relation in ("same_meaning", "entails"):
            first = atoms[(left, middle, first_relation)]
            second = atoms[(middle, right, "entails")]
            outcome = atoms[(left, right, "entails")]
            span = SourceSpan(0, len(sources[middle]), 0, len(sources[middle].encode()), sources[middle])
            factor_id = bea_digest(("islq-compose/1", first.atom_id, second.atom_id, outcome.atom_id))
            provenance_id = bea_digest((source_hashes[middle], span, factor_id))
            provenance.append(Provenance(provenance_id, f"source-{middle}", source_hashes[middle],
                                         "factor", factor_id, span))
            factors.append(FieldFactor(
                factor_id, "all_implies", (SignedLiteral(first.atom_id, 1), SignedLiteral(second.atom_id, 1)),
                SignedLiteral(outcome.atom_id, 1), f"source-{middle}", source_hashes[middle],
                f"group-{middle}", 1.0, 1.0, 1.0, "standard", "global", None, None, provenance_id,
            ))
    base_field = FieldGeneration(
        "", None, root.sha256, bea_digest(("islq-lowering/1", case_id)),
        tuple(sorted(atoms.values(), key=lambda item: item.atom_id)),
        tuple(sorted(factors, key=lambda item: item.factor_id)), (),
        tuple(sorted(provenance, key=lambda item: item.provenance_id)),
        tuple((f"group-{index}", (f"source-{index}",)) for index in range(len(sources))),
        tuple(f"source-{index}" for index in range(len(sources))), (), (), (),
    )
    field = replace(base_field, generation_sha256=bea_digest(base_field.payload()))
    request_base = RequestProgram(
        "", case_id, root.tenant_id, root.reality_id, "islq", field.generation_sha256,
        TargetPattern("relation", (str(subject), str(obj), "?answer"), "Relation"), (),
        "global", None, (("alternative_margin", root.alternative_margin),), 64,
    )
    request = replace(request_base, request_sha256=bea_digest(request_base.payload()))
    return field, request


def _execute(case_id, expected, projection, field, request, root):
    from .islq_verify import verify_projection

    projection_certificate = verify_projection(projection)
    if not projection_certificate["verified"]:
        return {"selected": None, "disposition": "quarantine", "correct": False,
                "projection_verified": False, "bea_verified": False, "replay": False}
    certificate = verify_bea(field, request, root, solve(field, request, root))
    renderer = object.__new__(BEARuntime)
    renderer.decoder_transport = None
    bundle = renderer._authorize(field, certificate)
    rendered = renderer._render(bundle)
    replay = verify_bea(field, request, root, solve(field, request, root))
    replay_bundle = renderer._authorize(field, replay)
    replay_rendered = renderer._render(replay_bundle)
    selected = certificate.selected.value if certificate.selected else None
    replay_equal = (certificate.certificate_sha256 == replay.certificate_sha256
                    and bundle.authorization_sha256 == replay_bundle.authorization_sha256
                    and canonical(rendered) == canonical(replay_rendered))
    correct = selected == expected and certificate.verified and replay_equal
    return {
        "selected": selected, "disposition": certificate.disposition, "correct": correct,
        "projection_verified": True, "bea_verified": certificate.verified,
        "replay": replay_equal, "response": rendered.response_text,
        "projection_sha256": projection_certificate["certificate_sha256"],
        "bea_sha256": certificate.certificate_sha256,
        "authorization_sha256": bundle.authorization_sha256,
    }


def qualify(model_path: str | Path, artifact_dir: str | Path):
    started = time.monotonic()
    destination = Path(artifact_dir)
    if destination.exists():
        raise FileExistsError("ISLQ_ARTIFACT_EXISTS")
    destination.mkdir(parents=True)
    repo = Path(__file__).resolve().parents[5]
    runtime_before = _runtime_hashes(repo)
    model = model_manifest(model_path)
    panel = _case_rows()
    panel_hash = digest(("islq-panel/1", panel))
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
            field, request = _lower(item.get("control_id", row["case_id"]), sources, projection,
                                    int(item["subject"]), int(item["object"]), root)
            result = _execute(item.get("control_id", row["case_id"]), item["expected"],
                              projection, field, request, root)
            executions.append({
                "id": item.get("control_id", row["case_id"]), "control": control,
                "category": row["category"], "expected": item["expected"],
                "field_sha256": field.generation_sha256, "request_sha256": request.request_sha256,
                "projection": projection, "result": result,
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
    passed = (case_accuracy, control_accuracy, projection_agreement, bea_agreement,
              replay_agreement, incorrect, runtime_changed) == (1.0, 1.0, 1.0, 1.0, 1.0, 0, False)
    _write(destination / "panel.json", {"schema": "islq-panel/1", "rows": panel})
    _write(destination / "executions.json", tuple(executions))
    _write(destination / "counterexamples.json", tuple(item for item in executions if not item["result"]["correct"]))
    _write(destination / "manifests.json", {
        "model": model["manifest_sha256"], "panel": panel_hash,
        "runtime": digest(runtime_before), "architecture": bytes_digest((repo / "architecture/semantic-ltm.md").read_bytes()),
    })
    base = ISLQResult(
        EXPERIMENT, CLASSIFICATIONS["pass"] if passed else CLASSIFICATIONS["semantic"],
        None if passed else "authorized-answer accuracy", len(cases), len(controls),
        case_accuracy, control_accuracy, projection_agreement, bea_agreement,
        replay_agreement, incorrect, 0, 0, runtime_changed,
        time.monotonic() - started, int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss), "",
    )
    result = replace(base, result_sha256=digest(("islq-result/1", base.payload())))
    _write(destination / "result.json", result)
    return plain(result)
