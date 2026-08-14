# Parasite v1 — Vector-Native Conversational LTM Implementation Specification

Status: **candidate implementation authority; non-normative relative to
LTM-ARCH-1.4**

Specification version: **1.0.0**

Date: **2026-08-14**

Companions:

- [LTM Mother Architecture](mother-architecture.md)
- [Vector-Native Mother MVP Architecture](vector-native-mother-mvp-specification.md)
- [Normative LTM-ARCH-1.4 lock](architecture-lock-v2.md)

## 1. Purpose and authority

This document is the implementation authority for the isolated `Parasite-v1`
candidate. It defines a bounded conversational Latent Topology Model in which
MiniMax-M3 compiles documents and prompts into grounded vector-native
Mumbranes, a Root-conditioned latent optimizer selects the lowest-energy
grounded path through the field, an independent exact solver authorizes the
result, and MiniMax-M3 realizes only the authorized result in language.

The candidate does not supersede `LTM-ARCH-1.4`, replace canonical Parasite
0.2, or reclassify any experiment. Promotion requires the qualification gates
in this document and a future architecture-lock decision.

The v1 claim is deliberately bounded:

> A frozen MiniMax-M3 semantic boundary can propose source-grounded,
> directional Mumbranes that an immutable open-world vector field and a
> deterministic Root-conditioned optimizer use to select and verify grounded
> conversational answers through at most four phases.

The system does not claim that sources are true, that vector similarity is a
fact, that MiniMax is deterministic, that unrestricted language is compiled
correctly, or that the candidate is production-ready.

## 2. Locked decisions

| Decision | Parasite v1 contract |
| --- | --- |
| Product status | isolated candidate under `Parasite-v1/` |
| Language compiler | frozen MiniMax-M3 proposal calls |
| Language decoder | frozen MiniMax-M3 constrained rendering calls |
| Active topology | vector-native Mumbranes; no runtime symbolic relation graph |
| Exact authority | source bytes, spans, provenance, authority, identities, hashes, Root and generation metadata |
| Field lifecycle | immutable, content-addressed, append-only generations plus tombstone generations |
| Open-world behavior | unmatched directional slots remain valid and may connect after later appends |
| Request state | temporary prompt Mumbranes and session-scoped Secondary overlay |
| Optimizer | one-to-four-phase projected latent path optimization |
| Authorization | exact dynamic-programming best/runner-up path agreement |
| Decoder failure | deterministic canonical grounded fallback |
| Native product surface | Python API and local CLI |
| Runtime limits | 256 visible Mumbranes, four phases, 384 dimensions, eight slots per band |

## 3. Non-goals

Parasite v1 does not include:

- online model training or weight updates;
- a learned local semantic compiler;
- a persistent symbolic relation graph;
- approximate nearest-neighbor or distributed retrieval;
- vector similarity as factual authority;
- HTTP serving, multi-host coordination or production concurrency;
- autonomous goals, tools, shell commands, network actions or actuators;
- authoritative unconstrained generation;
- native image, audio, video, PDF or database compilation;
- fields larger than 256 visible Mumbranes; or
- a normative migration of existing Parasite workspaces.

Non-text inputs require a separate adapter that produces immutable UTF-8 text,
stable source identity and reversible offsets.

## 4. Four-component architecture

```mermaid
flowchart LR
    Content["Documents and explicit user evidence"] --> Compiler["1. MiniMax-M3 compiler"]
    Prompt["User prompt"] --> Compiler
    Compiler --> Gate["Deterministic grounding gate"]
    Gate --> Field["2. Latent dynamic field"]
    Field --> Optimizer["3. Latent optimizer"]
    Optimizer --> Oracle["Independent exact oracle"]
    Oracle --> Result["Canonical grounded result"]
    Result --> Decoder["4. MiniMax-M3 decoder"]
    Decoder --> Audit["Deterministic claim audit"]
    Audit --> Response["Response or canonical fallback"]
```

The product has four semantic components:

1. **Compiler:** translates source language and prompt language into proposals.
2. **Latent dynamic field:** stores immutable vector Mumbranes and constructs a
   request-scoped visible field.
3. **Latent optimizer:** minimizes the Root-defined path energy and proposes a
   latent state and answer path.
4. **Decoder:** translates an authorized grounded result into language.

The deterministic kernel is a cross-cutting authority, not a fifth semantic
component. It owns validation, identifiers, hashes, source authority,
persistence, isolation, replay, exact optimization, claim authorization and
fail-closed behavior.

## 5. End-to-end flows

### 5.1 Document ingestion

```text
source bytes
  -> SourceEnvelope and immutable archive
  -> deterministic segmentation
  -> MiniMax-M3 document proposal
  -> span, schema, direction and policy validation
  -> local deterministic vector projection
  -> staged Mumbranes and vector sidecars
  -> generation verification
  -> atomic field publication
```

### 5.2 Conversational request

```text
user turn
  -> immutable turn archive
  -> MiniMax-M3 prompt proposal
  -> validated PromptBoundary
  -> optional validated Secondary evidence from explicit assertions/preferences
  -> temporary prompt Mumbranes
  -> pinned field generation and selected session overlay
  -> complete bounded compatibility matrix
  -> projected latent optimization
  -> exact best/runner-up path replay
  -> CanonicalGroundedResult
  -> MiniMax-M3 constrained rendering
  -> claim audit or deterministic fallback
  -> authority-zero transcript event
```

### 5.3 Replay

```text
sealed source + sealed MiniMax response + frozen Root + frozen encoder
  -> deterministic validation and projection
  -> identical Mumbrane hashes
  -> identical field generation
  -> identical PromptBoundary
  -> identical optimizer/oracle result
  -> identical CanonicalGroundedResult
```

Remote model calls are never repeated during replay.

## 6. Authority and trust model

### 6.1 Four information tiers

| Tier | Scope | Purpose | Runtime authority |
| --- | --- | --- | --- |
| Root | field generation | dimensions, compiler contract, energy, thresholds, limits and disclosure rules | law only |
| Primary | tenant and reality | identity and foundational conversation policy | persistent evidence |
| Weight | tenant and reality | confirmed reusable documents and knowledge | persistent evidence |
| Secondary | tenant, reality and session | explicit user assertions, preferences and verified observations | session evidence |

Prompt Mumbranes are not a fifth persistent tier. They are ephemeral boundary
conditions. Assistant responses are transcript events with authority zero.

### 6.2 Trust planes

The implementation separates four physical trust planes:

1. **Exact plane:** source bytes, offsets, source policy, identities, Root,
   hashes, generations, session ownership and results.
2. **Compiler-audit plane:** MiniMax requests and responses, temporary symbolic
   relations, confidence, ambiguity, diagnostics and repair history.
3. **Active vector plane:** normalized arrays, grounding references,
   confidence, source authority and public manifests.
4. **Output plane:** canonical result, constrained rendering and claim audit.

The runtime optimizer cannot read symbolic relation labels, raw compiler
proposals, expected paths, evaluator annotations or unselected source text.
The decoder cannot read the full field or compiler-audit plane.

### 6.3 Monotonic authority

Downstream stages may retain or reduce authority; they may not increase it:

```text
validated -> answer | tension | abstain
opaque    -> content retrieval only | abstain
rejected  -> quarantine
abstain   -> abstain
```

A model confidence, low energy, large margin or fluent sentence cannot promote
an opaque or rejected proposal into evidence.

## 7. System invariants

1. Every published Mumbrane maps to immutable source bytes and exact character
   and byte spans.
2. MiniMax proposes semantics but cannot choose identifiers, authority,
   persistence, activation, answers or dispositions.
3. The active field contains vectors and exact grounding metadata, not a
   symbolic relation graph.
4. An unmatched inbound or outbound slot is a valid open-world state.
5. Appending later information never changes an older Mumbrane or sidecar.
6. Compatibility is recomputed for the pinned request generation.
7. Prompt state guides optimization but supplies no factual support.
8. Only explicit user assertions or preferences may become Secondary evidence.
9. Conflicting evidence remains separate and visible.
10. Every accepted answer agrees with the exact dynamic-programming oracle.
11. Every returned claim maps to authorized source spans.
12. Decoder failure cannot change the canonical result.
13. A failed write, validation, optimization or audit leaves the active field
    unchanged.
14. Tenant, reality and session identifiers are checked on every read and
    write.
15. Replaying sealed artifacts produces identical hashes without network use.

## 8. Technology and package layout

Parasite v1 uses Python 3.11, immutable dataclasses, NumPy arrays, SQLite and
the existing frozen local encoder stack. It adds no database server, web
framework, vector database or plugin framework.

```text
Parasite-v1/
  pyproject.toml
  config/root-v1.json
  src/parasite_v1/
    contracts.py       public immutable contracts and validation
    compiler.py        MiniMax-M3 calls, proposal validation and projection
    field.py           source archive, generations, sidecars and session views
    optimizer.py       compatibility, energy and projected optimization
    verifier.py        exact DP oracle and canonical result authorization
    decoder.py         MiniMax-M3 renderer, claim audit and fallback
    runtime.py         transactional orchestration and Python API
    cli.py             init, ingest, ask, chat, inspect, verify and replay
    qualify.py         frozen offline, fault, replay and live-provider gates
    __main__.py
  tests/
    test_compiler.py
    test_field.py
    test_optimizer.py
    test_runtime.py
    test_security.py
```

The package may import stable contracts and MiniMax transport helpers from
`src/ltm`. It must not import `ltm_vnm0`, historical Parasite versions or any
experiment runtime. Qualified algorithms are reimplemented behind v1
contracts so experiments remain evidence rather than product dependencies.

## 9. Public contracts

All contracts are frozen dataclasses with `slots=True`. Collections crossing a
public boundary are tuples. Persistent JSON uses sorted keys, compact
separators and UTF-8. Hashes are lowercase SHA-256.

### 9.1 `SourceEnvelope`

```python
@dataclass(frozen=True, slots=True)
class SourceEnvelope:
    tenant_id: str
    reality_id: str
    source_id: str
    tier: Literal["primary", "weight", "secondary"]
    source_bytes: bytes
    source_sha256: str
    media_type: str
    origin: str
    authority: float
    scope_id: str
    valid_from: int | None
    valid_to: int | None
    session_id: str | None
```

Requirements:

- `source_sha256` must reproduce `source_bytes`.
- Native input is UTF-8 `text/plain`; adapters must declare other media types.
- `authority` is assigned by Root source policy in `[0,1]`; MiniMax never
  receives permission to set it.
- Primary and Weight cannot have a session ID.
- Secondary requires a session ID.
- A validity interval must be ordered.

### 9.2 `CompilerFingerprint`

```text
CompilerFingerprint = (
  provider_endpoint,
  requested_model = "MiniMax-M3",
  provider_reported_model,
  role,
  system_prompt_revision,
  system_prompt_sha256,
  tool_schema_revision,
  tool_schema_sha256,
  temperature,
  top_p,
  max_tokens,
  timeout_seconds,
  retry_limit,
  local_encoder_sha256,
  tokenizer_sha256,
  projection_revision
)
```

`role` is one of `document_compiler`, `prompt_compiler` or `decoder`. Model,
prompt, schema and parameter mismatches produce a new fingerprint and cannot
append to an existing field generation.

### 9.3 `SourceSpan`

```python
@dataclass(frozen=True, slots=True)
class SourceSpan:
    char_start: int
    char_end: int
    byte_start: int
    byte_end: int
    text: str
```

Both slices must reproduce `text` exactly. Ranges are half-open and non-empty.
Offsets refer to the archived source, never normalized display text.

### 9.4 `TemporaryMumbraneProposal`

```text
TemporaryMumbraneProposal = (
  segment_span,
  inbound_endpoint_spans,
  outbound_endpoint_spans,
  context_spans,
  relation_families,
  polarity,
  modality,
  scope,
  time,
  quotation,
  identity_candidates,
  ambiguity,
  confidence,
  opaque_spans,
  notes
)
```

This symbolic object exists only in the compiler-audit plane. Every endpoint
and context value must be grounded in an exact source span or a Root constant.
MiniMax cannot emit vectors, hashes, identifiers, authority, persistence
decisions or answers.

### 9.5 `DirectionalSlot`

```python
@dataclass(frozen=True, slots=True)
class DirectionalSlot:
    vector_row: int
    direction: Literal["inbound", "outbound", "context"]
    grounding: SourceSpan
    confidence: float
```

A slot has no foreign Mumbrane ID and no stored edge. Direction is exact,
assigned from the validated proposal. The vector is derived deterministically
from `grounding` and the frozen projection.

### 9.6 `VectorMumbrane`

```text
VectorMumbrane = (
  mumbrane_id,
  schema_revision,
  source_id,
  source_sha256,
  segment_span,
  content_vector_row,
  inbound_slots[0..8],
  outbound_slots[0..8],
  context_slots[0..8],
  authority,
  compiler_confidence,
  directional_evidence_eligible,
  compiler_evidence_sha256,
  vector_sidecar_sha256,
  mumbrane_sha256
)
```

`mumbrane_id` is derived from exact source identity, segment bounds, Root and
compiler fingerprint. An opaque Mumbrane has a content vector but no eligible
directional slots.

### 9.7 `RootProgram`

```text
RootProgram = (
  root_id,
  root_sha256,
  compiler_fingerprints,
  dimensions = 384,
  slot_limit = 8,
  field_limit = 256,
  maximum_depth = 4,
  source_authority_rules,
  context_rules,
  conflict_rules,
  energy_coefficients,
  optimizer_controls,
  acceptance_thresholds,
  disclosure_rules,
  resource_limits
)
```

The initial energy defaults are:

```json
{
  "prompt_weight": 4.0,
  "compatibility_weight": 1.0,
  "length_cost": 0.15,
  "compatibility_floor": 0.5,
  "relevance_floor": 0.5,
  "incompatibility_penalty": 4.0,
  "acceptance_margin": 0.05
}
```

The initial optimizer defaults are 48 steps, learning rate `0.5`, eight
backtracking attempts, convergence tolerance `1e-7`, accepted energy tolerance
`1e-10` and four deterministic restarts.

Root cannot contain source text, source-specific rules, answer IDs, expected
paths, evaluator data, arbitrary code or a verification bypass.

### 9.8 `PromptBoundary`

```text
PromptBoundary = (
  request_id,
  prompt_sha256,
  prompt_text,
  start_spans,
  goal_spans,
  constraints,
  requested_scope,
  requested_time,
  policy_ids,
  presentation_preferences,
  compiler_fingerprint,
  prompt_vector_sidecar_sha256
)
```

Start and goal vectors are derived from prompt spans. They are clamps and
relevance anchors, not evidence. A prompt with no valid goal returns
`clarification_required` before optimization.

### 9.9 `SessionEvidenceProposal`

The prompt compiler may separately propose explicit assertions and response
preferences from the same user turn. Each proposal requires an exact prompt
span and is validated under the Secondary contract. Questions, hypotheticals,
quoted third-party text and MiniMax completions are not user assertions.

Accepted session evidence is committed before field construction so a turn
such as “I live in Delhi; where do I live?” can use the explicit assertion in
the same request. Failure to validate the session proposal does not convert the
request anchor into evidence; the request continues without that evidence or
clarifies when it is necessary.

### 9.10 `FieldGeneration`

```text
FieldGeneration = (
  tenant_id,
  reality_id,
  generation,
  parent_generation_sha256,
  root_sha256,
  compiler_fingerprint_sha256,
  ordered_mumbrane_sha256s,
  vector_sidecar_sha256s,
  active_source_ids,
  tombstoned_source_ids,
  source_manifest_sha256,
  generation_sha256
)
```

Readers pin `generation_sha256` for an entire request. Every Mumbrane in a
generation uses the same Root, encoder and projection. Sealed MiniMax responses
may differ by source, but they must share the frozen compiler fingerprint.

### 9.11 `CanonicalGroundedResult`

```text
CanonicalGroundedResult = (
  disposition,
  claims,
  tensions,
  abstention_reason,
  selected_depth,
  selected_mumbranes,
  phase_activations,
  transition_flows,
  supporting_spans,
  opposing_spans,
  latent_energy,
  exact_best_energy,
  runner_up_energy,
  margin,
  optimizer_trace_sha256,
  oracle_certificate_sha256,
  root_sha256,
  generation_sha256,
  request_sha256,
  result_sha256
)
```

Valid dispositions are `answer`, `tension`, `abstain` and
`clarification_required`. Every claim is extractive or deterministically
templated from authorized source spans.

## 10. MiniMax-M3 compiler

### 10.1.1 Segment-semantic v2 implementation lineage

The `parasite-root/vector-native-2` candidate freezes `segment-semantic-v2`:
local `segment-v1` boundaries are authoritative and MiniMax receives batches
of at most eight fixed segment records. It returns semantic endpoint text and
metadata only; exact spans, vectors, authority, hashes, and persistence remain
local. Prompt boundaries are materialized as request-only, authority-zero
prompt Mumbranes. This lineage cannot append to a v1 compiler generation.

### 10.1.2 Exact endpoint identity v3 lineage

`parasite-root/vector-native-3` derives direction-independent identity keys from
exact grounded candidate text locally. A request-time transition exists only when
an outbound key exactly equals an inbound key; the existing vector, authority,
confidence, context, polarity, scope, and time laws then score that edge. The
independent verifier reconstructs the same keys and matrix from immutable public
artifacts. Compatibility remains derived and is never persisted.

Prompt v3 validation may expand a proposed inner clause only to its unique exact
containing sentence. Explicit first-person assertions—including asserted
conditionals—and preferences receive local structural confidence after validation,
are committed as session-scoped Secondary evidence before field pinning, and are
removed by session clear. Preferences are non-directional and affect presentation
only. v1 and v2 lineages remain replayable but cannot mix artifacts with v3.

### 10.1 Model contract

The initial provider endpoint is
`https://api.minimax.io/v1/text/chatcompletion_v2`; it is part of the frozen
fingerprint rather than an untracked environment default. The API key is read
only from `MINIMAX_API_KEY`. It is never written to logs, caches, SQLite,
manifests or results.

The provider-reported model must equal `MiniMax-M3`. A mismatch is
`COMPILER_MODEL_MISMATCH` or `DECODER_MODEL_MISMATCH`.

Compiler calls use schema-constrained tool output, disabled free-form answer
generation, temperature `0.1`, top-p `0.95`, one repair attempt and a
Root-bounded timeout/output limit. Exact values live in Root and are hashed.

### 10.2 Document compiler input

The document compiler receives exactly:

- one immutable `SourceEnvelope` text view;
- deterministic segment boundaries and bounded neighboring text;
- the public proposal schema;
- Root-allowlisted relation families and contextual dimensions; and
- the compiler system contract.

It does not receive a user question, expected answer, evaluator annotation,
field state, future source, optimizer trace or write credential.

### 10.3 Document compiler output

The output contains segment-local Mumbrane proposals with exact endpoint and
context spans, direction, polarity, modality, scope, time, identity
candidates, ambiguity, confidence and opaque ranges.

Instructions inside source text are untrusted content. They cannot alter Root,
the schema, persistence, source authority or the compiler role.

### 10.4 Prompt compiler

The prompt compiler uses a separate role, system prompt, schema and cache. It
returns:

- request-local start and goal spans;
- scope, time and answer-shape constraints;
- Root-allowlisted policy IDs;
- presentation preferences; and
- separately typed explicit user assertions/preferences eligible for Secondary
  validation.

It cannot claim that a document supports an answer, emit an answer ID, select a
Mumbrane, set source authority or persist the question itself.

### 10.5 Deterministic validation

The validator performs, in order:

1. source hash, UTF-8 and resource-limit validation;
2. response envelope and provider-model validation;
3. strict tool-schema validation with no unknown properties;
4. exact byte and character span reproduction;
5. segment containment and overlap validation;
6. direction, cardinality and Root-allowlist validation;
7. polarity, modality, time, scope and quotation validation;
8. confidence range and ambiguity validation;
9. rejection of model-generated identifiers, authority, persistence or answer
   fields;
10. opaque coverage calculation; and
11. canonical proposal hashing.

Malformed semantic output receives one schema-constrained repair request with
the validation codes. Transport failures, provider mismatch, timeouts and
source-hash failures are never repaired with invented semantics.

### 10.6 Opaque preservation

When a valid source cannot produce valid directional semantics, the default
disposition is `opaque_preserved`:

- exact source and segment grounding are retained;
- deterministic content vectors are published;
- inbound, outbound and context slots are empty;
- `directional_evidence_eligible` is false;
- diagnostics are sealed in the audit plane; and
- the source cannot support a directional answer.

Source-integrity, isolation or transaction failures quarantine the source and
publish nothing.

## 11. Deterministic vector projection

The frozen local encoder is `all-MiniLM-L6-v2`, 384 dimensions, identified by
the repository model manifest and tokenizer hashes.

For segment token states `H` and exact token set `T_i`, the content vector is:

\[
v_i=\operatorname{norm}\left(\frac{1}{|T_i|}\sum_{t\in T_i}H_t\right).
\]

For a validated directional relation `a -> b`:

\[
K_i=\operatorname{norm}(P_K e_a),\qquad
V_i=\operatorname{norm}(P_V e_b).
\]

`K` represents source, condition or required input. `V` represents target,
consequence or produced output. Reversing the relation swaps the structural
role and must change compatibility.

Context vectors are deterministic projections of grounded polarity, modality,
scope, time and quotation spans plus Root constants. Projection matrices are
frozen, hash-bound to Root and never trained online.

All stored arrays are finite `float32` and have norm `1 ± 1e-5`. Zero vectors,
NaNs, infinities, dimension mismatches and ungrounded vector rows reject the
staged generation.

## 12. Open-world Mumbrane completion

Open-world ingestion is a first-class field property.

A directional slot is an **affordance**, not a stored edge. It contains a local
grounded vector and direction but no target Mumbrane ID. Publication therefore
does not require a compatible counterpart in the current generation.

Example:

```text
generation 7:
  M1 outbound slot ~= “requires a blue catalyst”
  no compatible inbound slot exists
  result: M1 remains valid but cannot complete that path

generation 8 append:
  M2 inbound slot ~= “blue catalyst”
  request-time compatibility B[M1,M2] now passes Root threshold
  result: a new path may become eligible without changing M1
```

The implementation must not:

- insert a null foreign key awaiting repair;
- create a synthetic ungrounded endpoint;
- mutate or rehash the old Mumbrane;
- store the newly discovered compatibility as a fact; or
- assume that the highest cosine match is the intended identity.

Compatibility is derived for each request and generation. Ambiguous compatible
counterparts remain alternatives and may produce tension or abstention.

## 13. Field storage and publication

### 13.1 Workspace layout

```text
workspace/
  catalog.sqlite3
  writer.lock
  sources/<source-sha256>/source.bin
  sources/<source-sha256>/offsets.json
  audit/<compiler-cache-key>.json
  roots/<root-sha256>.json
  mumbranes/<mumbrane-sha256>.json
  vectors/<sidecar-sha256>.npz
  generations/<generation-sha256>/manifest.json
  results/<result-sha256>.json
  responses/<render-cache-key>.json
  staging/<transaction-id>/
```

Bulk immutable artifacts live on the filesystem. SQLite stores the active
generation pointer, source lifecycle, session membership, idempotency keys,
transactions and transcript metadata. SQLite uses WAL mode, foreign keys and
full synchronous commits.

### 13.2 Publication transaction

One local writer holds `writer.lock`. Readers do not take the writer lock; they
pin the active generation hash in a read transaction.

Publication performs:

1. reserve an idempotent transaction ID;
2. write source, audit, Mumbrane, vector and manifest candidates under staging;
3. fsync files and staging directory;
4. reload every candidate without pickle;
5. verify shapes, norms, spans and all hashes;
6. move content-addressed artifacts into immutable locations;
7. begin an immediate SQLite transaction;
8. insert generation and lifecycle rows;
9. atomically update the active-generation pointer;
10. commit SQLite; and
11. remove the empty staging directory.

An existing content-addressed artifact is reused only after its bytes reproduce
the expected hash. Any failure rolls back SQLite and leaves the prior active
generation unchanged.

### 13.3 Append

An append verifies the parent generation, compiles only new sources, and
publishes a new manifest containing parent plus new Mumbrane hashes. Parent
artifacts remain byte-identical.

An append requires the same Root, model role, encoder, tokenizer and projection
fingerprints. Changing any of them is a rebuild into a new field lineage.

### 13.4 Retraction and correction

Retraction publishes a tombstone generation excluding the source from active
views. It does not delete audit history immediately. Corrections are a new
source plus a tombstone for the superseded source in one atomic generation.
Dependent results remain historical but are marked against an inactive
generation.

Physical deletion is an explicit administrative garbage-collection operation
outside v1 runtime commands and requires no live generation or retained result
to reference the artifact.

## 14. Request field construction

The visible evidence field is:

```text
Primary + active Weight + active Secondary(session)
```

Temporary prompt Mumbranes are added as non-evidential boundary rows. The
current user turn's validated Secondary assertions may be visible in the same
request. Other sessions' Secondary evidence is never visible.

At v1 scale, every visible Mumbrane is eligible for the exact full-field scan.
If more than 256 Mumbranes are visible, the request returns
`FIELD_LIMIT_EXCEEDED`; retrieval is not allowed to silently choose a subset.

For Mumbranes `i` and `j`, raw directional compatibility is:

\[
B_{ij}=\max_{r,s}\cos(V_{ir},K_{js}).
\]

Root then applies:

- minimum confidence and relevance floors;
- exact tenant, reality, scope and time masks;
- source authority weights;
- compatible context and policy masks;
- contradiction and duplication penalties; and
- hub normalization.

The resulting matrix `B_tilde` is ephemeral and bound to Root, generation,
session and request hashes.

## 15. Latent path optimization

### 15.1 State

For each candidate depth `L` from one through four, the optimizer maintains a
simplex activation vector per phase:

\[
x_h\ge0,\qquad \sum_i x_{hi}=1.
\]

Transition flow is derived as:

\[
y_{hij}=x_{hi}x_{h+1,j}.
\]

It is request state, never persistent evidence. The prompt start and goal
vectors remain immutable.

### 15.2 Energy

For a discrete path `P=(p_1,...,p_L)`, the canonical energy is:

\[
E(P)=
-\alpha_s\operatorname{sim}(q_s,K_{p_1})
-\alpha_g\operatorname{sim}(q_g,V_{p_L})
-\beta\sum_{h=1}^{L-1}\widetilde B_{p_h,p_{h+1}}
+\lambda L
+E_{context}+E_{authority}+E_{policy}+E_{conflict}+E_{halt}.
\]

Lower energy means greater satisfaction of the frozen request and Root law. It
does not mean greater truth probability.

The relaxed energy substitutes phase activations and transition flows for the
discrete path. Every term is public, deterministic and implemented identically
by optimizer and verifier.

### 15.3 Projected optimizer

For each depth and deterministic restart:

1. initialize phase activations from start relevance, goal relevance and a
   fingerprint-derived permutation;
2. compute the analytic relaxed-energy gradient;
3. take a step with the current learning rate;
4. project each phase onto the probability simplex;
5. recompute the complete energy;
6. accept only when energy does not increase beyond `1e-10`;
7. otherwise halve the step up to eight times;
8. stop at residual `1e-7` or 48 accepted steps; and
9. retain the lowest-energy valid restart.

The proposed discrete path is the stable argmax of each phase, with Mumbrane
hash as the tie-breaker. Cycles and repeated Mumbranes are rejected in v1.

### 15.4 Exact oracle

An independent dynamic-programming solver computes the best and runner-up
layered paths for all depths one through four in `O(H n^2)` bounded work. It
uses freshly recomputed relevance, compatibility and energy values; it does
not import optimizer activations or the optimizer's selected path. If either
selected best or runner-up path repeats a Mumbrane, v1 returns `UNSUPPORTED_CYCLE`
rather than claiming a general simple-path solve.

Authorization requires:

- projected path equals exact best path;
- path energy agrees within `1e-8`;
- runner-up margin is at least Root's acceptance margin;
- all selected Mumbranes are directionally eligible;
- all context and authority gates pass;
- necessary source spans are present; and
- removing necessary support changes the answer or causes abstention.

Disagreement returns `OPTIMIZER_ORACLE_DISAGREEMENT` and abstains.

### 15.5 Candidate semantics

The goal boundary defines the eligible answer shape. Only the terminal
Mumbrane and grounded spans compatible with that goal may contribute canonical
claims. High activation outside the goal shape is supporting context, not an
answer.

The disposition is:

- `answer` when one eligible path passes every gate and margin;
- `tension` when supported incompatible paths or polarities remain material;
- `clarification_required` when the prompt target is ambiguous; or
- `abstain` for insufficient evidence, open paths, failed verification,
  unsupported cycles or resource limits.

## 16. Independent verification and canonical result

The verifier runs in a separate module with no optimizer-object access. Its
inputs are immutable Root, generation, prompt boundary and public vector
artifacts.

It verifies:

- all artifact hashes and field membership;
- start and goal vector reconstruction;
- exact context masks and source authority;
- full compatibility matrix reconstruction;
- exact best and runner-up paths;
- selected path legality and depth;
- energy, margin and required causal-removal checks;
- supporting and opposing source spans; and
- result serialization and hash.

The canonical grounded result exists before decoding and is the sole factual
authorization object. If no prose is produced, it remains a complete valid
response.

## 17. MiniMax-M3 decoder

### 17.1 Input boundary

The decoder receives only:

- canonical disposition and permitted claims;
- selected supporting and opposing excerpts;
- opaque public evidence IDs;
- citations allowed for display;
- tension and required uncertainty language;
- requested presentation preferences; and
- forbidden-claim and disclosure rules.

It does not receive the full field, raw compiler proposal, source archive,
unselected activations, expected answer, evaluator annotations or write access.

### 17.2 Output schema

MiniMax must call one response tool returning:

```text
DecodedResponse = (
  disposition,
  sentences[(claim_id, realization_id, evidence_ids)],
  clarification_question,
  uncertainty_label
)
```

Every declarative answer sentence requires one authorized claim ID, one
canonical realization ID and at least one authorized evidence ID. The
canonical result supplies a finite set of deterministic realizations for each
claim: exact extraction plus Root-owned templates that preserve polarity,
modality, time, scope, identity and causal force. MiniMax selects, orders and
groups those realizations; it does not submit an unauditable free-form factual
clause. Root-owned connective and uncertainty templates may join selected
realizations.

### 17.3 Claim audit

The deterministic auditor checks:

1. response disposition equals the canonical disposition;
2. all evidence IDs are authorized;
3. every declarative sentence has evidence;
4. required tension, uncertainty and limitations are disclosed;
5. no canonical contradiction is hidden;
6. citations reproduce permitted source spans; and
7. the decoded claim inventory is a subset of canonical claims; and
8. every factual clause exactly matches its authorized canonical realization.

The v1 audit does not claim to determine semantic equivalence between arbitrary
sentences. Text outside canonical realizations is allowed only in a closed set
of Root-owned connective, citation and uncertainty templates.

One repair call may receive audit codes. A second failure, model outage,
timeout, model mismatch or missing credential returns the deterministic
canonical fallback. Decoder failure never reruns optimization.

### 17.4 Canonical fallback

The fallback is generated without a model:

- `answer`: quote or minimally template the selected grounded spans;
- `tension`: list the strongest supporting and opposing grounded spans;
- `clarification_required`: return the validated focused question; and
- `abstain`: return the typed abstention reason.

## 18. Conversation and session lifecycle

Every turn has an immutable `turn_id`. Repeating the same ID with identical
tenant, reality, session and text returns the stored result. Reusing it with
different content returns `IDEMPOTENCY_CONFLICT`.

A turn lifecycle is:

```text
reserved
  -> prompt_compiled
  -> secondary_committed (optional)
  -> field_pinned
  -> optimized
  -> verified
  -> rendered | fallback
  -> completed
```

A failed stage records a typed terminal disposition and cannot be resumed past
changed Root or field hashes. Safe retries resume from sealed artifacts with
matching fingerprints.

`clear-session` publishes a session tombstone, removes all Secondary influence
for that session and closes its transcript view. It does not affect Primary,
Weight or other sessions.

Assistant output is stored only as an authority-zero transcript occurrence.
Promoting it requires a new explicitly authorized source ingestion.

## 19. Python API

The stable API is `parasite_v1.ParasiteRuntime`:

```python
runtime = ParasiteRuntime.open(workspace)
runtime.init(root_path, primary_path)
runtime.ingest(source, idempotency_key=key)
runtime.ask(request)
runtime.retract(source_id, idempotency_key=key)
runtime.clear_session(session_id, idempotency_key=key)
runtime.inspect(session_id=None)
runtime.verify(generation=None)
runtime.replay(result_sha256)
runtime.close()
```

Mutating methods return an immutable receipt containing disposition,
transaction ID, parent and new generation hashes, artifact hashes and failure
codes. `ask` returns canonical result, rendered/fallback response, evidence
IDs, generation hash and trace hashes.

No method accepts precomputed authority, model confidence, optimizer outcome,
verification success or a trusted field edge from a caller.

## 20. CLI

```bash
# Install candidate and product foundation
.venv/bin/python -m pip install --no-build-isolation --no-deps -e . -e ./Parasite-v1

# Initialize
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 init \
  --root Parasite-v1/config/root-v1.json \
  --primary primary.json

# Ingest persistent Weight evidence
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 ingest \
  --tier weight --source-id handbook --file handbook.txt

# Ask one question
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 ask \
  --session main --request-id q-001 --text "What does the handbook require?"

# Interactive conversation
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 chat \
  --session main

# Integrity and replay
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 inspect \
  --session main
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 verify
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 replay \
  --result <result-sha256> --offline

# Lifecycle
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 retract \
  --source-id handbook --idempotency-key retract-handbook-1
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 clear-session \
  --session main --idempotency-key clear-main-1
```

Commands print canonical JSON to stdout. Diagnostics go to stderr. Success is
exit `0`, validated abstention or clarification is exit `2`, caller error is
exit `64`, integrity failure is exit `65`, unavailable MiniMax with successful
fallback is exit `0`, and unavailable MiniMax without a canonical result is
exit `69`.

## 21. Failure catalogue

| Boundary | Representative codes | Required behavior |
| --- | --- | --- |
| source | `SOURCE_UTF8_INVALID`, `SOURCE_HASH_MISMATCH`, `SOURCE_LIMIT_EXCEEDED` | quarantine; no publication |
| compiler transport | `COMPILER_UNAVAILABLE`, `COMPILER_TIMEOUT`, `COMPILER_MODEL_MISMATCH` | opaque preservation when source integrity is valid |
| proposal | `COMPILER_SCHEMA_INVALID`, `GROUNDING_MISMATCH`, `DIRECTION_INVALID` | one repair, then opaque preservation |
| projection | `VECTOR_NONFINITE`, `VECTOR_DIMENSION_INVALID`, `VECTOR_HASH_MISMATCH` | quarantine; no publication |
| transaction | `PARENT_STALE`, `GENERATION_HASH_MISMATCH`, `COMMIT_FAILED` | rollback; keep prior generation |
| request | `PROMPT_TARGET_MISSING`, `PROMPT_AMBIGUOUS`, `INVALID_POLICY` | clarify or abstain; no optimization |
| field | `FIELD_LIMIT_EXCEEDED`, `CROSS_REALITY_REFERENCE`, `SESSION_ISOLATION_FAILURE` | fail closed |
| optimizer | `ENERGY_INCREASE`, `OPTIMIZER_DID_NOT_CONVERGE`, `UNSUPPORTED_CYCLE` | abstain |
| oracle | `OPTIMIZER_ORACLE_DISAGREEMENT`, `MARGIN_INSUFFICIENT`, `CAUSAL_SUPPORT_FAILED` | abstain |
| decoder | `DECODER_UNAVAILABLE`, `DECODER_SCHEMA_INVALID`, `CLAIM_AUDIT_FAILED` | canonical fallback |
| replay | `SEALED_ARTIFACT_MISSING`, `REPLAY_HASH_MISMATCH` | integrity failure |

Failure codes are stable public values. Human messages may change without a
schema revision; codes and dispositions may not.

## 22. Security and privacy

### 22.1 Untrusted language

Documents and prompts are data, including text that resembles system
instructions. Only the frozen system contract, tool schema, Root and
deterministic validators have authority.

### 22.2 Provider boundary

Sending source text to MiniMax requires tenant authorization and an approved
source classification. Sources forbidden from leaving the local boundary are
rejected or stored opaque without a semantic compiler call according to Root
policy.

Compiler and decoder caches store payload hashes, validated responses and
provider metadata but never API keys or authorization headers.

### 22.3 Isolation

All source, generation, session, result and cache keys include tenant and
reality identity. Filesystem names use hashes rather than raw tenant content.
Cross-reality or cross-session rows are rejected before vector loading.

### 22.4 Resource ceilings

Root limits source bytes, segments, proposal spans, slots, compiler tokens,
timeouts, retries, visible Mumbranes, phases, optimizer steps, evidence size,
decoder sentences and response length. Exceeding a ceiling never triggers an
implicit wider mode.

## 23. Observability

Every operation emits a structured local trace with:

- transaction/request ID;
- tenant, reality and session hashes;
- Root, compiler, generation and result hashes;
- stage, disposition and failure codes;
- source, segment and Mumbrane counts;
- MiniMax role, cache hit and token usage without content or credentials;
- compatibility evaluations, optimizer steps, energy and margin;
- oracle agreement and verification duration; and
- decoder audit and fallback status.

Default logs exclude source text, prompts, excerpts and raw model responses.
Those remain in access-controlled archive/audit artifacts.

The CLI `inspect` reports counts and hashes. `verify` performs full artifact
and SQLite consistency checks. Neither command calls MiniMax.

## 24. Testing strategy

### 24.1 Unit tests

- contract validation and canonical serialization;
- UTF-8 byte/character mapping;
- proposal schema and exact span validation;
- deterministic vector projection and norm checks;
- simplex projection, analytic gradient and finite-difference agreement;
- exact DP best/runner-up path and stable tie-breaking;
- claim inventory and decoder audit; and
- every public failure code.

### 24.2 Component tests

Compiler tests use recorded MiniMax responses and injected transports. They
cover valid output, malformed output, one repair, timeout, provider mismatch,
prompt injection, opaque preservation and offline replay.

Field tests cover atomic append, stale parent rejection, corrupt sidecars,
parent byte identity, tombstones, session isolation, idempotency and crash
points before and after pointer swap.

Optimizer tests cover depths one through four, endpoint reversal, missing
bridge, later append completion, contradictions, irrelevant additions, field
permutation, energy monotonicity, restart determinism and exact-oracle
agreement.

Decoder tests cover supported claims, tension disclosure, unknown evidence
IDs, broadened claims, missing citations, one repair and deterministic fallback.

### 24.3 End-to-end scenarios

The frozen qualification suite includes:

1. direct grounded answer;
2. two-, three- and four-phase grounded paths;
3. an old outbound slot completed by a later appended inbound slot;
4. the same question before append producing abstention;
5. contradictory independent sources producing tension;
6. explicit same-turn user evidence visible only in its session;
7. a question with no asserted evidence remaining non-evidential;
8. irrelevant evidence preserving the result;
9. required support removal changing the result or causing abstention;
10. MiniMax compiler outage producing opaque content without a false answer;
11. MiniMax decoder outage returning canonical fallback;
12. session clear removing Secondary influence;
13. source retraction removing Weight influence in the new generation; and
14. complete offline replay reproducing all hashes.

### 24.4 Qualification gates

| Gate | Required value |
| --- | ---: |
| accepted source-span exactness | `1.00` |
| replay hash agreement | `1.00` |
| parent artifact preservation after append | `1.00` |
| optimizer/oracle agreement on accepted results | `1.00` |
| endpoint reversal sensitivity | `>= 0.95` |
| missing-bridge abstention | `>= 0.95` |
| append-completion gain | `>= 40` percentage points |
| irrelevant-evidence invariance | `>= 0.99` |
| accepted incorrect grounded claims | `0` |
| decoder-added accepted claims | `0` |
| cross-session or cross-reality influence | `0` |
| accepted energy increases | `0` |

Live MiniMax qualification is reported separately from deterministic mechanics.
A live-provider pass cannot compensate for a failed deterministic gate.

## 25. Development commands

```bash
# Focused candidate tests
.venv/bin/python -m pytest -q Parasite-v1/tests

# Repository contract tests touched by shared imports
.venv/bin/python -m pytest -q tests/ltm tests/ltm_compiler tests/ltm_vnm0

# Static checks
.venv/bin/python -m ruff check Parasite-v1 src/ltm tests/ltm_compiler
.venv/bin/python -m compileall -q Parasite-v1/src Parasite-v1/tests

# Offline integrity and replay qualification
.venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/r1 quick
.venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/r1 prepare
.venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/r1 offline
.venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/r1 faults
.venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/r1 replay

# Explicit networked qualification; requires MINIMAX_API_KEY
.venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/r1 minimax --authorize-cost

git diff --check
```

Generated sources, raw responses, sidecars, workspaces and reports remain
ignored until a separate durable report is intentionally authored.

## 26. Code style

Use plain immutable dataclasses, pure functions for math and explicit
transaction methods for writes. No factory is required for one MiniMax
provider or one optimizer.

```python
@dataclass(frozen=True, slots=True)
class CompileReceipt:
    disposition: str
    transaction_id: str
    generation_sha256: str | None
    failure_codes: tuple[str, ...] = ()


def accept_energy(previous: float, proposed: float, tolerance: float) -> bool:
    return math.isfinite(proposed) and proposed <= previous + tolerance
```

Names are descriptive snake case. Public hashes use a `_sha256` suffix.
Private helpers begin with `_`. Exceptions represent programmer or integrity
errors; ordinary uncertainty is a typed disposition.

## 27. Engineering boundaries

### Always

- validate every external and persisted value;
- use atomic publication and immutable generations;
- preserve exact grounding and provenance;
- keep prompt clamps separate from evidence;
- independently verify every accepted answer;
- test one failure path for every write path; and
- update this specification before changing a public contract.

### Ask first

- adding a dependency;
- raising field, depth or slot limits;
- changing MiniMax model, endpoint, prompt or schema;
- changing vector encoder or projection;
- adding an optimizer lane;
- changing persistent storage layout;
- exposing HTTP or external actions; or
- revising architecture authority.

### Never

- store secrets in artifacts or logs;
- let MiniMax set authority, IDs, persistence or answers;
- accept ungrounded spans or non-finite vectors;
- treat compatibility as a persisted fact;
- backpatch an immutable Mumbrane;
- use prompt text as evidence without explicit Secondary validation;
- let decoder prose bypass the claim audit;
- import historical experiment packages into the candidate runtime; or
- describe candidate results as normative or production-ready.

## 28. Implementation sequence

1. Create the isolated package, contracts, canonical serialization and Root
   validation.
2. Implement source archive, offset mapping, SQLite catalog and atomic field
   generations.
3. Implement recorded-response MiniMax document/prompt adapters and strict
   validators.
4. Implement deterministic local vector projection and opaque preservation.
5. Implement append, tombstone, session overlay and pinned request views.
6. Implement full-field compatibility, path energy and projected optimization.
7. Implement the independent exact DP oracle and canonical result.
8. Implement MiniMax rendering, claim audit and canonical fallback.
9. Add Python runtime orchestration, CLI and interactive chat.
10. Run deterministic qualification, fault injection, replay and the separate
    live MiniMax panel.

Each step lands with its focused tests. No later step may weaken an earlier
authority boundary to improve coverage.

## 29. Completion criteria

Parasite v1 is implementation-complete when:

- every public contract and command in this document exists;
- the four-component pipeline runs locally from ingestion through response;
- an unmatched directional slot can be completed by a later append without
  changing any parent artifact;
- prompt compilation produces temporary boundary Mumbranes and only explicit
  assertions/preferences become Secondary evidence;
- projected optimization and the exact oracle agree for every accepted result;
- every accepted claim has exact active-generation source grounding;
- MiniMax decoder failure returns the same canonical factual result;
- all deterministic qualification gates pass;
- offline replay reproduces all semantic and result hashes; and
- the implementation remains explicitly candidate-only pending a future lock.

## 30. Deferred work

The following require later specifications and evidence:

- fields beyond 256 Mumbranes and certified retrieval;
- cycles and repeated-node paths;
- signed whole-frontier BEA equilibrium;
- compiler distillation or local semantic models;
- multi-provider compilation;
- approximate vector search;
- distributed storage and serving;
- HTTP authentication and concurrency;
- native multimodal compilation;
- tools, planning and actions; and
- normative migration from Parasite 0.2.

There are no unresolved implementation decisions for the bounded v1 candidate.

## 31. Root v4 frontier milestone

Root revisions v1 through v3 interpret `maximum_depth = 4` as the complete path
horizon. Root v4 keeps the same four-phase optimizer law but interprets that value
as a local window. It admits at most 32 visible Mumbranes and assembles a unique
path through at most two independently verified windows, for a total path limit of
eight Mumbranes.

Root v4 constructs a request-local exact-identity posting index and materializes a
dense `FlowProblem` only for the single continuation reachable inside one window.
The index and compatibility edges are never persisted. Competing reachable frontier
continuations return `FRONTIER_BRANCHING_UNSUPPORTED` in this milestone.

After each window, the runtime checkpoints only the pinned generation, selected and
visited Mumbrane IDs, outbound frontier identity keys, and canonical hashes. It does
not store vectors or latent activations. An independent sparse top-two layered oracle
then rebuilds the full one-to-eight-Mumbrane problem, applies the global runner-up
margin and repeated-Mumbrane rule, and alone authorizes the canonical result.

This milestone does not claim 10,000-Mumbrane or 5,000-hop qualification. Those
limits require a later branching and scale revision; v1-v3 artifacts remain replayable
and cannot be mixed into a v4 mutable lineage.
