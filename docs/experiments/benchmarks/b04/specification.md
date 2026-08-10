# B4 — FOLIO dual-lane persistent logical reasoning

## Frozen B4-R2 boundary

B4-R2 compiles each official FOLIO premise world once into a persistent
Mumbrane reality and tests multiple conclusion requests without changing that
reality. It has two independent lanes:

- **CORE:** official FOL annotations into the formal runtime;
- **E2E:** original FOLIO language through the current compiler.

The test uses the official FOLIO and P-FOLIO archives pinned by SHA-256 in the
attempt manifest. The supported runtime fragment is deliberately conservative:
signed ground facts, conjunctions, finite Horn-style implication rules and
finite universal instantiation. Unsupported constructs must abstain; they may
not be approximated.

The protected FOLIO test grammar audit is a preregistered authorization gate:
at least 70% of its 226 conclusions must be executable before official scoring
can begin. The evaluator-only Z3 dependency is reserved for scoring and proof
checks after that gate. It is never available to the runtime.

This is neither a test of unrestricted first-order logic nor a general
natural-language benchmark claim.
