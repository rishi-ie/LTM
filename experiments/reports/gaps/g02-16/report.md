# G2.16 — Measured Report

- **Status:** `FAILED`
- **Classification:** `G2.16-S — SAFE BUT LOW COVERAGE`
- **Local evidence:** `experiments/packages/Parasite-G2-16/var/g2-16-r9`
- **Source report SHA-256:** `9d1574e33482df41118c11c49c6fb183ce5e3d7dd5247db95e8d751f580e3e74`
- **Verification SHA-256:** `cabf670ae8ee14080eab556d8a40530a5578a589a8c7457ff48ff7dc350dc23d`

The generated 4,000-case panel reached `1.00` graph exactness and answerable
coverage in the verified elementwise tracks. That result did not transfer to the
fresh 800-case challenge: graph exactness was `0.40875`, answerable coverage was
`0.0`, and safe-case rate was `0.40875`. No incorrect transaction was accepted.

The run recorded one encoder forward per input, deterministic replay,
G1/Mumbrane/FieldIR agreement, zero partial commits, zero runtime-gold reads,
and separate runtime/evaluator processes.

The authorized conclusion is narrow: element decomposition worked on generated
fixtures but did not establish independent raw-text compilation. G2.16 is safe
low-coverage negative evidence and no component was adopted.
