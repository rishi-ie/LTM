"""Request-local source retrieval and fail-closed topology construction."""
from __future__ import annotations

import hashlib, math, re
from collections import Counter

from parasite_v051.contracts import Atom, Clamp, Factor, Field, Query
from parasite_v051.energy import optimize

from .contracts import RequestTopologyOverlay
from .writer import OPERATORS, digest

TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(x.casefold() for x in TOKEN.findall(text))


def retrieve(question: str, occurrences: tuple[dict, ...], limit: int = 128) -> tuple[dict, ...]:
    query = Counter(_tokens(question)); total = len(occurrences)
    frequency = Counter(token for row in occurrences for token in set(_tokens(row["text"])))
    ranked = []
    for row in occurrences:
        words = Counter(_tokens(row["text"])); score = 0.0
        for token, qf in query.items():
            if token in words:
                inverse = math.log(1 + (total - frequency[token] + .5) / (frequency[token] + .5))
                score += qf * inverse * words[token] / (words[token] + .5)
        ranked.append((score, row["occurrence_id"], row))
    return tuple(x[2] for x in sorted(ranked, key=lambda x: (-x[0], x[1]))[:limit] if x[0] > 0)


def validate_overlay(question: str, generation_hash: str, selected: tuple[dict, ...], proposal: dict,
                     critic: dict, policy: tuple[tuple[str, str], ...] = ()) -> tuple[RequestTopologyOverlay | None, str]:
    if proposal != critic:
        return None, "TOPOLOGY_REJECTED"
    allowed_text = {row["text"] for row in selected}; atoms = []; clamps = []; key_to_id = {}
    if not isinstance(proposal.get("atoms"), list) or not isinstance(proposal.get("factors"), list):
        return None, "TOPOLOGY_REJECTED"
    for row in proposal["atoms"]:
        key, predicate, evidence = str(row.get("key", "")), str(row.get("predicate", "")), str(row.get("evidence", ""))
        polarity = int(row.get("polarity", 0))
        clamped = bool(row.get("clamped", True))
        if not key or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", predicate) or polarity not in {-1, 1} or (clamped and evidence not in allowed_text) or (not clamped and evidence and evidence not in allowed_text):
            return None, "TOPOLOGY_REJECTED"
        atom_id = digest((generation_hash, question, key)); key_to_id[key] = atom_id
        atoms.append(Atom(atom_id, predicate, tuple(map(str, row.get("arguments", ())))))
        if clamped:
            clamps.append(Clamp(atom_id, polarity, str(row.get("source_class", "primary"))))
    target_key = str(proposal.get("query_target", ""))
    if target_key not in key_to_id:
        return None, "QUERY_BINDING_FAILURE"
    factors = []
    for row in proposal["factors"]:
        operator = str(row.get("operator", "")); inputs = tuple(map(str, row.get("inputs", ()))); outcome = str(row.get("outcome", "")); evidence = tuple(map(str, row.get("evidence", ())))
        if operator not in OPERATORS or not inputs or any(x not in key_to_id for x in inputs + (outcome,)) or any(x not in allowed_text for x in evidence):
            return None, "TOPOLOGY_REJECTED"
        factors.append(Factor(digest((question, operator, inputs, outcome)), "if_any_then" if operator == "if_any_then" else "if_all_then", tuple((key_to_id[x], 1) for x in inputs), (key_to_id[outcome], int(row.get("polarity", 1)))))
    request_hash = hashlib.sha256(question.encode()).hexdigest(); evidence_hash = digest(tuple((x["occurrence_id"], x["text"]) for x in selected))
    overlay = RequestTopologyOverlay(request_hash, generation_hash, tuple(x["occurrence_id"] for x in selected), tuple(atoms), tuple(clamps), tuple(factors), policy, evidence_hash, digest((request_hash, generation_hash, tuple(key_to_id), tuple(f.factor_id for f in factors), policy, evidence_hash)))
    return overlay, "ANSWER_AUTHORIZED"


def execute(overlay: RequestTopologyOverlay, proposal: dict):
    keys = [str(row["key"]) for row in proposal["atoms"]]; target = overlay.atoms[keys.index(str(proposal["query_target"]))].atom_id
    return optimize(Field(overlay.atoms, overlay.factors, overlay.clamps), Query(overlay.request_hash, target, int(proposal.get("query_polarity", 1)), policy=overlay.policy))
