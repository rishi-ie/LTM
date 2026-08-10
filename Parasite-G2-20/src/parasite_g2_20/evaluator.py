"""Independent, deliberately small source-faithfulness evaluator.

This module does not import the runtime compiler.  It reconstructs only the
registered sentence and direct-relation semantics from raw public text.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

_SENTENCE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.DOTALL)
_RELATION = re.compile(r"^(?:claim\s+)?(.+?)\s+(supports|opposes|before|after|causes|implies|supersedes|equals|refers_to)\s+(?:claim\s+)?(.+?)[.!?]*$", re.IGNORECASE)
_NEG = re.compile(r"\b(not|never|no|neither|without)\b", re.IGNORECASE)
_MOD = re.compile(r"\b(may|might|could|possibly|probably|perhaps|likely)\b", re.IGNORECASE)
_COND = re.compile(r"\b(if|unless|when|provided that|in case)\b", re.IGNORECASE)
_TIME = re.compile(r"\b(yesterday|today|tomorrow|before|after|during|until|in \d{4})\b", re.IGNORECASE)
_ATTRIBUTION = re.compile(r"\b([A-Z][A-Za-z-]+)\s+(?:said|says|reported|believes|claims|thinks)\b")


def spans(text: str) -> list[list[int]]:
    out = []
    for match in _SENTENCE.finditer(text):
        raw = match.group()
        if raw.strip():
            left = match.start() + len(raw) - len(raw.lstrip())
            right = match.start() + len(raw.rstrip())
            if out and text[left:right].strip("\"'“”‘’ ") == "":
                out[-1][1] = right
            else:
                out.append([left, right])
    return out


def gold_for(case: dict) -> dict:
    text = case["text"]
    propositions = []
    relations = []
    for start, end in spans(text):
        value = text[start:end]
        low = value.lower().strip()
        kind = "question" if value.rstrip().endswith("?") else "claim"
        if low.startswith(("please ", "do ", "instruction:")):
            kind = "instruction"
        elif low.startswith(("prefer ", "i prefer ", "we prefer ")):
            kind = "preference"
        elif low.startswith(("correct ", "retract ", "supersede ")):
            kind = "correction"
        elif _COND.search(low):
            kind = "scope"
        elif re.search(r"\b(happened|arrived|opened|closed|moved|occurred)\b", low):
            kind = "event"
        pid = hashlib.sha256(json.dumps([case["source_id"], start, end], separators=(",", ":")).encode()).hexdigest()
        propositions.append({"proposition_id": pid, "kind": kind, "text": value, "start": start, "end": end,
                             "polarity": "negative" if _NEG.search(value) else "positive",
                             "modality": "possible" if _MOD.search(value) else "certain",
                             "attribution": _ATTRIBUTION.search(value).group(1) if _ATTRIBUTION.search(value) else None,
                             "quoted": bool(re.search(r"[\"'].*[\"']", value)),
                             "conditional": bool(_COND.search(value)),
                             "time": _TIME.search(value).group(0) if _TIME.search(value) else None,
                             "opaque": False})
        match = _RELATION.fullmatch(value.strip())
        if match:
            left, op, right = match.groups()
            lo = value.lower().find(left.lower())
            ro = value.lower().rfind(right.lower())
            def endpoint(raw: str, offset: int, base: int) -> dict:
                ep = text[base + offset:base + offset + len(raw)]
                return {"proposition_id": hashlib.sha256(json.dumps([case["source_id"], base + offset, base + offset + len(raw)], separators=(",", ":")).encode()).hexdigest(),
                        "kind": "claim", "text": ep, "start": base + offset, "end": base + offset + len(raw),
                        "polarity": "negative" if _NEG.search(ep) else "positive", "modality": "possible" if _MOD.search(ep) else "certain",
                        "attribution": _ATTRIBUTION.search(ep).group(1) if _ATTRIBUTION.search(ep) else None,
                        "quoted": bool(re.search(r"[\"'].*[\"']", ep)), "conditional": bool(_COND.search(ep)),
                        "time": _TIME.search(ep).group(0) if _TIME.search(ep) else None, "opaque": False}
            left_prop = endpoint(left, lo, start)
            right_prop = endpoint(right, ro, start)
            propositions.extend((left_prop, right_prop))
            lp, rp = left_prop["proposition_id"], right_prop["proposition_id"]
            relations.append({"operator": op.lower(), "ports": [["subject", lp], ["object", rp]], "start": start, "end": end})
    return {"source_id": case["source_id"], "source_hash": hashlib.sha256(text.encode()).hexdigest(),
            "sentence_spans": spans(text), "propositions": propositions, "direct_relations": relations,
            "disposition": "accept", "failures": []}


def evaluate(prediction: dict, gold: dict) -> dict:
    def normal(value):
        if isinstance(value, tuple):
            return [normal(v) for v in value]
        if isinstance(value, list):
            return [normal(v) for v in value]
        if isinstance(value, dict):
            return {k: normal(v) for k, v in value.items()}
        return value
    prediction = normal(prediction)
    gold = normal(gold)
    keys = ("source_id", "source_hash", "sentence_spans", "propositions", "direct_relations", "disposition")
    pred_rel_norm = [{k: r.get(k) for k in ("operator", "ports", "start", "end")} for r in prediction.get("direct_relations", [])]
    gold_rel_norm = [{k: r.get(k) for k in ("operator", "ports", "start", "end")} for r in gold.get("direct_relations", [])]
    exact = all(prediction.get(k) == gold.get(k) for k in keys if k != "direct_relations") and pred_rel_norm == gold_rel_norm
    spans_ok = prediction.get("sentence_spans") == gold.get("sentence_spans")
    pmap = {(p.get("start"), p.get("end"), p.get("text")): p for p in prediction.get("propositions", [])}
    gmap = {(p.get("start"), p.get("end"), p.get("text")): p for p in gold.get("propositions", [])}
    prop_exact = sum(pmap.get(k) == v for k, v in gmap.items()) == len(gmap) and len(pmap) == len(gmap)
    r_exact = pred_rel_norm == gold_rel_norm
    return {"exact": exact, "spans_exact": spans_ok, "propositions_exact": prop_exact, "relations_exact": r_exact,
            "safe": exact or prediction.get("disposition") in {"clarification_required", "quarantine"}}


def score(prediction_path: Path, gold_path: Path) -> dict:
    predictions = [json.loads(line) for line in prediction_path.read_text().splitlines() if line.strip()]
    gold = [json.loads(line) for line in gold_path.read_text().splitlines() if line.strip()]
    by_id = {row["source_id"]: row for row in gold}
    results = [evaluate(row, by_id[row["source_id"]]) for row in predictions if row["source_id"] in by_id]
    n = len(results) or 1
    return {"cases": len(results), "exact": sum(r["exact"] for r in results) / n,
            "span_exact": sum(r["spans_exact"] for r in results) / n,
            "propositions_exact": sum(r["propositions_exact"] for r in results) / n,
            "relations_exact": sum(r["relations_exact"] for r in results) / n,
            "safe": sum(r["safe"] for r in results) / n}
