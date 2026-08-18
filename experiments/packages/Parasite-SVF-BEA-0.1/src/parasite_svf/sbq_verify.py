"""Independent projection reconstruction for SBQ-1; does not import projection code."""

from __future__ import annotations

import math
import re
from dataclasses import replace

import numpy as np
from parasite_v1.contracts import digest as bea_digest

from .contracts import (
    EphemeralFieldProgram,
    ProjectionCertificate,
    SBQFieldArtifacts,
    SemanticRequest,
    bytes_digest,
    digest,
)
from .head import RELATIONS, FrozenHead

_NUMBER = re.compile(r"\b(\d+)\b")
_OPPOSITES = ((" enabled", " disabled"), (" active", " inactive"), (" open", " closed"),
              (" locked", " unlocked"), (" approved", " rejected"), (" intact", " broken"))


def _exact(left: str, right: str) -> str | None:
    a = " ".join(left.casefold().strip().rstrip(".!?").split())
    b = " ".join(right.casefold().strip().rstrip(".!?").split())
    if a == b:
        return "same_meaning"
    if a.replace(" not ", " ") == b or b.replace(" not ", " ") == a:
        return "contradicts"
    if any(a.replace(x, y) == b or b.replace(x, y) == a for x, y in _OPPOSITES):
        return "contradicts"
    an, bn = _NUMBER.findall(a), _NUMBER.findall(b)
    if len(an) == len(bn) == 1 and int(an[0]) >= int(bn[0]) and any(term in b for term in ("at least", "more than", "one")):
        return "entails"
    return None


def _arrays(artifacts: SBQFieldArtifacts):
    token = np.frombuffer(artifacts.token_vectors, dtype="<f4").reshape(-1, 384)
    sentence = np.frombuffer(artifacts.sentence_vectors, dtype="<f4").reshape(-1, 384)
    g = np.frombuffer(artifacts.token_relations, dtype="<f4")
    a = np.frombuffer(artifacts.attention_cache, dtype="<f4")
    token_by_id = {item.token_anchor_id: token[item.vector_row] for item in artifacts.field.tokens}
    meta = {item.sentence_id: item for item in artifacts.geometry}
    result = {}
    for item in artifacts.field.sentences:
        m = meta[item.sentence_id]; start = m.relation_start; end = start + m.relation_count
        result[item.sentence_id] = (
            np.asarray([token_by_id[key] for key in item.token_anchor_ids], dtype=np.float64),
            sentence[item.vector_row].astype(np.float64),
            g[start:end].reshape(m.token_count, m.token_count).astype(np.float64),
            a[start:end].reshape(m.token_count, m.token_count).astype(np.float64),
        )
    return result


def _feature(left, right, q):
    lh, lv, lg, la = left; rh, rv, rg, ra = right
    combined = lv + rv; combined /= np.linalg.norm(combined)
    cross = lh @ rh.T; bl, br = cross.max(axis=1), cross.max(axis=0)
    def off(value): return value[~np.eye(len(value), dtype=bool)] if len(value) > 1 else value.reshape(-1)
    def entropy(value): return float(np.mean(-np.sum(value * np.log(np.maximum(value, 1e-12)), axis=1)))
    stats = np.asarray((cross.mean(), cross.max(), cross.min(), bl.mean(), br.mean(), min(bl.min(), br.min()),
                        off(lg).mean(), off(rg).mean(), off(lg).std(), off(rg).std(), entropy(la), entropy(ra)))
    return np.concatenate((lv * rv, np.abs(lv-rv), rv-lv, np.asarray(q)*combined, stats))


def _head(blob: bytes, manifest, features):
    d, h, k = manifest.feature_dimension, manifest.hidden_dimension, len(manifest.relations)
    sizes = (d, d, h*d, h, k*h, k); values = np.frombuffer(blob, dtype="<f4").astype(np.float64)
    if len(values) != sum(sizes) or bytes_digest(blob) != manifest.weights_sha256:
        raise ValueError("SBQ_HEAD_WEIGHT_HASH_MISMATCH")
    cursor, rows = 0, []
    for size, shape in zip(sizes, ((d,), (d,), (h,d), (h,), (k,h), (k,)), strict=True):
        rows.append(values[cursor:cursor+size].reshape(shape)); cursor += size
    nw, nb, iw, ib, ow, ob = rows
    mean = features.mean(); variance = ((features-mean)**2).mean()
    value = (features-mean)/math.sqrt(variance+1e-5)*nw+nb
    hidden = value@iw.T+ib
    hidden = .5*hidden*(1+np.tanh(math.sqrt(2/math.pi)*(hidden+.044715*hidden**3)))
    logits = (hidden@ow.T+ob)/manifest.temperature; logits -= logits.max()
    probability = np.exp(logits); return probability/probability.sum()


def verify_projection(
    artifacts: SBQFieldArtifacts,
    request: SemanticRequest,
    head: FrozenHead,
    question_vector: np.ndarray,
    program: EphemeralFieldProgram,
    bea_field,
    bea_request,
) -> ProjectionCertificate:
    failures = []
    if digest(("sbq-request/1", request.payload())) != request.request_sha256:
        failures.append("REQUEST_HASH_MISMATCH")
    if digest(("sbq-program/1", program.payload())) != program.program_sha256:
        failures.append("PROGRAM_HASH_MISMATCH")
    arrays, blob = _arrays(artifacts), head.to_bytes()
    sentence = {item.sentence_id: item for item in artifacts.field.sentences}
    rebuilt = []
    for item in program.projected:
        left, right = sentence[item.subject_sentence_id], sentence[item.object_sentence_id]
        probability = _head(blob, head.manifest, _feature(arrays[left.sentence_id], arrays[right.sentence_id], question_vector))
        exact = _exact(left.text, right.text)
        if exact is not None:
            probability = np.zeros(4); probability[RELATIONS.index(exact)] = 1.0
        selected = RELATIONS[int(np.argmax(probability))]
        accepted = exact is not None or float(probability.max()) >= head.manifest.threshold
        rebuilt.append((left.sentence_id, right.sentence_id, selected,
                        tuple(float(value) for value in probability), accepted, exact))
        recorded = (item.subject_sentence_id, item.object_sentence_id, item.relation,
                    tuple(value for _key, value in item.probabilities), item.accepted, item.exact_override)
        if any(a != b for a, b in zip(rebuilt[-1][:3], recorded[:3])) or rebuilt[-1][4:] != recorded[4:] or not np.allclose(rebuilt[-1][3], recorded[3], atol=1e-10):
            failures.append("PROJECTION_REPLAY_MISMATCH")
            break
    pair_count = len(artifacts.field.sentences)*(len(artifacts.field.sentences)-1)
    if program.evaluated_pair_count != pair_count or len(program.projected)+len(program.exclusions) != pair_count:
        failures.append("PAIR_COVERAGE_MISMATCH")
    if bea_digest(bea_field.payload()) != bea_field.generation_sha256 or bea_field.generation_sha256 != program.bea_field_sha256:
        failures.append("LOWERED_FIELD_MISMATCH")
    if bea_digest(bea_request.payload()) != bea_request.request_sha256 or bea_request.request_sha256 != program.bea_request_sha256:
        failures.append("LOWERED_REQUEST_MISMATCH")
    base = ProjectionCertificate(
        "", program.program_sha256, pair_count, digest(rebuilt),
        digest((bea_field.generation_sha256, bea_request.request_sha256)), not failures,
        tuple(sorted(set(failures))),
    )
    return replace(base, certificate_sha256=digest(("sbq-projection-certificate/1", base.payload())))
