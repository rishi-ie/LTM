# SBQ-1 — Bounded Semantic Bridge Qualification

## Frozen claim

SBQ-1 tests whether exact rules plus one frozen relation head can project
`same_meaning`, `entails`, `contradicts`, and `unrelated` from immutable
MiniLM `H/G/A/v` artifacts, lower accepted relations into the unchanged
Parasite v19 BEA lane, independently verify projection and equilibrium, and
produce a deterministic authorized answer with encoder-free replay.

The field is bounded to eight documents, 64 sentences, 512 relation atoms,
1,024 factors, depth eight, and 64 sweeps. Projection enumerates every ordered
non-self sentence pair. Runtime v19 is a hash-locked read-only dependency.

## Freeze and evidence rule

Training contains 3,200 balanced cases and calibration contains 800 balanced,
source-disjoint cases. The CPU head is `LayerNorm(D) → Linear(D,256) → GELU →
Linear(256,4)`, seed `20260818`, AdamW `1e-3`, weight decay `1e-4`, batch 64,
and at most 200 epochs. Temperature and acceptance threshold use the registered
finite grids and are frozen before the 400-case independent panel is released.

The final panel composition is 80 direct entailment, 80 direct contradiction,
60 direction reversal, 60 transitive entailment, 60 missing-premise, and 60
conflict/distractor cases. It must contain the registered semantic interventions.
The initial complete run is permanent. No tuning or favorable rerun may replace it.

## Gates and classification

All correctness, coverage, causal-control, projection-verifier, BEA-verifier,
answer, abstention, and replay ratios must equal `1.00`. Incorrect accepted
answers, decoder-added claims, persistent mutations, runtime changes, and
network calls must equal zero.

- `SBQ-1-A`: every gate passes.
- `SBQ-1-B`: execution and integrity pass, but a semantic or integration gate fails.
- `SBQ-1-C`: panel/freeze/runtime integrity fails; no capability conclusion.
- `SBQ-1-D`: the run is mechanically incomplete; no capability conclusion.

This experiment cannot establish unrestricted language, arbitrary ontologies,
cyclic reasoning, sparse scaling, production serving, or general intelligence.
