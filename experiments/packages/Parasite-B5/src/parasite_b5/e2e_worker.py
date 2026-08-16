"""Raw-book B5 lane. Gold labels and expected target IDs are never loaded here."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import asdict
from pathlib import Path

from .contracts import BookFactor, BookField, BookMumbrane, BookQuestion, digest
from .core import route, solve


def _terms(text: str) -> set[str]:
    import re

    stop = {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "what", "which", "with"}
    return {value.casefold() for value in re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]+", text) if value.casefold() not in stop}


def _field_from_compilations(compilations) -> BookField:
    mumbranes: dict[str, BookMumbrane] = {}
    factors: dict[str, BookFactor] = {}
    positive: set[str] = set()
    negative: set[str] = set()
    for compilation in compilations:
        for row in compilation.records:
            mumbranes[row.record_id] = BookMumbrane(row.record_id, compilation.source_id, row.text, row.kind, compilation.source_id)
            (negative if row.polarity == "negative" else positive).add(row.record_id)
        for relation in compilation.relations:
            ports = tuple(relation.ports)
            by_role: dict[str, list[str]] = {}
            for role, member in ports:
                by_role.setdefault(role, []).append(member)
            outcomes: list[tuple[tuple[str, ...], str, int]] = []
            if relation.operator in {"supports", "implies"}:
                outcomes.append(((ports[0][1],), ports[-1][1], 1))
            elif relation.operator == "requires":
                outcomes.append(((by_role.get("prerequisite", [ports[-1][1]])[0],), by_role.get("dependent", [ports[0][1]])[0], 1))
            elif relation.operator in {"opposes", "excludes"}:
                outcomes.append(((ports[0][1],), ports[-1][1], -1))
            elif relation.operator == "equals":
                outcomes.extend((((ports[0][1],), ports[-1][1], 1), ((ports[-1][1],), ports[0][1], 1)))
            elif relation.operator == "conjoins":
                premises = tuple(value for role, value in ports if role == "premise")
                conclusion = next((value for role, value in ports if role == "conclusion"), None)
                if premises and conclusion:
                    outcomes.append((premises, conclusion, 1))
            for offset, (premises, outcome, polarity) in enumerate(outcomes):
                if set(premises) <= mumbranes.keys() and outcome in mumbranes:
                    factor_id = relation.relation_id if len(outcomes) == 1 else f"{relation.relation_id}-{offset}"
                    factors[factor_id] = BookFactor(factor_id, compilation.source_id, premises, outcome, polarity)
    ordered_mumbranes = tuple(sorted(mumbranes.values(), key=lambda row: row.mumbrane_id))
    ordered_factors = tuple(sorted(factors.values(), key=lambda row: row.factor_id))
    field_hash = digest([ordered_mumbranes, ordered_factors, sorted(positive), sorted(negative), "b5", "textbook"])
    return BookField(ordered_mumbranes, ordered_factors, tuple(sorted(positive)), tuple(sorted(negative)), field_hash)


def _target(field: BookField, route_terms: tuple[str, ...]) -> str | None:
    wanted = {value.casefold() for value in route_terms}
    ranked = []
    for row in field.mumbranes:
        overlap = len(wanted & _terms(row.text))
        if overlap:
            ranked.append((overlap, row.mumbrane_id))
    if not ranked:
        return None
    ranked.sort(reverse=True)
    if len(ranked) > 1 and ranked[0][0] == ranked[1][0]:
        return None
    return ranked[0][1]


def run(corpus_path: Path, output: Path, field_output: Path, model: Path, profile: str) -> dict:
    # Lazy import keeps B5-CORE independent from the compiler implementation.
    from parasite_g2_22.backend import MLXBackend
    from parasite_g2_22.compiler import compile_document, compile_request
    from parasite_g2_22.contracts import SourceEnvelope
    from parasite_g2_22.field import MumbraneField

    corpus = json.loads(corpus_path.read_text())
    backend = MLXBackend(model)
    compilations = []
    persistent = MumbraneField(field_output.parent / "persistent-field")
    for document in corpus["documents"]:
        exact = document["text"].encode("utf-8")
        envelope = SourceEnvelope(
            str(document["source_id"]), str(document["tenant_id"]), str(document["reality_id"]),
            exact, str(document.get("source_hash") or hashlib.sha256(exact).hexdigest()),
            session_id=document.get("session_id"), scope_key=str(document.get("scope_key", "global")),
            valid_from=document.get("valid_from"), valid_to=document.get("valid_to"),
            authority_category=str(document.get("authority_category", "supplied")),
        )
        compiled = compile_document(envelope, backend, model_profile=profile)
        if compiled.disposition != "accept":
            raise RuntimeError(f"B5_E2E_DOCUMENT_REJECTED:{envelope.source_id}")
        persistent.commit_document(envelope, compiled)
        compilations.append(compiled)
    field = _field_from_compilations(compilations)
    if len(field.mumbranes) + len(field.factors) < 10_000:
        raise RuntimeError("B5_E2E_FIELD_TOO_SMALL")
    field_output.parent.mkdir(parents=True, exist_ok=True)
    field_output.write_text(json.dumps(asdict(field), sort_keys=True))

    rows = []
    for public in corpus["questions"]:
        compiled_request = compile_request(str(public["text"]), backend, source_id=str(public["question_id"]))
        target_id = _target(field, compiled_request.route_terms) if compiled_request.disposition == "accept" else None
        if target_id is None:
            routed = full = {"disposition": "unknown"}
            frontier = {"complete": True, "certificate_hash": digest([field.field_hash, public["question_id"], "unresolved"])}
        else:
            question = BookQuestion(str(public["question_id"]), target_id, str(public["category"]), "hidden", int(public["expected_depth"]), str(public.get("tenant_id", "b5")), str(public.get("reality_id", "textbook")))
            selected = route(field, question)
            routed_result = solve(field, question, frontier=selected)
            full_result = solve(field, question)
            routed, full, frontier = asdict(routed_result), asdict(full_result), asdict(selected)
        rows.append({
            "question_id": str(public["question_id"]), "predicted_target_id": target_id,
            "request": asdict(compiled_request), "routed": routed, "full": full,
            "frontier": frontier, "field_hash": field.field_hash,
        })
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text("\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n")
    temporary.replace(output)
    return {"documents": len(compilations), "questions": len(rows), "field_mumbranes": len(field.mumbranes) + len(field.factors), "field_hash": field.field_hash, "pid": os.getpid()}


def _deny_gold(event: str, args: tuple) -> None:
    if event == "open" and args:
        path = str(args[0])
        if "evaluator-gold" in path or path.endswith("-gold.jsonl"):
            raise PermissionError("B5_RUNTIME_GOLD_ACCESS_DENIED")


def main() -> None:
    sys.addaudithook(_deny_gold)
    parser = argparse.ArgumentParser()
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("field_output", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--profile", choices=("4b", "8b"), required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.corpus, args.output, args.field_output, args.model, args.profile), sort_keys=True))


if __name__ == "__main__":
    main()
