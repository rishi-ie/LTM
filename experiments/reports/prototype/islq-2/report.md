# ISLQ-2 — Evidence-Derived Unknown and Witness-Scoped Lowering

## Permanent classification

`ISLQ-2-B — WITNESS-SCOPED PIPELINE FAILURE`

ISLQ-2 implemented the two repairs proposed after ISLQ-1:

1. `unknown` was represented by the cheapest complete latent state deriving
   no applicable relation for the requested ordered pair.
2. Every relation retained its own minimum-energy state, identity serial and
   proof path. The v19 field received only witness-backed direct factors; the
   unconditional all-triples composition graph was removed.

The first valid complete execution was `islq-2-r2`. A concurrently tracked
duplicate, `islq-2-r3`, produced byte-identical executions and the same
classification; it does not replace r2.

## Result

| Gate | Result | Required |
|---|---:|---:|
| Case accuracy | 0.250 | 1.00 |
| Control accuracy | 0.375 | 1.00 |
| Projection-verifier agreement | 1.00 | 1.00 |
| BEA verifier agreement | 1.00 | 1.00 |
| Encoder-free replay | 1.00 | 1.00 |
| Incorrect accepted answers | 0 | 0 |
| Request-time model calls | 0 | 0 |
| Network calls | 0 | 0 |
| Runtime-v19 changes | 0 | 0 |

The first failed gate remained `authorized-answer accuracy`.

## What the repair fixed

- Every missing-relation endpoint received a genuine latent unknown witness;
  no fixed unknown penalty remained.
- Correct same-meaning, entailment and contradiction projections generally
  received probability approximately `1.0`, with unknown probability
  approximately `0.0`.
- Correct unknown cases generally received unknown probability approximately
  `1.0` and zero relation mass.
- One-hop and two-hop proof paths were retained in the winning relation
  witness.
- No program produced `unsupported_cycle`. The unconditional composition
  defect from ISLQ-1 was removed.
- Projection verification, v19 verification and replay agreed completely.

## Remaining failures

### 1. Signed losing candidates became answer alternatives

For a decisive correct relation, ISLQ-2 lowered approximately:

```text
same_meaning       positive mass = 1
entails            negative mass = 1
contradicts        negative mass = 1
```

The unchanged v19 target matcher evaluates both polarities of every matching
relation atom. It therefore exposed `not entails` and `not contradicts` as
independent candidates alongside `same_meaning`, producing `alternatives`
instead of one answer. This is a lowering-contract mismatch: probability
competition between mutually exclusive labels is not the same thing as
source evidence explicitly negating each losing label.

### 2. A real unknown witness did not solve identity applicability

In the identity-distractor controls, both sentences contained a shared
scaffolding serial such as `Atlas` but named different subjects. The joint
state could derive `same_meaning` and attach the weaker shared serial. Because
constructing a no-relation state required choosing much worse sentence
hypotheses, the false same-meaning state still beat the genuine unknown state.

ISLQ-1's fixed unknown boundary happened to reject these lower identity
weights. Removing that boundary exposed the unresolved distinction between:

```text
shared semantic subject identity
versus
shared non-subject document vocabulary
```

No incorrect answer was accepted because the signed-candidate issue forced an
alternatives disposition, but the projection itself was wrong on these four
distractor cases.

## Execution integrity

The initial `islq-2-r1` attempt stopped before scoring because the independent
checker referenced `FieldFactor.kind` instead of the v19 contract names
`operator` and `inputs`. That preflight is preserved as
`ISLQ-2-D — EXECUTION INCOMPLETE`. The corrected first complete result is r2.

- Package tests: 25/25 passed.
- Lint and `git diff --check`: passed.
- Parasite v19 remained unchanged at
  `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827`.
- r2 result identity:
  `7be4bf7b20b680be848a1b952396a5edefe80108efe617b1bfeb569bd7ba8965`.
- r2 executions SHA-256:
  `7a8748bfa1647723d8f4056abf5994192d0ae5f88850b365bbaf80df9f9bd629`.
- r2 counterexamples SHA-256:
  `7f66da735b6acd45a0b05ca1e6c6270406244077984ad3d7a92e70a3aa1b7460`.
- r2 manifests SHA-256:
  `1c71c98a3d8152253c70aac94589ea31c599aee802a743a1530d8a6ad532f29f`.
- r2 elapsed time: 95.867 seconds.
- r2 peak RSS: 4,345,954,304 bytes.

## Conclusion

The proposed repair successfully fixed arbitrary unknown calibration and
artificial topology cycles. It did not complete the architecture because the
relation-probability representation does not match v19's signed-claim target
semantics, and identity serials remain applicable to shared non-subject text.

Architecture 1.1 remains unqualified for end-to-end natural-language use.
Architecture 1.2 is not published.
