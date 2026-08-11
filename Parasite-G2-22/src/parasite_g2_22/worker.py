from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import sys
import time
from dataclasses import asdict, replace
from pathlib import Path

from .backend import MLXBackend, ScriptedBackend, json_payload
from .compiler import clause_occurrences, compile_document, compile_paragraph
from .contracts import ParagraphRequest, SourceEnvelope
from .field import MumbraneField
from .prompts import document_records_prompt, document_relations_prompt


def _plain(value):
    if hasattr(value, "__dataclass_fields__"):
        return _plain(asdict(value))
    if isinstance(value, tuple):
        return [_plain(item) for item in value]
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    return value


class _NullBackend:
    def complete(self, stage: str, prompt: str) -> str:
        del prompt
        return json.dumps({"records": [], "relations": [], "unresolved_mentions": []} if stage != "request" else {"question_clause_ids": [], "request_assumption_clause_ids": [], "explicit_scope_and_time": {}, "route_terms": [], "policy_source": None})

    def count_tokens(self, text: str) -> int:
        return len(text.split())


class _ControlBackend:
    def __init__(self, backend, control: str):
        self.backend = backend
        self.control = control

    def count_tokens(self, text: str) -> int:
        return self.backend.count_tokens(text)

    def complete(self, stage: str, prompt: str) -> str:
        value = json_payload(self.backend.complete(stage, prompt))
        if not isinstance(value, dict):
            return json.dumps({})
        if stage == "document-records":
            if self.control == "record-removed":
                value["records"] = []
            for row in value.get("records", []):
                if self.control == "context-removed":
                    row.update({"polarity": "positive", "modality": "asserted", "quoted": False, "speaker_clause_id": None, "condition_clause_ids": [], "time_clause_ids": []})
                elif self.control == "negation-removed":
                    row["polarity"] = "positive"
        if stage == "document-relations":
            if self.control == "relation-removed":
                value["relations"] = []
            elif self.control == "endpoint-reversed":
                for row in value.get("relations", []):
                    row["left_clause_id"], row["right_clause_id"] = row.get("right_clause_id"), row.get("left_clause_id")
        return json.dumps(value)


def run(public: Path, output: Path, model_path: Path, *, monolithic: bool = False, verify: bool = True, swap: bool = False, field_root: Path | None = None, control: str | None = None) -> dict:
    started = time.perf_counter()
    backend = _NullBackend() if control == "model-removed" else MLXBackend(model_path)
    if control and control != "model-removed":
        backend = _ControlBackend(backend, control)
    inputs = [json.loads(line) for line in public.read_text().splitlines() if line.strip()]
    results = []
    texts = [row["text"] for row in inputs]
    swapped_proposals: list[tuple[str, str]] = []
    if swap and not monolithic:
        for row in inputs:
            source = SourceEnvelope(row["source_id"], row.get("tenant_id", "tenant-a"), row.get("reality_id", "reality-a"), row["text"].encode(), row["source_hash"], scope_key=row.get("scope_key", "global"))
            clauses = clause_occurrences(source)
            public_clauses = [{"clause_id": item.clause_id, "text": item.exact_text} for item in clauses]
            record_output = backend.complete("document-records", document_records_prompt(public_clauses))
            payload = json_payload(record_output)
            records = payload.get("records", []) if isinstance(payload, dict) else []
            relation_output = backend.complete("document-relations", document_relations_prompt(public_clauses, records))
            swapped_proposals.append((record_output, relation_output))
    for index, row in enumerate(inputs):
        field = MumbraneField(field_root / row["source_id"]) if field_root else None
        request = ParagraphRequest(row.get("tenant_id", "tenant-a"), row.get("reality_id", "reality-a"), row["source_id"], row["source_hash"], row["text"], row.get("scope_key", "global"))
        if monolithic:
            swapped = texts[(index + 1) % len(texts)] if swap and texts else None
            compiled = compile_paragraph(request, backend, monolithic=True, verify=verify, swapped_text=swapped)
            envelope = None
        else:
            envelope = SourceEnvelope(
                row["source_id"], row.get("tenant_id", "tenant-a"), row.get("reality_id", "reality-a"),
                row["text"].encode(), row["source_hash"], scope_key=row.get("scope_key", "global"),
            )
            active_backend = backend
            if swap and swapped_proposals:
                record_output, relation_output = swapped_proposals[(index + 1) % len(swapped_proposals)]
                active_backend = ScriptedBackend({"document-records": [record_output], "document-relations": [relation_output]})
            compiled = compile_document(envelope, active_backend, verify=verify)
        # The authoritative track must prove that every accepted transaction can
        # traverse the real G1 → Mumbrane → FieldIR representation path.  A
        # representation failure downgrades the whole paragraph; it never emits
        # a partial write.
        if field is not None and compiled.disposition == "accept":
            try:
                if envelope is None:
                    field.commit(request, compiled)
                else:
                    field.commit_document(envelope, compiled)
            except (TypeError, ValueError):
                compiled = replace(compiled, disposition="quarantine", failures=tuple(sorted(set(compiled.failures + ("FIELD_REPRESENTATION_REJECTED",)))), transaction_hash="")
        boundaries = getattr(compiled, "sentence_spans", None)
        clauses = getattr(compiled, "clauses", None)
        results.append({"source_id": compiled.source_id, "source_hash": compiled.source_hash,
                        **({"sentence_spans": boundaries} if boundaries is not None else {"clauses": _plain(clauses)}),
                        "records": _plain(compiled.records),
                        "relations": _plain(compiled.relations), "unresolved_mentions": compiled.unresolved_mentions,
                        "disposition": compiled.disposition, "failures": compiled.failures,
                        "transaction_hash": compiled.transaction_hash, "model_calls": compiled.model_calls,
                        "trace": _plain(compiled.trace),
                        "verifier_decisions": _plain(getattr(compiled, "verifier_decisions", ()))})
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text("\n".join(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in results) + ("\n" if results else ""))
    temporary.replace(output)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peak_bytes = int(peak if sys.platform == "darwin" else peak * 1024)
    return {"cases": len(results), "model_calls": sum(row["model_calls"] for row in results), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(), "pid": os.getpid(), "wall_seconds": time.perf_counter() - started, "peak_rss_bytes": peak_bytes}


def _deny_gold(event: str, args: tuple) -> None:
    if event == "open" and args:
        path = str(args[0])
        if "evaluator-gold" in path or path.endswith("-gold.jsonl"):
            raise PermissionError("G222_RUNTIME_GOLD_ACCESS_DENIED")


def main() -> None:
    sys.addaudithook(_deny_gold)
    parser = argparse.ArgumentParser()
    parser.add_argument("public", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--monolithic", action="store_true")
    parser.add_argument("--no-verifier", action="store_true")
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--field", type=Path)
    parser.add_argument("--control", choices=("model-removed", "record-removed", "context-removed", "relation-removed", "endpoint-reversed", "negation-removed"))
    args = parser.parse_args()
    print(json.dumps(run(args.public, args.output, args.model, monolithic=args.monolithic, verify=not args.no_verifier, swap=args.swap, field_root=args.field, control=args.control), sort_keys=True))


if __name__ == "__main__":
    main()
