# JTRQ-2 — Pairwise Explicit-Entity Binding Qualification

## Permanent classification

`JTRQ-2-B — PAIRWISE ENTITY BINDING FAILURE`

JTRQ-2 tested the proposed repair for JTRQ-1: replace unary entity-role
classification with joint cross-sentence span binding. It enumerated every
exact shared one-to-four-WordPiece span, combined frozen entity-role prototype
probability with contextual DTW alignment and an identical-WordPiece bonus,
and required one threshold/margin pair to accept every same-entity case while
rejecting every different-entity case.

No parser, named-entity model, relation head, encoder training or request-time
model call participated.

## Data

| Partition | Cases | SHA-256 |
|---|---:|---|
| Optimization | 240 | `82e062dc5352e7079806ee857699e792428f888262123fe696e6ac45581652e4` |
| Calibration | 120 | `8d6626f3ca0972ee9a0d3f929d7393256a3b8d62c60aebfa34a462415d91c904` |
| Qualification | 120 | `2a3e8d906360a63e43b63ea9004755332e28489e55915190c46bd9a6cb427c78` |

Each partition used disjoint entity names and distractor labels. Cases covered:

- Same entity under different constructions.
- Same entity under identical scaffolding.
- Different entities under identical scaffolding.
- Different entities with a shared entity-like distractor label.

## Result

| Gate | Result | Required |
|---|---:|---:|
| Optimization accuracy | 0.50 | 1.00 |
| Calibration accuracy | 0.50 | 1.00 |
| Qualification accuracy | 0.50 | 1.00 |
| Accepted precision | 1.00 | 1.00 |
| Accepted coverage | 0.00 | 1.00 |
| Independent decision agreement | 1.00 | 1.00 |

No threshold and margin from the registered grids simultaneously accepted all
same-entity cases and rejected all different-entity cases. The reported
precision of 1.00 is abstention-only: no positive binding was authorized.

## Failure analysis

The correct entity span was the raw winner in:

- 112/120 positive optimization cases.
- 44/60 positive calibration cases.
- 38/60 positive qualification cases.

The remaining winners included repeated scaffolding (`register`), shared
entity-like distractors (`Atlas`, `Orion`, `Titan`, `Vega`) and shared uncased
WordPiece fragments (`he`, `l`).

The score distributions overlap:

- Minimum positive qualification winner score: `0.148526`.
- Maximum negative optimization winner score: `0.382601`.
- Positive margins sometimes fell below `0.001`.
- Negative shared-distractor margins reached `0.231682`.

Therefore neither a stricter confidence threshold nor a larger margin can
repair the result without rejecting valid bindings or accepting false ones.
The failure is structural, not a threshold-selection accident.

## Integrity

- Canonical result identity validated.
- Independent score/decision reconstruction agreed exactly.
- 23/23 package tests passed.
- Lint and `git diff --check` passed.
- Runtime-v19 remained
  `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827`.
- Request-time model calls: zero.
- Network calls: zero.
- JTRQ-1 artifacts remained unchanged.

## Identities

- Result identity:
  `64382f7386c4f7d211e8bb22836f340dddde090c05b82a0066be2f05c77282ce`
- Result file SHA-256:
  `6fce10936101cd2ace72e28b0758fe10e22162a1316f26e194f23ff7723debfc`
- Verification file SHA-256:
  `135a72fc7b2b63368f95dc49db72019bcdd7995a9ebab7c22a68b8cab92534c3`
- Counterexample file SHA-256:
  `a54d84c123574c3a4753c08ae9f1e253c64391384d44b782d48f5cf2c67cd31e`

## Conclusion

Joint pairwise matching improves the entity decision but does not make it
reliable. Token identity and contextual similarity cannot distinguish the
semantic subject from repeated entity-like or structural spans in every case.
The proposed repair is therefore not sufficient to unlock JTRQ end-to-end
topology or natural-language architecture closure.

Architecture 1.1 remains unchanged and Architecture 1.2 is not published.
