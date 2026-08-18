# Semantic Vector Field with Late-Bound Ontologies — Proposed SVF-BEA-0.1

> **Status:** review draft and future standalone-experiment specification.
>
> **Authority:** Parasite v19 remains active and unchanged. Proposed SVF-BEA-0.1 does not supersede the normative [LTM-ARCH-1.4 lock](architecture-lock-v2.md) or [Proposed LTM-ARCH-1.5](mother-architecture.md).
>
> **Claim boundary:** this specifies a bounded experiment. It is not a claim of general reasoning, arbitrary document understanding, or factual authority for embeddings, attention values, or low-energy states.

## 1. Purpose and architectural decision

SVF-BEA-0.1 tests a strict division of labor:

```text
compile once
documents → chunk-local self-attention → immutable token/sentence vectors

reason per request
field + structured question + ontology profile
→ exhaustive relation projection
→ ephemeral BEA field
→ equilibrium
→ independent projection and BEA verification
→ authorized deterministic answer
```

Compilation stores a topology-neutral semantic coordinate field. It preserves anchored source content and final contextual vectors, but it does **not** publish `same_meaning`, `entails`, `contradicts`, `before`, `causes`, or any other semantic relation. It also does not publish factor weights, answer paths, candidates, latent activations, or equilibrium states.

An ontology is selected only with a request. The ontology projects relations from the sealed vectors into an `EphemeralFieldProgram`, which is then lowered into the unchanged v19 BEA solver. A different ontology can reuse the identical immutable field without recompilation or field-hash change.

```mermaid
flowchart LR
  D["Trusted documents"] --> C["Bounded MiniLM encoder"]
  C --> F["Immutable SemanticVectorField"]
  Q["Structured question"] --> R["VectorRequest"]
  O["Sealed OntologyProfile"] --> P["All eligible ordered pairs"]
  F --> P
  R --> P
  P --> E["EphemeralFieldProgram"]
  E --> B["v19 BEA solver"]
  E --> PV["Independent projection verifier"]
  B --> BV["v19 BEA verifier"]
  PV --> A["AuthorizedResultBundle"]
  BV --> A
```

The semantic vector field is never rewritten by projection, BEA, verification, or decoding.

## 2. Scope, ownership, and non-negotiable boundaries

The future implementation is a standalone experimental package:

```text
experiments/packages/Parasite-SVF-BEA-0.1/
```

It may import `parasite_v1.bea` contracts, `solve`, and `verify` as an unchanged dependency. It must not change Parasite v19 roots, storage, CLI dispatch, tests, or runtime behavior.

The first experiment is frozen to the following limits.

| Item | Limit |
| --- | ---: |
| Documents | 8 |
| Sentence anchors | 64 |
| Source wordpieces per encoder window | 254 |
| Window width including special tokens | 256 |
| Window overlap | 64 wordpieces |
| Window stride | 192 wordpieces |
| Vector dimension | 384 |
| Pair-feature dimension | 1,536 |
| Relation dimensions per profile | 4 |
| Directed sentence pairs | 4,032 (`64 × 63`) |
| Projected relation atoms | 512 |
| Ephemeral factors | 1,024 |
| Grounded topology depth | 8 |
| BEA sweeps | 64 |

The encoder is the local frozen `all-MiniLM-L6-v2` model. It runs on CPU in inference mode with dropout disabled. Compilation stores final contextual token vectors and pooled sentence vectors only. It does not store full per-layer attention tensors. Local self-attention creates the contextual coordinates; individual attention values and embedding coordinates are not semantic or factual authority.

No retrieval, minimap, trained relation head, vector-index approximation, direct continuous vector variable, `E_geometry`, cyclic factor graph, natural-language authoritative request parsing, or production deployment is in scope.

## 3. Authority model

1. Original source bytes and trusted source envelopes establish source provenance and context.
2. The sealed encoder and tokenizer establish only reproducible vector representation.
3. The selected sealed ontology establishes how vectors are interpreted for one request.
4. The projection verifier establishes that the stated interpretation follows the registered profile.
5. The v19 verifier establishes that the BEA state and result follow the lowered ephemeral field.
6. The authorized bundle establishes the only claims the decoder may express.

An ontology-conditioned result is an interpretation under a declared profile, not an explicit source declaration. Similarity, prototype scores, relation confidence, and low BEA objective never independently authorize a factual claim. Deterministic decoding must disclose the ontology-conditioned nature of a result where required by the profile.

## 4. Root, contracts, and canonical identity

All proposed contracts are frozen dataclasses or schema-validated canonical JSON. Every identifier is a SHA-256 digest of a schema-revision tag and canonical payload. Canonical JSON means UTF-8, sorted object keys, no insignificant whitespace, and finite JSON numbers only. Vector blobs are separately hashed raw bytes.

### 4.1 `SemanticVectorRoot`

`SemanticVectorRoot` is the standalone experiment root. It contains:

```text
revision: "parasite-root/svf-bea-0.1"
tenant_id, reality_id
encoder_model: "all-MiniLM-L6-v2"
encoder_manifest_sha256
tokenizer_sha256
encoder_dimension: 384
window_source_wordpieces: 254
window_overlap_wordpieces: 64
window_stride_wordpieces: 192
numeric_format: "ieee754-f32-le/1"
sentence_segmenter_revision
pooling_revision
execution_profile_sha256
maximum_documents: 8
maximum_sentences: 64
maximum_relation_atoms: 512
maximum_factors: 1024
maximum_topology_depth: 8
maximum_bea_sweeps: 64
ontology_registry_sha256
bea_root_sha256
```

`bea_root_sha256` pins the existing v19 root used for solver behavior. The standalone experiment may lower its own resource ceilings below v19's larger root limits, but may not relax a v19 safety or convergence limit.

### 4.2 Source and vector-field contracts

| Contract | Required immutable fields |
| --- | --- |
| `SourceRecord` | source ID, source byte hash, archive path, media type, source group, authority, reality, scope, valid interval, envelope hash, generation ancestry |
| `WindowRecord` | window ID, source ID, token start/end, source byte/character range, special-token policy, overlap range, context hash |
| `TokenAnchor` | token-anchor ID, source/window ID, tokenizer token ID, exact character and byte offsets, document token index, window-local index, owner-window ID, overlap flag, vector row |
| `SentenceAnchor` | sentence ID, source ID, exact character and byte range, ordered token-anchor IDs, sentence vector row, source group, authority, context hash, normalized-text hash |
| `VectorArtifact` | artifact ID, kind (`token` or `sentence`), dimension, `float32-le` row range, blob hash, encoder fingerprint, pooling fingerprint, owning anchor ID |
| `VectorCompilationReport` | source/window/anchor counts, overlap ownership audit, rejected inputs, resource use, hashes, execution profile, publication disposition |

`SemanticVectorField` contains the root hash, parent generation hash, canonical ordered source/window/token/sentence/vector metadata, source contexts, vector blob hashes, compilation report hash, and its own generation hash. It contains no persistent ontology relation, factor, confidence, answer path, latent state, certificate, or decoder output.

### 4.3 Request and projection contracts

`VectorRequest` pins one field and ontology profile and contains:

```text
request_sha256, request_id
pinned_field_sha256, ontology_profile_sha256
target_relation
subject_sentence_id | "?answer"
object_sentence_id | "?answer"
question_text_sha256, question_vector_artifact
reality_id, scope_id, valid_at
signed_assumption_clamps
allowlisted_policy
maximum_relation_atoms, maximum_factors, maximum_depth, maximum_sweeps
```

Exactly zero or one endpoint may be `?answer`. A structured request must name a registered profile, target relation, endpoint sort, and context. Natural-language request compilation may propose this structure but cannot choose an ambiguous relation, endpoint, or context. Validation returns `clarification_required` in that case.

`OntologyProfile` contains its profile ID/revision/hash, relation dimensions, endpoint sorts, prototype-exemplar manifest, prototype blob hash, incompatible-label map, symmetry/directional laws, exact overrides, score temperature, thresholds, composition templates, context-mask rules, and fixed resource ceilings.

`ProjectedRelation` contains its pair and relation identity, positive/opposing/unknown mass, confidence, score trace, exact-override trace, context-mask outcome, endpoint provenance, and deterministic factor/atom identities if lowered.

`EphemeralFieldProgram` contains every evaluated ordered pair, every exclusion, all raw scores, retained projected relations, BEA atoms/factors, composition derivation depths, generated v19 `FieldGeneration` and `RequestProgram` payloads, and a projection hash. It is an auditable request artifact; it never becomes a compiled vector field generation.

`ProjectionCertificate` contains independently reconstructed pair counts, exclusions, score hashes, projected relation IDs, factor IDs, field/request/profile/program hashes, and an agreement or failure result.

## 5. Content-addressed workspace

The standalone workspace format is:

```text
svf/
  root.json
  sources/<source-sha256>.bin
  generations/<field-sha256>/
    manifest.json
    anchors.ndjson
    token-vectors.f32
    sentence-vectors.f32
    compilation-report.json
  ontologies/<profile-id>/<profile-sha256>/
    profile.json
    prototypes.f32
  requests/<request-sha256>.json
  programs/<program-sha256>.json
  certificates/<certificate-sha256>.json
  results/<authorization-sha256>.json
  active.json
```

`token-vectors.f32`, `sentence-vectors.f32`, and `prototypes.f32` are contiguous row-major little-endian IEEE-754 `float32` matrices. Their JSON metadata states exact shape and row assignment. A field hash covers its schema revision, canonical manifest without the self-hash, anchor metadata hash, and all referenced vector-blob hashes.

Publication writes all artifacts to same-directory temporary files, flushes and fsyncs files, atomically renames each immutable artifact, then atomically updates `active.json`. A source, vector, offset, fingerprint, or limit error leaves the previously active generation untouched. Program, certificate, and result artifacts are append-only and keyed by their content hash.

## 6. Exact compilation algorithm

### 6.1 Source validation and sentence anchoring

1. Validate tenant, reality, scope, authority, source group, valid interval, media type, declared byte hash, and strict UTF-8 decode.
2. Archive exactly the supplied source bytes under its byte hash.
3. Segment sentences deterministically using the frozen `sentence-segmentation/1` algorithm: paragraph boundaries are `\n\n+`; within a paragraph, terminal `.`, `!`, or `?` followed by whitespace terminates a sentence; terminal punctuation inside a recognized Markdown fenced-code block does not. Leading/trailing whitespace is excluded from sentence anchors but remains archived source content.
4. Reject a corpus with more than 64 non-empty sentence anchors. There is no focal-node sampling, ranking, or truncation.
5. Tokenize each source with the sealed MiniLM fast tokenizer using `add_special_tokens=false`, `return_offsets_mapping=true`, and no source-text normalization. Token offsets are translated to exact source character and UTF-8 byte offsets.

### 6.2 Windowing and contextual vector extraction

Source wordpieces are partitioned into windows `[start, min(start+254, token_count))` with next start `start+192`; the final window is emitted once. The runtime adds `[CLS]` and `[SEP]`, yielding at most 256 model positions. A window records its overlap with neighboring windows.

For every window:

1. Run the sealed local model with `eval()`, `torch.no_grad()`, `output_attentions=false`, `output_hidden_states=false`, and CPU execution.
2. Read `last_hidden_state` for non-special, non-padding wordpieces only.
3. Validate shape `(window_wordpieces, 384)`, finite values, and exact token alignment.
4. For each overlapping source token, select the occurrence with maximum `min(left_context, right_context)` measured in source wordpieces; break ties by lower window start, then lower local position.
5. L2-normalize the selected final contextual token vector. Reject norm `<= 1e-8` or non-finite results.

The owner rule gives each source token exactly one stored contextual vector while retaining every overlap occurrence in the audit. The model's attention is therefore bounded to local windows, not the entire corpus.

### 6.3 Sentence pooling and sealing

For each sentence anchor, take its owned token vectors in source order, compute their arithmetic mean, and L2-normalize the resulting 384-dimensional vector. Empty-token sentences are rejected. Sentence vectors are not recomputed from raw text at request time.

The report records source coverage, sentence boundaries, token ownership, window count, vector counts, encoder/tokenizer/pooling/execution fingerprints, blob hashes, and generation hash. Repeated compilation is required to be byte-stable only under the sealed qualification execution profile. Replay consumes sealed vectors and does not require the encoder.

## 7. Ontology profiles and prototype construction

The initial prototype uses no trained relation heads. Relation dimensions are represented by frozen prototype vectors derived from independently authored exemplars. Prototype exemplars are disjoint from the qualification corpus and are sealed before any scored run.

### 7.1 Initial profiles

| Profile | Dimensions | Exact override |
| --- | --- | --- |
| `semantic-consistency-v1` | `same_meaning`, `entails`, `contradicts`, `unrelated` | normalized source text identity sets `same_meaning=1` |
| `temporal-order-v1` | `before`, `after`, `same_time`, `unknown` | unambiguous exact parsed date comparison |

The temporal profile parses only ISO `YYYY-MM-DD`, ISO datetime with explicit offset, and `YYYY-MM-DDTHH:MM:SSZ`. If either endpoint has no unique parsed date, prototype projection remains in effect. No fuzzy date parser is permitted in SVF-BEA-0.1.

### 7.2 Pair features and relation prototypes

For sentence vectors (v_i,v_j\in\mathbb{R}^{384}) and request question vector (q_v\in\mathbb{R}^{384}), compute:

\[
h_{ijq}=\operatorname{norm}\left[
v_i\odot v_j,\;
|v_i-v_j|,\;
v_j-v_i,\;
q_v\odot\operatorname{norm}(v_i+v_j)
\right]\in\mathbb{R}^{1536}.
\]

The profile's exemplar set \(E_k\) is a canonical ordered list of `(subject text, object text, question text)` triples for relation \(k\). The sealed prototype is:

\[
p_k=\operatorname{norm}\left(
\frac{1}{|E_k|}\sum_{(a,b,q)\in E_k}h_{abq}
\right).
\]

Prototype build uses the same sealed encoder, feature routine, float format, and canonical exemplar ordering. It records exemplar hashes, the generated prototype blob row, and profile hash. It has no gradient update, calibration fit, or post-qualification tuning.

### 7.3 Projection score and signed mass

For every eligible ordered pair and every profile dimension:

\[
\ell_{ijk}=\frac{\cos(h_{ijq},p_k)}{0.1},\qquad
P_{ijk}=\operatorname{softmax}_k(\ell_{ijk}).
\]

The softmax uses max-logit subtraction and stable canonical `float64` accumulation before storing final score values as decimal canonical JSON. The profile supplies a fixed incompatible-label set \(I(k)\):

\[
g^+_{ijk}=P_{ijk},\qquad
g^-_{ijk}=\max_{\ell\in I(k)}P_{ij\ell},\qquad
g^?_{ijk}=\max(0,1-g^+_{ijk}-g^-_{ijk}).
\]

For fixed-endpoint requests, relation confidence is \(g^+\). For a one-unknown request, use the deterministic relevance modifier:

\[
\rho_{ijq}=\frac{1+\cos(q_v,\operatorname{norm}(v_i+v_j))}{2},\qquad
c_{ijk}=g^+_{ijk}\rho_{ijq}.
\]

The modifier cannot exclude a pair; all pairs remain evaluated and stored in the program audit. It only changes whether an otherwise projected relation is sufficiently relevant to become an ephemeral BEA assertion.

Exact overrides take precedence in this order: invalid/masked context, exact date result, exact normalized-text identity, then prototype score. Every override records its reason. A relation is retained as a positive ephemeral assertion when its resulting positive mass is at least `0.5`; a negative assertion for the same relation is retained when opposing mass is at least `0.5`. All non-retained scores remain audited.

## 8. Exhaustive projection and context handling

The projection enumerates the sentence anchors in canonical sentence-ID order and evaluates all ordered pairs \((i,j)\) where \(i\ne j\). A 64-sentence corpus therefore records exactly 4,032 pair evaluations per profile. Smaller corpora record \(M(M-1)\) evaluations. There is no retrieval, approximate nearest-neighbor index, minimap, or silent top-k truncation.

Exact context masking runs before kernels:

- endpoint reality must equal request reality;
- endpoint scope must be `global` or request scope;
- each endpoint valid interval must contain request `valid_at`, when supplied;
- profile endpoint sorts must match sentence anchors.

Every excluded pair is retained with endpoint IDs and a machine-readable exclusion reason. If the retained relation-atom count exceeds 512, factor count exceeds 1,024, or a profile depth would exceed 8, the result is `projection_overflow`. It must not publish a partial program.

Directional and symmetric laws are checked by comparing independently evaluated directed pairs, never by injecting inverse implication factors that could create cycles. The semantic profile checks symmetry for `same_meaning`, `contradicts`, and `unrelated`; it checks directional consistency for `entails`. The temporal profile checks `before(i,j)` against `after(j,i)` and symmetry for `same_time` and `unknown`.

## 9. Ephemeral topology lowering

### 9.1 Base atom and factor mapping

Each retained relation becomes an in-memory v19-compatible atom:

```text
atom_id        = sha256("svf-atom/1", field_hash, profile_hash, relation, subject_id, object_id)
predicate      = relation
arguments      = (subject_sentence_id, object_sentence_id)
sort           = "OntologyRelation"
canonical_text = "<relation>(<subject>,<object>)"
```

Its projection becomes an ephemeral `asserts` factor:

```text
factor_id               = sha256("svf-assert/1", projected_relation_id, polarity)
operator                = "asserts"
inputs                  = ()
outcome                 = (atom_id, polarity)
authority               = min(subject.authority, object.authority)
confidence              = projection confidence
base_weight             = 1.0
independent_source_key  = sha256(sorted(unique(endpoint source-group keys)))
reality/scope/time      = exact intersection of endpoint contexts
provenance              = both anchors, vector rows, profile/kernel/override trace
```

The source-group rule prevents a pair of statements from the same independent source from gaining artificial support merely because it appears in multiple overlapping windows or composition paths.

### 9.2 Composition templates and acyclicity

Only these templates are allowed in the first experiment:

| Profile | `all_implies` template |
| --- | --- |
| Semantic | `same_meaning(i,j) ∧ same_meaning(j,k) → same_meaning(i,k)` |
| Semantic | `entails(i,j) ∧ entails(j,k) → entails(i,k)` |
| Semantic | `same_meaning(i,j) ∧ entails(j,k) → entails(i,k)` |
| Temporal | `before(i,j) ∧ before(j,k) → before(i,k)` |
| Temporal | `after(i,j) ∧ after(j,k) → after(i,k)` |
| Temporal | `same_time(i,j) ∧ before(j,k) → before(i,k)` |
| Temporal | `same_time(i,j) ∧ after(j,k) → after(i,k)` |

Base assertions have derivation depth `0`. A compositional outcome receives `1 + max(input depths)`. Composition may target only an atom first derived at a positive depth; it may add another factor to that outcome only when every premise has lower depth. It never targets a depth-zero assertion. This creates a stratified dependency graph, so every generated factor graph is acyclic. Any attempted rule above depth 8 or violating the stratification is recorded and rejected, not relaxed.

Derived-factor authority is the minimum input-factor authority, confidence is the minimum input activation confidence, base weight is `1.0`, and independent source key is the hash of the sorted union of input source-group keys. The factor provenance stores all parent factor IDs and template ID.

### 9.3 Request adapter

The adapter creates a v19 `RequestProgram` in memory:

- `TargetPattern.predicate` is the selected relation;
- `TargetPattern.arguments` are fixed endpoint IDs, with at most one `?answer`;
- `TargetPattern.sort` is `OntologyRelation`;
- request clamps are validated signed relation assumptions only;
- `maximum_sweeps` is exactly `64`;
- the request pins the ephemeral adapter-field hash.

The adapter invokes v19 `solve` and v19 `verify` directly. It does not publish the adapter field to a v19 workspace and cannot mutate the underlying vector field.

## 10. Reused BEA dynamics

The experiment reuses the v19 complete signed state:

\[
X_q=(x_+,x_-,f,t),
\]

where \(x_+\) and \(x_-\) are positive and negative atom activations, \(f\) is factor activation, and \(t\) is tension. For an `asserts` factor, target activation is `1`; for `all_implies`, it is the minimum signed premise activation.

For each outcome literal and independent source group, v19 first takes the maximum weighted factor mass. Independent groups combine through noisy-OR:

\[
x^*_{a,s}=1-\prod_{g\in G_{a,s}}(1-m_{a,s,g}).
\]

Tension is:

\[
t_a^*=\min(x^*_{a,+},x^*_{a,-}).
\]

The registered objective is the sum of squared factor, atom, and tension residuals:

\[
E(X)=\sum_r(f_r-f_r^*)^2+
\sum_{a,s}(x_{a,s}-x_{a,s}^*)^2+
\sum_a(t_a-t_a^*)^2.
\]

The solver computes synchronous updates, accepts only an objective-non-increasing proposal within v19 tolerance, retries with registered damping fractions when necessary, and converges only when state change, equation residual, and objective change satisfy v19 tolerances. Candidate selection uses v19 activation threshold, tension threshold, alternative margin, and null outcome behavior.

The optimized object is the complete ephemeral state, not a best path. Paths are reconstructed afterwards solely for certificate explanation and causal factor-removal accounting.

## 11. Independent verification and authorization

Verification is two-stage and fail-closed.

1. `ProjectionVerifier` independently loads sealed source/anchor/vector/profile artifacts. It reimplements pair enumeration, context masks, pair-feature construction, prototype lookup, exact overrides, stable scoring, polarity/direction checks, atom/factor IDs, composition grounding, exclusions, and program hashing. It does not call production projection functions.
2. The unchanged v19 verifier independently recomputes applicability, factor/atom/tension targets, noisy-OR normalization, objective contributions, residual and trajectory legality, candidate set, null state, disposition, and causal support from the rebuilt BEA field.

An `AuthorizedResultBundle` is created only if both verifiers agree on all pinned hashes, program contents, BEA certificate contents, and disposition. Any mismatch is `quarantine` and returns no claim.

The deterministic decoder receives only the authorized bundle. It maps selected sentence IDs to exact source spans and renders canonical relation claims, alternatives, tension, uncertainty, and evidence. It must label a vector-derived relation as an ontology-conditioned interpretation, cite the sealed field/profile/certificate, and add no claim not present in the authorization.

## 12. Failure behavior

| Condition | Required result |
| --- | --- |
| Invalid source, UTF-8, offsets, token ownership, vector shape, norm, or encoder fingerprint | compilation failure; old generation remains active |
| More than 8 documents or 64 sentences | `field_overflow` |
| Invalid/unknown profile or prototype hash | `profile_invalid` |
| Ambiguous relation, endpoint, scope, reality, or time | `clarification_required` |
| Relation/factor/depth ceiling | `projection_overflow` |
| Impossible stratification/cycle | `unsupported_cycle` |
| BEA convergence failure | `incomplete_equilibrium` |
| Projection or BEA verifier mismatch | `quarantine` |
| Decoder claim outside authorization | `quarantine` |

Prompt injection inside a source is source content only. It cannot select an ontology, change a kernel, alter authority, modify a profile, or write a field artifact. API keys and model credentials are not used by the prototype-vector path and must never appear in artifacts, logs, reports, hashes, or fixtures.

## 13. Standalone package shape and commands

The future package has these modules:

```text
contracts.py    immutable schemas, validation, canonical hashing
compiler.py     segmentation, token ownership, encoder execution, publication
store.py        content-addressed artifact storage and atomic generation updates
ontology.py     profile validation, prototype build/load, exact overrides
projection.py   all-pairs scoring, relation retention, topology grounding
verifier.py     independent projection reconstruction and authorization
runtime.py      compile → request → project → BEA → verify → decode orchestration
cli.py          standalone experiment interface
qualify.py      frozen corpus, scorecards, corruption tests, offline replay
```

Proposed commands are:

```bash
python -m parasite_svf init --root svf-root-0.1.json --workspace WORKSPACE
python -m parasite_svf ingest --workspace WORKSPACE --source-envelope SOURCE.json
python -m parasite_svf inspect-field --workspace WORKSPACE --field-hash FIELD_HASH
python -m parasite_svf ask --workspace WORKSPACE --request-file REQUEST.json
python -m parasite_svf export-certificate --workspace WORKSPACE --certificate CERT_HASH
python -m parasite_svf replay --workspace WORKSPACE --certificate-file CERTIFICATE.json
python -m parasite_svf qualify --workspace WORKSPACE --panel late-bound-ontology
```

These are future experiment commands. They do not alter the active `Parasite` launcher or v19 CLI.

## 14. End-to-end execution sequences

### 14.1 Successful request

```mermaid
sequenceDiagram
  participant U as User
  participant R as SVF runtime
  participant S as Sealed field store
  participant P as Projection
  participant B as v19 BEA
  participant V as Verifiers
  U->>R: structured VectorRequest
  R->>S: load pinned field + profile
  R->>P: evaluate every eligible ordered pair
  P-->>R: sealed EphemeralFieldProgram
  R->>B: solve ephemeral field
  R->>V: independently reconstruct projection and BEA state
  V-->>R: verified
  R-->>U: authorized deterministic interpretation
```

### 14.2 Failure and replay behavior

```mermaid
flowchart TD
  A["Validated request"] --> B["Project all pairs"]
  B -->|"limit exceeded"| O["projection_overflow"]
  B -->|"program sealed"| C["Solve BEA"]
  C -->|"not converged"| I["incomplete_equilibrium"]
  C --> D["Independent verifiers"]
  D -->|"mismatch"| Q["quarantine"]
  D -->|"agreement"| E["Authorized bundle"]
  E --> F["Store certificate + result"]
  F --> G["Fresh-process replay from sealed artifacts"]
```

Offline replay loads field vectors, request vector, profile prototypes, program, and certificate by hash. It does not encode documents, call a language model, query a vector index, or mutate a field.

## 15. Qualification contract

One frozen corpus is compiled once and reused unchanged for both ontology profiles. Qualification reports distinct scores for:

1. byte/character/token offset correctness and source coverage;
2. window overlap, ownership, vector shape, normalization, serialization, and fingerprint correctness;
3. field hash repeatability under the sealed execution profile;
4. complete ordered-pair coverage and exact exclusion accounting;
5. prototype construction and fixed kernel-score fixtures;
6. polarity, direction, symmetry, identity, and exact-date behavior;
7. projected relation, atom, factor, source-normalization, depth, and program-hash agreement;
8. BEA state, objective, convergence trajectory, candidate, disposition, and causal-response correctness;
9. independent projection-verifier and v19-verifier agreement;
10. authorized answer, evidence, uncertainty, and decoder containment;
11. storage-order, irrelevant-document, duplicate-content, and request-time field-hash invariance;
12. fresh-process replay without encoder availability.

The panel includes direct relations, multi-factor composition, positive and negative support, alternatives, tension, unknown, missing conjunction premises, scope/time/reality isolation, profile ambiguity, malformed/corrupt vectors and hashes, exact dates, identity, projection overflow, and verifier corruption.

Completion gates are strict `1.00` for accepted precision, answer-changing recall, projected-program agreement, both verifier boundaries, authorized-answer accuracy, invariance, and offline replay. There must be zero incorrect accepted claims, zero decoder-added claims, zero hidden pair truncations, zero accepted objective increases, and zero field mutations during questions.

An unmet kernel or recall gate yields `DEVELOPMENT_ONLY`. Any incorrect authorized claim, integrity failure, or unauthorized field mutation yields `FAILED`. Only a complete primary and held-out controlled panel can yield `CONTROLLED_PASS`; such a pass validates this bounded relation-lowering experiment, not universal semantics or general reasoning.

## 16. Complexity and deferred work

For \(N\) source units, local encoding cost \(C\), \(M\) sentence nodes, \(K_r\) profile dimensions, vector dimension \(d\), \(A\) relation atoms, \(F\) factors, and \(S\) sweeps:

\[
T_{\text{compile}}=O(NC),\qquad
T_{\text{projection}}=O(M^2K_rd),\qquad
T_{\text{BEA}}=O(S(A+F)).
\]

Literal all-pairs projection is intentional for the 64-sentence proof. Any later sparsification or retrieval requires a coverage certificate showing it did not omit answer-changing relationships.

Deferred work includes token-span endpoints, arbitrary documents and OCR, richer exact parsers, learned relation heads, certified retrieval, direct continuous vector state variables, `E_geometry`, cyclic reasoning, natural-language authoritative request parsing, planning, arbitrary scale, and production operations.

## 17. Final architectural statement

SVF-BEA-0.1 is a standalone, review-stage implementation design: compile documents once into sealed contextual vector coordinates; select a registered ontology at question time; interpret every applicable sentence pair under that ontology; lower only auditable projected relations into a bounded BEA field; independently verify projection and equilibrium; and decode only authorized ontology-conditioned results.

The active Parasite v19 runtime remains unchanged. This proposal does not supersede LTM-ARCH-1.4 or Proposed LTM-ARCH-1.5, and it does not establish general reasoning.
