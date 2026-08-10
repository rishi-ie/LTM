from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .attention import SharedAttention
from .compiler import compile_paragraph
from .contracts import ParagraphRequest
from .head import ProposalHead


def run(public: Path, output: Path, model_root: Path, *, shuffled: bool = False, verifier: bool = True, head_path: Path | None = None) -> dict:
    attention = SharedAttention(model_root)
    proposal_head = ProposalHead.load(head_path)
    inputs = [json.loads(raw) for raw in public.read_text().splitlines() if raw.strip()]
    states = attention.encode_batch([(row["source_id"], row["text"]) for row in inputs])
    rows = []
    for row, encoded_state in zip(inputs, states):
        request = ParagraphRequest(row.get("tenant_id", "tenant-a"), row.get("reality_id", "reality-a"), row["source_id"], row["source_hash"], row["text"], row.get("scope_key", "global"))
        result = compile_paragraph(request, attention=attention, shuffled_states=shuffled, verifier=verifier, proposal_head=proposal_head, precomputed_state=encoded_state)
        rows.append({"source_id": result.source_id, "source_hash": result.source_hash,
                     "exact_text": result.exact_text, "sentence_spans": result.sentence_spans,
                     "propositions": [p.__dict__ if hasattr(p, "__dict__") else {k: getattr(p, k) for k in p.__slots__} for p in result.propositions],
                     "direct_relations": [r.__dict__ if hasattr(r, "__dict__") else {k: getattr(r, k) for k in r.__slots__} for r in result.direct_relations],
                     "unresolved_mentions": result.unresolved_mentions, "disposition": result.disposition,
                     "failures": result.failures, "transaction_hash": result.transaction_hash,
                     "encoder_forwards": result.encoder_forwards, "hidden_state_hash": result.hidden_state_hash,
                     "trace": [t.__dict__ if hasattr(t, "__dict__") else {k: getattr(t, k) for k in t.__slots__} for t in result.trace]})
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")
    tmp.write_text("\n".join(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rows) + ("\n" if rows else ""))
    tmp.replace(output)
    return {"cases": len(rows), "encoder_forwards": sum(r["encoder_forwards"] for r in rows), "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("public", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-root", type=Path, default=Path("."))
    parser.add_argument("--shuffled", action="store_true")
    parser.add_argument("--no-verifier", action="store_true")
    parser.add_argument("--head", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.public, args.output, args.model_root, shuffled=args.shuffled, verifier=not args.no_verifier, head_path=args.head), sort_keys=True))


if __name__ == "__main__":
    main()
