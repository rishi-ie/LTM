# ODQ-1 — Optimization-Defined Dimensions Qualification

## Result

**Classification:** `ODQ-1-A — OPTIMIZATION-DEFINED DIMENSIONS PASS`

**First failed gate:** none.

The one authoritative run completed 400 qualification cases and 400 registered causal controls
without a counterexample. No post-run tuning or replacement run was performed.

## What was tested

ODQ-1 removed SBQ-1's request-time relation head. Optimization instead learned a frozen
character-feature-to-semantic-coordinate compiler for twelve registered predicate concepts.
Compilation produced typed facts and rules. Runtime then used only deterministic operations:

```text
coordinate identity
+ entity binding
+ signed polarity
+ set containment
+ field-local forward chaining (maximum depth 8)
→ same_meaning / entails / contradicts / unrelated-unknown
```

This directly tests the architectural correction that semantic dimensions are established during
optimization and executed, rather than rediscovered, at runtime.

## Gate table

| Gate | Result |
| --- | ---: |
| Calibration precision | `1.00` |
| Calibration coverage | `1.00` |
| Frozen coordinate reconstruction | `1.00` |
| Direction and polarity accuracy | `1.00` |
| Direct, transitive, and unknown accuracy | `1.00` |
| Causal-control agreement | `1.00` |
| Source-order invariance | `1.00` |
| Provider-free replay | `1.00` |
| Weight-corruption rejection | `1.00` |
| Source-tuple disjointness | `1.00` |
| Runtime-v19 changes | `0` |
| Network calls | `0` |
| Incorrect accepted answers | `0` |

## Qualification breakdown

| Category | Correct | Accuracy |
| --- | ---: | ---: |
| Direct entailment | 80/80 | `1.00` |
| Direct contradiction | 80/80 | `1.00` |
| Direction reversal | 60/60 | `1.00` |
| Transitive entailment | 60/60 | `1.00` |
| Missing premise / unknown | 60/60 | `1.00` |
| Conflict and distractors | 60/60 | `1.00` |

The 400 controls comprised 140 reversals, 80 negation removals, 60 rule removals, 60 paraphrases,
and 60 source-order shuffles. All produced the registered change or invariance.

## Confusion matrix

| Expected | same_meaning | entails | contradicts | unrelated/unknown |
| --- | ---: | ---: | ---: | ---: |
| entails | 0 | 200 | 0 | 0 |
| contradicts | 0 | 0 | 80 | 0 |
| unrelated/unknown | 0 | 0 | 0 | 120 |

Same-meaning was exercised by 80 negation-removal controls rather than baseline cases; all 80
passed.

## Frozen artifacts

- Result SHA-256: `7982616d3b05d68ad2a4a2196880f608997911f34f4c4fd7ad69a629b8fd86a0`
- Panel SHA-256: `5743e894b0d17e6edd116a68ddfc24af5c97b37ed20424079ec43b5281a97d30`
- Coordinate manifest SHA-256: `9fa964a4c6e8773f9d01c2d2c4c1836f9ad7b2f035976f87c89533378df657e8`
- Coordinate weight SHA-256: `41d4a92bd54198432e863eec8552adc60921a20976c9160774e42ce714f6322e`
- Compiler source SHA-256: `109d236ebe734f4185f824bba0fde461e085651074ae31612412f9d07acddd61`
- Training data SHA-256: `eae4b4a44c122dff20aad3015b2182549176f2237e9487f7bff7a5a100da1da9`
- Calibration data SHA-256: `0c1d0afc7d7d7e97ba8c5a4f1168839a9efb34a514b66e5fa476d8a8ffb82560`
- Runtime: `0.1844 s`; coordinate weights: `28 KiB`; sealed panel: `268 KiB`.

## Conclusion and limits

ODQ-1 establishes that the missing Semantic-LTM bridge can be implemented as
optimization-defined, frozen semantic coordinates with deterministic runtime topology. Combined
with SBQ-1's passing mechanical, projection-verification, BEA, authorization, immutability, and
replay gates, every architectural stage now has direct evidence **inside the registered controlled
grammar**.

This does not establish unrestricted English, unseen predicates, noisy extraction, arbitrary
quantifiers, temporal/modal scope, cyclic rules, or large fields. The final panel was deterministic
and sealed before optimization in the authoritative command, but it was generated from the same
registered grammar as the implementation rather than independently authored. Therefore the correct
claim is a bounded architectural proof, not general semantic reliability. An independently authored,
previously unseen language panel is the next required expansion—not a change to the runtime design.
