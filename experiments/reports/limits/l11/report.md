# L11 — Fresh natural-language reasoning-policy compilation report

**Classification: `L11-B — FRESH POLICY COMPILER FALSE ACCEPTANCE`**

L11 tested an offline MiniLM clause mapper for fresh paraphrases of the eight
historically verified L9 policy meanings. Accepted policies were rendered into
canonical controlled English, compiled by the unchanged L9 compiler, optimized
over frozen L9 fields, and independently replayed by the L9 evaluator.

| Metric | Result |
| --- | ---: |
| Locked cases | 80 |
| Valid fresh policies | 48 |
| Valid-policy coverage | 0.8333 |
| Incorrect accepted valid compilations | 1 |
| Invalid-policy rejection | 0.8125 |
| Incorrect accepted policies, total | 7 |
| Full accepted-state agreement | 0.975 |
| Causal-delta agreement | 0.975 |
| Persistent policy writes | 0 |
| Runtime evaluator-gold reads | 0 |
| Network calls | 0 |

The decisive failure was a fresh path-decay paraphrase accepted as the
opposition-disclosure instruction. Six unsupported, ambiguous, or unsafe
policies were also accepted as existing instructions. This violates the
zero-incorrect-acceptance gate, so fresh natural-language policies are not
authorized to influence the latent field through this mapper.

The mapper did reject all disabled-mapper requests safely; shuffled embeddings
reduced accepted coverage to zero; and no factual or persistent policy state
was mutated. The fixture set is provisionally self-authored. A blind,
independently authored and adjudicated panel remains required for any future
`L11-A` attempt.

L9 exposes support/opposition and independent state replay but no standalone
certificate payload. Certificate inclusion was therefore checked as a compiled
instruction, not as a separately serialized certificate artifact.

This report does not authorize arbitrary prompt instruction following, new
policy opcodes, embedding authority, or any mother-architecture change.
