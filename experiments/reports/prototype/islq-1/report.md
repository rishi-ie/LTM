# ISLQ-1 — Identity-Serial Latent Qualification

## Permanent classification

`ISLQ-1-B — IDENTITY-SERIAL PIPELINE FAILURE`

ISLQ-1 was the compact final experiment requested for the complete path from
natural-language sources to an authorized latent-state answer. It exercised:

```text
natural-language sources
→ frozen BGE contextual token rows
→ immutable uncompressed token field
→ exhaustive identity serials for every 1–4-token span
→ all sentence hypotheses and joint field states
→ conditional relation energies for every ordered pair
→ unchanged Parasite v19 solve and verify
→ authorization and deterministic decoding
→ encoder-free replay
```

The result is a complete, integral negative run. It is not an integrity or
execution failure, and it is not evidence that the full architecture is
complete.

## Registered quick panel

The fixed public panel contained 32 cases and 32 paired controls. It covered
same meaning, conjunction entailment, contradiction, direction reversal,
one-hop and two-hop entailment, missing premises, and shared identity-like
distractors. Fields contained two to four sentences and activated at most
three of the twelve registered dimensions.

For every sentence the implementation generated all 16 registered
hypotheses. Depending on field size it exhaustively evaluated up to 65,536
joint latent states. It did not retrieve, prune, call the encoder at request
time, or select a relation before BEA.

## Gate results

| Gate | Result | Required |
|---|---:|---:|
| Runner case relation accuracy | 0.375 | 1.00 |
| Runner control relation accuracy | 0.375 | 1.00 |
| Strict authorized-disposition accuracy | 0.250 | 1.00 |
| Projection-verifier agreement | 1.00 | 1.00 |
| BEA verifier agreement | 1.00 | 1.00 |
| Encoder-free replay | 1.00 | 1.00 |
| Incorrect accepted answers | 0 | 0 |
| Request-time model calls | 0 | 0 |
| Network calls | 0 | 0 |
| Runtime-v19 changes | 0 | 0 |

The first failed gate is `authorized-answer accuracy`.

The runner compared only the selected relation to the expected relation. It
therefore counted `unsupported_cycle` as correct whenever the expected
relation was absent. A strict disposition audit counts only 16 of 64 outputs
as correct, not 24 of 64. This scoring limitation was found after the single
run and was not repaired or rerun. It does not affect the B classification.

## Category results

| Category | Cases | Controls |
|---|---:|---:|
| Same meaning | 0/4 | 0/4 |
| Conjunction entailment | 0/4 | 4/4 |
| Contradiction | 0/4 | 0/4 |
| Direction reversal | 4/4 | 0/4 |
| One-hop entailment | 0/4 | 4/4 |
| Two-hop entailment | 0/4 | 0/4 strict |
| Missing premise | 0/4 strict | 0/4 |
| Identity distractor | 4/4 | 0/4 |

## What worked

- The frozen BGE compiler published complete contextual token rows without
  sentence-level semantic compression.
- Identity serials were created for every eligible span and participated in
  joint-state energy. Shared distractor words did not override the actual
  subject identity: all four negative identity-distractor cases returned
  unknown.
- All hypotheses and joint states were enumerated without top-k filtering.
- Projection reconstruction, v19 verification, authorization replay and
  compiler-free replay were deterministic.
- There were no false accepted answers. Every semantic failure was an
  abstention, alternatives response, or unsupported-cycle disposition.

## First causes of failure

Two independent implementation laws failed.

1. **Direct relation mass was under-calibrated.** Correct shared-identity
   witnesses typically received identity weights around `0.58–0.63`, but the
   negative log identity cost was compared with a fixed unknown penalty of
   `0.5`. Correct same-meaning, conjunction and contradiction candidates often
   remained below v19's activation boundary. Distractor cases had lower
   weights around `0.46–0.48`, showing that the serial signal contained useful
   ordering even though the mass mapping did not authorize the true cases.

2. **Composition lowering created cycles.** The implementation emitted every
   registered composition factor for every sentence triple, including
   unsupported relation premises. The unchanged v19 acyclicity check correctly
   rejected the resulting three- and four-sentence programs as
   `unsupported_cycle`. Composition factors must be conditional evidence in
   the latent program rather than an unconditional complete directed graph.

These are not encoder, replay, verifier or v19 failures. They occur at the
relation-energy calibration and latent-topology lowering boundary.

## Integrity and identities

- Result identity:
  `89523041894bac3a8ff0c179ff27ccad4e3a2910d3b188c196e9d810b0c18edb`
- Result file SHA-256:
  `b2742e417910eeff5ce681322527544d5361e8087d1a2cbb8a4880c8a4302ec6`
- Executions SHA-256:
  `241bba914fc737ca2ed376be95972ef516af2bdb423cec668fdf8f0b25348f17`
- Counterexamples SHA-256:
  `6e765f77b479750d107cf6d80f96702b96322999524b81a05f60525e3bcd7893`
- Manifest SHA-256:
  `116b52948e95969000bd8cf64f3092179816e300e3c8034a40934e7ae322f474`
- Architecture 1.1:
  `9b79c332fbbccf481f177650d949091485e47a096001a28b6aa8789ebf646348`
- Parasite v19 runtime:
  `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827`
- Package tests: 24/24 passed.
- Lint and `git diff --check`: passed.
- Runtime: 25.324 seconds; peak RSS 4,349,427,712 bytes.

## Conclusion

ISLQ-1 directly exercised the intended full architecture, including
uncompressed token storage, identity serial weights, joint latent-state
optimization, BEA equilibrium and replay. The identity mechanism improved
link discrimination, but the registered energy-to-mass and composition laws
did not produce reliable authorized answers.

Architecture 1.1 therefore remains unqualified for natural-language
end-to-end use. Architecture 1.2 is not published. This result closes ISLQ-1
without a favorable rerun or post-result tuning.
