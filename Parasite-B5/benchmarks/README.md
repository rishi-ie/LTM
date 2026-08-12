# B5 protected imports

`benchmarks/import/` is ignored. An authoritative run requires:

- `opaque-book.json`: independently authored exact Mumbranes, factors and clamps;
- `opaque-questions.jsonl`: 1,200 questions in the frozen category counts;
- `raw-corpus.json`: runtime-visible raw source documents and questions, with no
  answers or target Mumbrane IDs;
- `e2e-field-gold.json`: evaluator-only exact field for semantic comparison;
- `e2e-gold.jsonl`: evaluator-only target IDs and answers for all 1,200 raw
  questions;
- `adjudication-manifest.json` with source hashes and capability separation.

Runtime-visible files must omit expected answers and evaluator certificates.
`opaque-book.json` contains `tenant_id`, `reality_id`, a field hash, at least
10,000 combined Mumbranes/factors, and exact clamps. `opaque-questions.jsonl`
must use the frozen 300/300/240/120/120/120 category counts.
