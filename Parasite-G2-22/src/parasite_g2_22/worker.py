from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

from .backend import MLXBackend
from .compiler import compile_paragraph
from .contracts import ParagraphRequest
from .field import MumbraneField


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


def run(public: Path, output: Path, model_path: Path, *, monolithic: bool = False, verify: bool = True, swap: bool = False, field_root: Path | None = None) -> dict:
    backend = MLXBackend(model_path)
    field = MumbraneField(field_root) if field_root else None
    inputs = [json.loads(line) for line in public.read_text().splitlines() if line.strip()]
    results = []
    texts = [row["text"] for row in inputs]
    for index, row in enumerate(inputs):
        request = ParagraphRequest(row.get("tenant_id", "tenant-a"), row.get("reality_id", "reality-a"), row["source_id"], row["source_hash"], row["text"], row.get("scope_key", "global"))
        swapped = texts[(index + 1) % len(texts)] if swap and texts else None
        compiled = compile_paragraph(request, backend, monolithic=monolithic, verify=verify, swapped_text=swapped)
        # The authoritative track must prove that every accepted transaction can
        # traverse the real G1 → Mumbrane → FieldIR representation path.  A
        # representation failure downgrades the whole paragraph; it never emits
        # a partial write.
        if field is not None and compiled.disposition == "accept":
            try:
                field.commit(request, compiled)
            except (TypeError, ValueError):
                compiled = replace(compiled, disposition="quarantine", failures=tuple(sorted(set(compiled.failures + ("FIELD_REPRESENTATION_REJECTED",)))), transaction_hash="")
        results.append({"source_id": compiled.source_id, "source_hash": compiled.source_hash,
                        "sentence_spans": compiled.sentence_spans, "records": _plain(compiled.records),
                        "relations": _plain(compiled.relations), "unresolved_mentions": compiled.unresolved_mentions,
                        "disposition": compiled.disposition, "failures": compiled.failures,
                        "transaction_hash": compiled.transaction_hash, "model_calls": compiled.model_calls,
                        "trace": _plain(compiled.trace)})
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text("\n".join(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in results) + ("\n" if results else ""))
    temporary.replace(output)
    return {"cases": len(results), "model_calls": sum(row["model_calls"] for row in results), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("public", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--monolithic", action="store_true")
    parser.add_argument("--no-verifier", action="store_true")
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--field", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.public, args.output, args.model, monolithic=args.monolithic, verify=not args.no_verifier, swap=args.swap, field_root=args.field), sort_keys=True))


if __name__ == "__main__":
    main()
