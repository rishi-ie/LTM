# G2.17 — Measured Report

- **Status:** `FAILED`
- **Classification:** `G2.17-S — SAFE BUT LOW COVERAGE`
- **Local evidence:** `experiments/packages/Parasite-G2-17/var/g2-17-r3`
- **Source report SHA-256:** `4c0906c5606f9e5fdfffefa3812539a4e668cc137b16b9c34d910505b35fe9a3`
- **Verification SHA-256:** `011dd63533293193db462adf25ff500ed1dfe4d6009888369c8fa54431ddea67`

The generated 4,000-case panel reached `1.00` graph exactness in the verified
tracks. On the fresh 800-case challenge, however, graph exactness was `0.25`,
answerable coverage was `0.0`, and safe-case rate was `0.25`. The compiler
accepted no incorrect transactions.

The run recorded a shared hidden state, one model forward, deterministic replay,
G1/Mumbrane/FieldIR agreement, separate runtime/evaluator processes, zero
runtime-gold reads, zero partial commits, and zero evaluation network calls.

The generated result therefore cannot be promoted to a robust compiler claim.
G2.17 safely abstained but failed the independent coverage boundary; no compiler
upgrade or architecture capability is authorized.
