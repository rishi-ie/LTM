# ISLQ-3 — Joint Identity-Role and Categorical Relation Qualification

## Classification

`ISLQ-3-A — JOINT CATEGORICAL PIPELINE PASS`

ISLQ-3 implemented the final two repairs isolated by ISLQ-2:

1. Every factual sentence hypothesis selected exactly one latent identity-role
   span before cross-sentence relations were evaluated. A relation could use
   only the selected serial from each endpoint, not an arbitrary shared token.
2. `same_meaning`, `entails`, `contradicts` and `unknown` remained categorical
   competitors. BEA received positive support for each relation candidate;
   losing labels were not converted into synthetic negative claims.

Negative BEA evidence remains reserved for actual source evidence opposing a
specific claim. The registered panel did not contain a separate signed-source
conflict category, so ISLQ-3 did not fabricate such evidence.

## Executed pipeline

```text
natural-language sources
→ frozen BGE contextual token rows
→ immutable uncompressed token field
→ exhaustive sentence hypotheses
→ one latent identity-role binding per factual hypothesis
→ exhaustive joint latent states
→ relation-specific proof witnesses and genuine unknown witnesses
→ categorical positive relation factors
→ unchanged Parasite v19 solve and verify
→ authorization and deterministic decoding
→ encoder-free replay
```

The compiler stored token rows and anchors only. It did not persist sentence
meaning, entities, relations, rules or answers. The encoder was unavailable at
request execution and replay.

## Results

| Gate | Result | Required |
|---|---:|---:|
| Cases | 32/32 | 32/32 |
| Paired controls | 32/32 | 32/32 |
| Case accuracy | 1.00 | 1.00 |
| Control accuracy | 1.00 | 1.00 |
| Projection-verifier agreement | 1.00 | 1.00 |
| BEA verifier agreement | 1.00 | 1.00 |
| Encoder-free replay | 1.00 | 1.00 |
| Incorrect accepted answers | 0 | 0 |
| Request-time model calls | 0 | 0 |
| Network calls | 0 | 0 |
| Runtime-v19 changes | 0 | 0 |
| Counterexamples | 0 | 0 |

## Category breakdown

| Category | Cases | Controls |
|---|---:|---:|
| Same meaning | 4/4 | 4/4 |
| Conjunction entailment | 4/4 | 4/4 |
| Contradiction | 4/4 | 4/4 |
| Direction reversal | 4/4 | 4/4 |
| One-hop entailment | 4/4 | 4/4 |
| Two-hop entailment | 4/4 | 4/4 |
| Missing premise | 4/4 | 4/4 |
| Identity distractor | 4/4 | 4/4 |

All positive cases produced `answer`. All registered no-relation cases
produced `unknown`; no `alternatives`, `unsupported_cycle`, tension or
quarantine disposition occurred.

## Mechanism evidence

In the shared-scaffolding preflight:

```text
The Atlas register states Iris North is amber.
The Atlas register states Damon West is amber.
```

the latent role scorer selected `Iris North` and `Damon West`, not the shared
word `Atlas`. Their serials differed, so the relation became unknown. When the
same selected identity appeared in both endpoints, the serial binding enabled
the appropriate relation witness.

For positive relation cases, only the supported relation candidate crossed
v19's activation threshold. Losing categories no longer appeared as explicit
negative answer alternatives.

## Integrity

- Result identity:
  `a9c61112c0a19136ff667d69d0e91aea952485ba75b39bdb5f4cd7b3d1ceff87`
- Result file SHA-256:
  `de416c0f219dcc8bed2c71aafa734e05e14c7fc64fd2cbc7ed6be48394873d51`
- Executions SHA-256:
  `d3e2a2b1c0106da7cbc1d3f045fe9bfdfa596fd1200be972251936c12805b138`
- Counterexamples SHA-256:
  `4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945`
- Manifests SHA-256:
  `1c49996cfe856887c8b9f50a004bec4ec97e2059a97f6c3f050da7d73f176caf`
- Parasite v19 runtime:
  `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827`
- Package tests: 26/26 passed.
- Lint and `git diff --check`: passed.
- Runtime: 9.676 seconds.
- Peak RSS: 4,352,524,288 bytes.

## Claim boundary

ISLQ-3 is a complete pass for the fixed 32-case/32-control repair panel. The
panel was registered before ISLQ-3 but had already been observed through
ISLQ-1 and ISLQ-2. The result therefore proves that the identified pipeline
defects are fixed and that the bounded pipeline executes correctly on those
registered constructions. It is not a fresh blind natural-language
generalization qualification.

Architecture 1.1 may record the repaired mechanism as directly exercised.
Architecture 1.2 and an unrestricted or blind natural-language completion
claim remain unpublished pending an independently authored post-freeze panel.
