# JTRQ-1 — Joint Uncompressed Token-Role Closure Qualification

## Permanent classification

`JTRQ-1-B — JOINT LATENT OPTIMIZATION FAILURE`

JTRQ-1 tested whether full BGE contextual token rows and uncompressed
token-sequence prototype banks could pass the semantic/role readiness boundary
required for joint latent topology optimization. The first mandatory gate
failed, so public preflight, freeze, BEA execution and the blind panel remained
unopened.

## Registered boundary

- Frozen encoder: `BAAI/bge-large-en-v1.5` revision
  `d4532f2586b716fbde44bc9fb1c5f4e4e0f590cb`.
- Encoder weights remained frozen; no gradients, relation head or parser were
  used.
- Persistent semantic authority was ordered contextual token rows only. No
  sentence pooling or optimized subspace participated.
- Each prototype remained an ordered one-to-four-token sequence.
- Sequence energy used deterministic cosine DTW with the registered tie law.
- No request-time encoder/model call or post-acquisition network call occurred.

## Data and execution

| Item | Result |
|---|---:|
| Anchor rows | 2,880 |
| Calibration rows | 1,296 |
| Public preflight opened | no |
| Blind panel opened | no |
| Runtime | 53.41 s |
| Peak RSS | 4,500,176,896 bytes |
| Passing dimensions | 17/18 |
| Independent verifier agreement | 1.00 |
| Maximum verifier numeric difference | 0.0 |

Data SHA-256:

- Anchors: `9d65d83a90a6ae62f4f4d3cca75f72c755a85b2835ae435a02e942eadff3713e`
- Calibration: `f7ac750135b0b00c1e89a0752163ce8b8791500bec979d8185594e8002766158`
- Public preflight: `a347f023613a047d39123fe49b47801da9013b97233c3c1ee1aa02fb9b141e7b`
- Anchor token vectors: `b06b56866239d70280a79ac8bc3e8db41dde94153e8abe5e0a90b2160aab720b`
- Calibration token vectors: `076d47cca92c2c2605c2bc3e3554bdd1a1135f08338b1920c56976f0cd700d43`

## First failed gate

`semantic/role token-prototype accuracy and coverage`

All twelve semantic dimensions and five of six roles passed. The failed
dimension was `role:entity`.

| Entity-role measurement | Optimization | Calibration | Required |
|---|---:|---:|---:|
| Categorical accuracy | 1.00 | 1.00 | 1.00 |
| Minimum confidence | 0.858745 | 0.467619 | ≥ 0.50 |
| Minimum energy margin | 0.092808 | 0.003557 | ≥ 0.01 |
| Accepted coverage | 0.00 | 0.00 | 1.00 |

The categorical winner was correct for every row, but unseen entity spans were
too close to contrast/neutral role banks to satisfy the registered acceptance
and margin floors. Accepting them would violate the zero-incorrect-acceptance
boundary. This is a separation failure, not a label-error count.

The semantic concepts, negation, conjunction, universal, antecedent and
consequent token roles all met their perfect profile/calibration gates. This is
substantially stronger local evidence than RDFQ-2, but entity continuity is a
required input to relation construction and cannot be omitted.

## Integrity

- Result identity validated against its canonical payload.
- Independent distance matrices and profile decisions agreed exactly.
- Package suite: 22/22 tests passed.
- Lint and `git diff --check` passed.
- Runtime-v19 tree remained
  `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827`.
- Freeze correctly refused the failed profile.
- Request-time model calls: zero.
- Post-acquisition network calls: zero.
- Persistent field mutations: zero.

Two incomplete pre-score development attempts are preserved separately. The
first exposed overlong synthetic marked entity spans; the second exposed list
versus tuple canonical serialization. Neither produced a semantic score,
freeze or panel access. The scorable result used the separately hashed `r1`
data manifests and fresh `jtrq-1-profile-r2` artifact directory.

## Result identities

- Canonical result identity:
  `9cb4212b7e7fda302f901edbf8185942affb29161eb0f8b1e5fea0d919a140f8`
- Result file SHA-256:
  `fdf28125fa78526e7f17bfac17bf80ad3cbb6a3349448bf4a733c9b5e4ab539b`
- Independent verification file SHA-256:
  `619cfc6ee2246283d4979a55cccdfef0b23bbd08311d3fdb1b37d0499a84f9e7`
- Counterexample file SHA-256:
  `82ed745eb68a4cccbea4c9fc0d81c30b928d32004c8971a1423810bca81c3b67`

## Closure conclusion

The uncompressed token-prototype representation successfully separated 17 of
18 required semantic/structural dimensions but did not provide qualified
entity-role activation. Under the registered fail-fast law, conditional joint
state enumeration, relation-energy lowering and BEA execution were not
authorized.

Architecture 1.1 therefore remains qualified only for the controlled
coordinate domain. Architecture 1.2 is not published. The registered JTRQ-1
branch closes negatively without adding a parser, relation head, encoder
training or another encoder.
