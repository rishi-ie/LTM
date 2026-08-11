# G2.22 independent-panel import boundary

Place four immutable JSONL files in `benchmarks/import/` before `challenge-build`:

- `blind-public.jsonl` and `blind-gold.jsonl`, exactly 1,000 matched source IDs;
- `public-public.jsonl` and `public-gold.jsonl`, exactly 1,000 matched source IDs.

Public rows contain only source envelopes. Gold rows contain the independently
adjudicated simple-element graph. The authors and annotators must not receive
G2.22 prompts, model artifacts, source code, thresholds or predictions.

`*-public.jsonl` row schema:

```json
{"source_id":"opaque-id","source_hash":"sha256-of-text","tenant_id":"challenge","reality_id":"challenge","scope_key":"global","text":"Original paragraph.","origin":"blind|gap|scifact|proofwriter|folio"}
```

`*-gold.jsonl` has the same `source_id` and `source_hash`, plus deterministic
`clauses` (preferred; legacy `sentence_spans` is accepted), `records`,
`relations`, `disposition`, and `answerable`.
Each record must preserve its exact source substring and offsets. Every
relation must list ordered ports and an exact evidence span. The combined
panels must include at least 1,600 answerable and 400 non-accept cases; the
blind panel itself is the primary evidence panel and must be independently
authored before this compiler is run.

The streaming-document panel is separate and lives under ignored paths:

```text
benchmarks/documents/public/*.txt       # exactly 12 open chapters/manuals
benchmarks/documents/blind/*.txt        # exactly 12 novel-domain manuals
benchmarks/documents/annotations/*.jsonl
```

Each source filename stem is its `source_id`. Across the 24 annotation files,
there must be one complete gold object per source with its byte hash, at least
100 sampled deterministic clauses, records and direct relations. Annotation
is finalized before any compiler prediction is produced.
