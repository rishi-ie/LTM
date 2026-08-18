# SBQ-1 — Bounded Semantic Bridge Qualification Report

**Classification:** `SBQ-1-B — SEMANTIC BRIDGE FAILURE`  
**Decision:** bounded Semantic-LTM is not complete  
**First failed gate:** `accepted_relation_precision`

## Frozen evidence

| Artifact | SHA-256 |
| --- | --- |
| Implementation code | `553163dd621baf92c2e1d26c2063d210f0574f7adf8b91fb1b74e0f2f556bbf5` |
| Runtime v19 snapshot | `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827` |
| Frozen head manifest | `cd48448a2d09523cabd014cb74c920e5de2ff8db81d8290a9ee3f46b4b8cc010` |
| Frozen head weights | `6086bbb2c6cf61bc964d5ae9ce5c9caf79e0489dbae27a8c842a8657813cf970` |
| Blind panel | `15d96131ef38ddfbd9c4022b58b8b95c50b2a58ede5a096e65ae32fe81c0a8ca` |
| Result | `38d6a5faefe9860ed0f730e4e6f5922e1887b9913ac273d0583619f9bcfd7ee1` |
| Per-case trace | `8498cc53f0b429d824076b29e1f2ea6221593309503078f39c611607d0cb5a45` |

The implementation was frozen before the independent evaluator authored the
400-case panel. The panel contained the registered category counts and 400
semantic controls. Training, calibration, and qualification tuples were
source-disjoint. No post-qualification tuning or rerun was performed.

## Gate results

| Gate | Measured | Required | Result |
| --- | ---: | ---: | --- |
| Source/vector/cache reconstruction | `1.0000` | `1.0000` | PASS |
| Accepted relation precision | `0.4395` | `1.0000` | **FAIL** |
| Answer-changing relation recall | `0.2925` | `1.0000` | **FAIL** |
| Direction and polarity accuracy | `0.3429` | `1.0000` | **FAIL** |
| Whole-field pair coverage | `1.0000` | `1.0000` | PASS |
| Causal-control agreement | `0.2325` | `1.0000` | **FAIL** |
| Projection-verifier agreement | `1.0000` | `1.0000` | PASS |
| BEA state/objective agreement | `1.0000` | `1.0000` | PASS |
| Authorized-answer accuracy | `0.2925` | `1.0000` | **FAIL** |
| Unknown/abstention accuracy | `0.1583` | `1.0000` | **FAIL** |
| Encoder-free replay | `1.0000` | `1.0000` | PASS |
| Corruption rejection | `1.0000` | `1.0000` | PASS |
| Incorrect accepted answers | `125` | `0` | **FAIL** |
| Decoder-added claims | `0` | `0` | PASS |
| Persistent field mutations | `0` | `0` | PASS |
| Runtime v19 file changes | `0` | `0` | PASS |
| Network calls | `0` | `0` | PASS |

The run executed 400 qualification cases and 400 controls in 19.93 seconds.
Peak RSS was approximately 585.7 MB.

## Capability breakdown

| Category | Correct | Accuracy |
| --- | ---: | ---: |
| Direct entailment | `57 / 80` | `0.7125` |
| Direct contradiction | `40 / 80` | `0.5000` |
| Direction reversal | `8 / 60` | `0.1333` |
| Transitive entailment | `0 / 60` | `0.0000` |
| Missing premise | `11 / 60` | `0.1833` |
| Conflict and distractors | `1 / 60` | `0.0167` |

The program dispositions were 223 `answer`, 37 `unknown`, and 140
`unsupported_cycle`. The cycles were caused by mutually incompatible projected
directional relations entering registered composition; they are evidence of a
projection/topology failure, not a v19 equilibrium-verifier disagreement.

### Relation confusion

| Expected | `entails` | `contradicts` | `same_meaning` | `unknown` |
| --- | ---: | ---: | ---: | ---: |
| `entails` | 58 | 7 | 8 | 127 |
| `contradicts` | 22 | 40 | 0 | 18 |
| `unrelated` / unknown | 68 | 14 | 6 | 32 |

### Causal controls

| Control | Correct | Agreement |
| --- | ---: | ---: |
| Endpoint reversal | `67 / 140` | `0.4786` |
| Negation | `3 / 40` | `0.0750` |
| Replace with contradiction | `0 / 40` | `0.0000` |
| Remove middle premise | `13 / 60` | `0.2167` |
| Question paraphrase | `4 / 60` | `0.0667` |
| Remove decisive evidence | `2 / 30` | `0.0667` |
| Remove direct assertion | `4 / 30` | `0.1333` |

### Geometry ablations

| Features | Direct relation accuracy |
| --- | ---: |
| `v` | `0.3850` |
| `H` | `0.3375` |
| `H + G` | `0.3350` |
| `H + G + A` | `0.3700` |

Adding the proposed token relation and attention caches did not improve over
the sentence-vector feature baseline on this panel.

## Conclusion

SBQ-1 exercised every registered pipeline stage, but it did not ground the
bounded architecture as correct. The persistent field, exact artifact replay,
exhaustive projection mechanics, BEA solver, both verification boundaries,
authorized decoder, corruption rejection, immutability, and provider-free
replay worked as designed.

The decisive failure is the compiler-to-topology bridge: the frozen relation
head did not generalize from the controlled training/calibration families to
independently authored entailment, contradiction, direction, missing-premise,
and compositional cases. BEA faithfully optimized and verified the supplied
factors; it could not repair semantically incorrect projected relations.

Therefore Semantic-LTM remains a plausible architecture with a mechanically
working downstream core, but its central semantic projection mechanism is not
qualified. No `SBQ-1-A` or 100%-grounded claim is authorized.
