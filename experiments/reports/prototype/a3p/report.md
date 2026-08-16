# A3P — Semantic policy-compiler compatibility report

**Classification: `A3P-A — SEMANTIC POLICY COMPATIBILITY PASS`**

Authoritative workspace: `experiments/packages/Parasite-A3/var/a3p-r1` (ignored local evidence).

## Measured result

| Metric | Result |
| --- | ---: |
| Frozen L9 public cases | 80 |
| Policy retrieval recall@10 | 1.00 |
| Exact policy-adapter agreement | 1.00 |
| Full optimized-state agreement | 1.00 |
| Embedding-only authorized policy effects | 0 |
| Persistent policy-overlay writes | 0 |
| Query-induced field mutations | 0 |
| Wrong-tenant/reality influence | 0 |
| Historical artifact changes | 0 |
| Runtime evaluator-gold reads | 0 |
| Network calls after model check | 0 |

The semantic compiler stored exact controlled policy text with a pinned
MiniLM coordinate, retrieved that source under the request boundary, and sent
the retrieved text—not its embedding—through the frozen L9 policy compiler.
The resulting request-local overlay matched the historical compiled policy,
and all 80 runtime outputs matched a fresh unmodified L9 reference run at the
complete recorded-state boundary.

This supports semantic addressing as a replacement for locating the tested
policy sources while retaining the exact adapter as policy authority. It does
not support embeddings as instructions, arbitrary natural-language policies,
or persistent mutation of factual Mumbranes. Retrieval queries in this locked
panel used the exact controlled policy text; paraphrase robustness was not
independently measured.

The compiler-supported minimum-source, quorum, required-scope, and expiry
opcodes remain `EXTENSION` evidence only and are not promoted by this result.
No mother-architecture or architecture-lock change is authorized by A3P.
