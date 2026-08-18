# RDFQ-2 — Optimized Subspace Natural-Language Closure Qualification

## Result

**Classification:** `RDFQ-2-B — OPTIMIZED DIMENSIONAL PIPELINE FAILURE`

**First failed gate:** `optimized dimension accuracy and coverage`

RDFQ-2 is the terminal negative result for the registered natural-language Semantic-LTM thesis.
The exact frozen `BAAI/bge-large-en-v1.5` encoder and optimized rank-bounded subspaces did not give
perfect dimension accuracy and coverage across all twelve semantic and six operator dimensions.

The experiment stopped before public preflight, implementation freeze, evaluator release, blind
qualification, relation topology, BEA lowering or decoding. This is required by the fail-fast
protocol: ambiguous dimension geometry was not permitted to create authoritative topology.

## Executed boundary

```text
4,032 diverse optimization anchors
+ 1,296 source/entity/skeleton-disjoint calibration anchors
→ frozen BGE-large token and sentence vectors
→ within/cross-class scatter matrices
→ closed-form rank 2/4/8/16 spectral optimization
→ multimodal positive/negative/neutral energies
→ independent basis/eigenvalue reconstruction
→ terminal profile-readiness decision
```

No encoder weight, relation head, semantic parser or request-time model was trained or called.

## Model and data

The pinned BGE snapshot had:

```text
revision: d4532f2586b716fbde44bc9fb1c5f4e4e0f590cb
hidden size: 1,024
layers: 24
attention heads: 16
maximum positions: 512
sealed files: 13
sealed bytes: 2,682,351,695
```

Data counts:

| Partition | Rows |
| --- | ---: |
| Semantic optimization | 3,168 |
| Operator optimization | 864 |
| Total optimization | 4,032 |
| Semantic calibration | 864 |
| Operator calibration | 432 |
| Total calibration | 1,296 |
| Registered preflight cases | 240, unopened |

## Rank selection

| Rank | Numerically stable dimensions | Perfectly configured dimensions | Passed dimensions | Required |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 18 | 10 | 10 | 18 |
| 4 | 0 | 10 | 0 | 18 |
| 8 | 0 | 10 | 0 | 18 |
| 16 | 0 | 10 | 0 | 18 |

Rank 2 was the only stable global rank. At ranks 4, 8 and 16, the boundary eigenvalue gaps collapsed
near zero, so the additional directions were not uniquely reconstructable under the registered
`1e-10` stability law.

At stable rank 2, ten dimensions passed completely:

```text
archive-cleared
baker
cobalt
greenhouse-cleared
locked
poet
steward
violet
warden
universal operator
```

Eight failed:

```text
amber
inspected
reviewed
factual operator
negative operator
conjunction operator
antecedent-role operator
consequent-role operator
```

## Stable rank-2 results

| Dimension | Optimization | Calibration | Failure |
| --- | ---: | ---: | --- |
| amber | 264/264 | 71/72 | one neutral classified negative |
| archive-cleared | 264/264 | 72/72 | pass |
| baker | 264/264 | 72/72 | pass |
| cobalt | 264/264 | 72/72 | pass |
| greenhouse-cleared | 264/264 | 72/72 | pass |
| inspected | 264/264 | 72/72 | minimum margin below `0.01` |
| locked | 264/264 | 72/72 | pass |
| poet | 264/264 | 72/72 | pass |
| reviewed | 264/264 | 70/72 | two positives classified neutral |
| steward | 264/264 | 72/72 | pass |
| violet | 264/264 | 72/72 | pass |
| warden | 264/264 | 72/72 | pass |
| factual | 144/144 | 72/72 | minimum optimization margin `0.009665` |
| negative | 144/144 | 70/72 | two affirmative controls classified negative |
| conjunction | 128/144 | 41/72 | structural geometry did not generalize |
| universal | 144/144 | 72/72 | pass |
| antecedent-role | 120/144 | 60/72 | direction classes remained overlapping |
| consequent-role | 120/144 | 60/72 | direction classes remained overlapping |

The diagnostic artifact preserves all 60 stable-rank calibration counterexamples with exact text,
expected/selected class, class energies and temperature.

## Interpretation

The optimized geometry materially improved concept identity: nine of twelve semantic concepts
passed perfectly, compared with two of twelve in RDFQ-1. The larger encoder and multidimensional
profile therefore recovered much of the semantic signal.

The terminal failure is primarily structural rather than lexical:

- conjunction could not reliably distinguish a two-coordinate assertion from a single assertion;
- antecedent and consequent roles remained overlapping under pooled anchor geometry;
- explicit negative form still produced two calibration reversals;
- three semantic dimensions either misclassified examples or lacked the registered energy margin.

Consequently, the profile could not safely instantiate natural-language rule direction, polarity
and composition. Passing lexical concept dimensions alone is insufficient for the complete
architecture.

## Independent verification and integrity

| Gate | Result |
| --- | ---: |
| Model architecture/hash manifest | `1.00` |
| Optimization/calibration counts | `1.00` |
| Spectral basis hashes | `1.00` |
| Eigenvalue reconstruction | `1.00` |
| Stability-gap reconstruction | `1.00` |
| Maximum independent numeric difference | `0.0` |
| Existing and RDFQ tests | `19/19` |
| Lint | pass |
| Runtime-v19 hash unchanged | `1.00` |
| Request-time model calls | `0` |
| Network calls after acquisition | `0` |
| Blind panel opened | `0` |
| Freeze correctly rejected | `1.00` |

A direct freeze attempt was rejected with:

```text
RDFQ2_PROFILE_NOT_QUALIFIED_BLIND_PANEL_MUST_REMAIN_UNOPENED
```

## Identities and resources

- Result identity: `e727567c10dab2ba5759615ccdc3417f362cc785a56c64239772b37ed73f3493`
- Result-file SHA-256: `c296867b22771ef4efca02c9252ffcc593c001b8202ac034503d2d68051db8d6`
- Model-manifest identity: `e52d1bd1b35ccc34fd4855c8f605eb23268529cf40842e1be19764275d431a6d`
- Model-manifest file SHA-256: `a6512d049d8e73683747c027bb1769b5312bd205af2de045ac2c945205b85115`
- Optimization manifest: `9caa20e94d3b742685d7580c5cd21be67082e90850562e953dac090b732b2b59`
- Calibration manifest: `bbb845f3a24ee0096e5d7b8a196344f6b4d965bb2076abeccd31b5c57ac9c6d9`
- Preflight manifest: `f9b4a65af2719225c264c9ef424d2fb5aceeb3c7af19d24199c337ca78424873`
- Optimization vectors: `2ad6d39f59a284965c2604f41b4077df4125a2ce9191fea674fb4497474874b7`
- Calibration vectors: `e6792364dae17ed079c583f6d44001b05471b2443adb32616f8ea2cc67be647b`
- Failure diagnostics identity: `c1970a4103d55f80feb9595cf22c3f85460d7d49872b0baa50dd7db8107e5445`
- Failure-diagnostics file SHA-256: `50a70ba3d671b30e63893aa6a0e490073409edf58754eefea706d521388af0f7`
- Final independent-verification file SHA-256: `3cf7127d700fb5b9d9d6b869287916d2798868960c2c6606def196a4ff2cc19b`
- Runtime-v19 SHA-256: `3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827`
- Optimization runtime: approximately `76.0 s`.
- Peak resident memory: approximately `4.48 GB`.
- RDFQ-2 result artifacts: approximately `21 MB`.
- Frozen local BGE snapshot: approximately `2.5 GB` on disk.

## Result-metadata erratum

The immutable first result JSON reported `passing_dimensions=0` and listed all eighteen dimensions
as failed because its summary counted rank-16 stability. The correct best registered rank was rank 2,
where 10/18 dimensions passed and eight failed. The classification, first failed gate and decision to
stop are unchanged. The original result is preserved; the content-addressed failure-diagnostics
artifact records the correction instead of replacing the first result.

## Terminal conclusion

RDFQ-2 does not complete the natural-language Semantic-LTM architecture. Frozen BGE-large geometry
plus optimized rank-bounded multimodal subspaces can recover most lexical concept dimensions, but
they do not provide perfect polarity, conjunction and rule-role dimensions under the registered
explicit-language envelope.

ODQ-1 and ODQ-BEA-1 remain valid evidence for the controlled-coordinate optimizer, topology, BEA,
verification, authorization and replay path. Architecture 1.1 remains complete only in that
controlled domain.

Per the RDFQ-2 terminal protocol, Architecture 1.2 is not published, the bounded natural-language
completion claim is not authorized, and this research line is closed without adding a parser,
relation head, nonlinear kernel or another encoder.
