# B4-R2 report — formal fragment boundary

**Classification:** `B4-B — DATASET OR FORMAL-COMPILER FAILURE`
**Workspace:** `experiments/packages/Parasite-B4/var/b4-r2` (ignored local evidence)

## Measured result

The official archive hashes matched the pinned FOLIO and P-FOLIO values. The
FOLIO test split contained 226 conclusions across 74 premise worlds, with 87
True, 61 False and 78 Uncertain labels.

The label-blind syntax and safe-fragment audit found only **7 / 226** protected
conclusions executable by the actual B4-R2 zero-parameter runtime:
**3.10% eligibility**, below the preregistered 70% authorization gate. The
official runtime predictions, label exposure, Z3 scoring, proof panel and
natural-language lane were therefore not authorized. No official accuracy was
computed or inferred from generated cases.

The fresh generated formal panel was exact (600 / 600 locked cases) but is a
mechanism check only; it cannot substitute for official FOLIO coverage.

## First boundary

The runtime fragment did not cover the human-written formula structure. Audit
reasons included non-literal rule heads/bodies, existential quantifiers,
disjunction, exclusive-or, biconditionals and malformed or noncanonical source
formula notation. This is a representation/compiler coverage result, not a
claim that FOLIO was solved.

**B4-CORE:** `B4-B`
**B4-E2E:** `B4-E2E-NOT-AUTHORIZED`

P-FOLIO proof checking was not a substitute for the failed eligibility gate;
its depth-15–20 evidence remains unmeasured for B4-R2.
