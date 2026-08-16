# G2.15 — Routed-Attention Raw-Text Mumbrane Compiler

G2.15 tested whether one shared MiniLM pass, sparse semantic routing, and a
deterministic source verifier could compile controlled raw text into atomic
Mumbrane transactions. The intended boundary was English input of at most 128
wordpieces, one encoder forward, no second model, and fail-closed acceptance.

The completion attempt froze the earlier compiler and evaluated 4,000 generated
cases plus 800 independently sourced or authored challenge cases. Passing
required perfect accepted precision and at least 90% independent safe coverage.

This specification is an intent record. Measured evidence is in the
[G2.15 report](report.md).
