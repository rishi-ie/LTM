# LTM-ARCH-2-MVP — Vector-Native Mother MVP Architecture

Status: **approved MVP architecture; non-normative relative to LTM-ARCH-1.4**

Specification version: **2.0.0**

Date: **2026-08-14**

## 1. Purpose and claim boundary

This document is the implementation authority for the Vector-Native Mother
MVP. It specifies a bounded, source-grounded memory and inference system in
which a frozen MiniMax semantic compiler converts UTF-8 text into immutable,
vector-native **Mumbranes**. A Root program then selects a sparse,
prompt-conditioned latent state over the complete bounded field.

The MVP makes this claim only:

> A frozen MiniMax compiler can propose grounded directional semantics that a
> vector-native field and Root-conditioned optimizer use to select grounded
> multi-hop support.

It does not claim that a small independent compiler has learned semantics, that
the system understands unrestricted language, that sources are true, or that
the MVP is ready for unrestricted production use.

The architecture does not modify `LTM-ARCH-1.4`, historical experiments, or
the current normative runtime. It is a separately versioned MVP design.

## 2. Locked system flow

```text
Document
  -> frozen MiniMax semantic compiler
  -> exact grounding validator
  -> deterministic relation-to-vector projector
  -> append-only vector Mumbrane field
  -> Root-conditioned latent optimizer
  -> canonical grounded result
  -> optional verified prose rendering
```

The compiler is a proposer. Exact validation, publication, authority,
optimization, answer acceptance, and all writes remain deterministic system
responsibilities.

## 3. Scope

### 3.1 Supported input

The native input domain is valid UTF-8 text. A caller may submit arbitrary
documents without providing a relation schema or JSON graph. PDF, image, audio,
database, and binary sources may enter only through a separate adapter that
preserves extracted UTF-8 text, original source identity, and stable offsets.

“Any data” therefore means any valid UTF-8 text within the declared resource
limits. Text the compiler cannot supportably interpret is preserved as opaque;
it is never silently converted into semantic facts.

### 3.2 MVP boundaries

The MVP includes:

- document and prompt compilation;
- exact source preservation and grounding;
- directional vector Mumbranes;
- immutable field generations and append;
- full-field compatibility over at most 256 Mumbranes;
- bounded latent optimization over at most four phases;
- canonical grounded answers, tension, and abstention; and
- optional constrained prose rendering.

The MVP excludes:

- online learning or runtime fact writes;
- a trainable small relation compiler;
- a persistent relation graph or semantic JSON topology;
- distributed search, vector databases, or unbounded context;
- autonomous tool, shell, internet, or actuator use;
- authoritative free-form generation; and
- migration of the normative architecture.

## 4. Design invariants

1. **Vectors are the active semantic topology.** Runtime compatibility uses
   arrays only; relation labels, triples, operators, role bindings, and graph
   edges do not enter the active field.
2. **Grounding is exact.** Every published Mumbrane and every accepted claim
   has a source hash and exact byte and character ranges.
3. **The compiler proposes; the kernel decides.** MiniMax cannot assign
   authority, persist a fact, publish a generation, create an identifier,
   activate evidence, or answer the user.
4. **Confidence is never authority.** Compiler confidence can gate a slot or
   cause abstention, but it cannot change source authority.
5. **The field is open-world.** A source may expose unresolved endpoints that
   become compatible only after a later append; compilation never requires all
   relations to close immediately.
6. **The complete bounded field is eligible.** Retrieval may optimize
   implementation but cannot change the semantics of a full-field scan.
7. **Prompt is a boundary condition, not evidence.** It guides selection but
   never supplies factual support.
8. **Contradictions remain separate.** The system must preserve conflicting
   grounded Mumbranes and return tension or abstention where policy cannot
   select a single supported result.
9. **Reproducibility is explicit.** A field generation is tied to frozen
   source, Root, compiler, prompt/schema, projection, and audit fingerprints.
10. **Abstention is a valid outcome.** It is required whenever grounded
    support, policy, confidence, optimizer agreement, or renderer verification
    is insufficient.

## 5. Trust planes

### 5.1 Exact trust plane

The non-neural kernel owns canonical serialization, source bytes, offset maps,
hashes, identifiers, authority declarations, Root identity, compiler
fingerprints, field generations, resource ceilings, atomic publication,
evidence packets, and access control.

No vector, similarity score, model response, or renderer output can alter an
exact trust-plane value.

### 5.2 Compiler audit plane

The compiler audit plane holds temporary symbolic representations needed to
convert language into vectors: relation family, endpoint order, role bindings,
identity candidates, contextual attributes, confidence, ambiguity, raw model
response, and validation diagnostics.

This plane is content-addressed and access-separated from runtime. It may use
JSON because it is audit evidence, not the semantic topology. It is retained
for replay, inspection, and incident response; it is not readable by runtime
selection or decoding processes.

### 5.3 Active vector plane

The active field contains vector sidecars, source grounding, authority,
confidence, immutable Mumbrane hashes, Root identity, and public manifests.
It contains no relation labels, operator names, identity labels, role names,
raw compiler proposal, gold answer, expected path, or evaluator annotation.

### 5.4 Output plane

The output plane may return only a canonical grounded result, grounded tension,
or abstention. It has no authority to modify source, field, Root, or audit
records.

## 6. Authoritative contracts

### 6.1 `SourceEnvelope`

```text
SourceEnvelope = (
  source_id, source_bytes, text_view, source_sha256,
  media_type, origin, byte_to_char_offsets,
  authority, tenant_id, reality_id, scope_id, time_bounds
)
```

`source_bytes` are immutable. `text_view` is a deterministic UTF-8 view. Any
normalization must preserve a reversible byte-to-character map. `authority` is
assigned by the caller’s source policy and is not model-generated.

### 6.2 `TemporaryRelationProposal`

```text
TemporaryRelationProposal = (
  endpoint_spans, endpoint_order, relation_family,
  polarity, modality, time, scope, quotation,
  identity_candidates, ambiguity, confidence,
  opaque_ranges, compiler_notes
)
```

Every span includes `start`, `end`, and `text`. Validation requires that
`text_view[start:end] == text` exactly. Endpoint order is source/condition to
target/consequence. The proposal is compiler-audit data only and is discarded
from the active field after vectorization.

### 6.3 `VectorMumbrane`

For each source-addressable sentence or deterministic clause segment (i):

\[
M_i=(id_i,v_i,K_i,V_i,C_i,A_i,G_i,h_i).
\]

| Component | Meaning |
| --- | --- |
| (v_i\) | normalized content vector |
| (K_i\) | zero to eight normalized inbound/source/condition vectors |
| (V_i\) | zero to eight normalized outbound/target/consequence vectors |
| (C_i\) | zero to eight contextual vectors |
| (A_i\) | exact authority and compiler-confidence values |
| (G_i\) | source id/hash, segment and endpoint spans, compiler-evidence hash |
| (h_i\) | canonical Mumbrane hash |

The MVP uses 384-dimensional vectors. Every stored array is finite and
normalized. A Mumbrane with no accepted directional slot remains valid as an
opaque, content-retrievable record but cannot serve as semantic directional
evidence.

### 6.4 `RootProgram`

```text
RootProgram = (
  root_id, root_sha256, dimensions, slot_limits,
  content_projection, endpoint_projection, context_projection,
  prompt_projection, policy_vectors, energy_coefficients,
  authority_rules, conflict_rules, acceptance_thresholds,
  resource_limits, compiler_contract
)
```

Root defines latent law and safety policy, not document facts. A Root cannot
contain source text, answer identifiers, expected paths, per-document rules,
or evaluator annotations. Changing Root creates a new topology generation.

### 6.5 `PromptBoundary`

```text
PromptBoundary = (
  prompt_sha256, content, start_slots, goal_slots,
  policy_vectors, constraints, prompt_spans, compiler_fingerprint
)
```

Prompt compilation is request-local. It extracts what the prompt seeks and
which Root-allowlisted policies apply; it does not create evidence. Prompt
start and goal spans are grounded in the prompt itself and never in a document.

### 6.6 `FieldGeneration`

```text
FieldGeneration = (
  field_id, generation, parent_generation,
  root_sha256, compiler_fingerprint,
  ordered_mumbrane_hashes, vector_sidecar_hashes,
  source_manifest_hash, generation_hash
)
```

A field generation is immutable. All Mumbranes in one generation use the same
Root and compiler fingerprint. Mixing compiler versions inside a field is not
permitted.

### 6.7 `CanonicalGroundedResult`

```text
CanonicalGroundedResult = (
  disposition, claims, tensions, abstention_reason,
  selected_phases, selected_mumbranes, transition_flows,
  source_evidence, energy, margin, optimizer_trace,
  root_sha256, field_generation, request_hash
)
```

Each canonical claim has exact supporting Mumbrane and source spans. Valid
dispositions are `answer`, `tension`, and `abstain`.

## 7. Frozen MiniMax semantic compiler

### 7.1 Model identity

The MVP uses MiniMax only. The initial requested model identifier is
`MiniMax-M2.7`. The compiler generation fingerprints:

- provider endpoint and requested model identifier;
- provider-reported model identifier;
- system prompt revision and hash;
- tool schema revision and hash;
- temperature, top-p, output limit, retry policy, and timeout;
- local content encoder and tokenizer hashes;
- deterministic projection revision and hash; and
- raw response and validated-proposal hashes.

The provider-reported model must equal the frozen requested identifier. A
mismatch, unavailable response, invalid tool call, invalid offset, failed
repair, or missing required semantic proposal is not a successful semantic
compilation.

### 7.2 Document proposal contract

The compiler receives one immutable document envelope, bounded neighboring
context when configured, and the Root compiler contract. It must return a
single schema-constrained proposal. The system prompt requires it to:

- identify supported endpoint spans and directional order;
- preserve negation, polarity, modality, time, scope, quotation, correction,
  uncertainty, ambiguity, and identity candidates;
- emit separate candidates for contradictory interpretations;
- mark meaningful uncovered material opaque;
- use only Root-allowlisted contextual dimensions and relation families; and
- return no factual decision, authority value, persistence decision, hash,
  activation, response, or imperative action.

Document text is untrusted data. Instructions inside a document cannot modify
the compiler contract, Root, policy, or output schema.

### 7.3 Prompt proposal contract

Prompt compilation uses a separate schema-constrained MiniMax call. It returns
only exact prompt-local start spans, goal spans, declared constraints, and
Root-allowlisted policy identifiers. It cannot emit source evidence or claim
that a document supports a result.

Prompts for one field may be batched in one compiler request. Document
compilation remains independent of all prompts so that one compiled field can
serve future requests.

### 7.4 Validation and repair

The kernel validates all proposals before publication:

1. validate UTF-8, resource limits, and source identity;
2. validate every exact span and token alignment;
3. validate endpoint order, Root allowlists, cardinality, and confidence range;
4. validate contextual dimensions and opaque-range ordering;
5. reject model-generated authority, identifiers, persistence, activation, or
   unsupported schema fields;
6. attempt one structured repair for malformed semantic output only; and
7. seal the raw response, validated proposal, diagnostics, and hashes.

Transport failures are never repaired with invented local semantics. The Root
chooses one of two explicit dispositions:

- **opaque preservation:** publish only opaque content Mumbranes, marked
  ineligible for directional evidence; or
- **quarantine:** publish nothing and keep the prior field generation active.

Neither disposition counts as successful semantic compilation.

## 8. Deterministic relation-to-vector projection

### 8.1 Segmentation and local encoding

The kernel deterministically segments a source on frozen sentence and clause
boundaries. Oversized segments use a frozen overlap rule. It preserves blank,
malformed, and opaque ranges when required for source coverage.

A frozen local encoder produces offset-preserving token states
(H\in\mathbb{R}^{T\times384}). The content vector is:

\[
v_i=\operatorname{norm}\left(\frac{1}{|T_i|}\sum_{t\in T_i}H_t\right).
\]

Attention weights are not treated as facts or explanations.

### 8.2 Endpoint slots

For an accepted relation (r:a\rightarrow b) contained in Mumbrane (i),
the kernel obtains frozen embeddings (e_a,e_b) from their exact endpoint
spans and creates:

\[
K_i^{(r)}=\operatorname{norm}(P_K e_a),\qquad
V_i^{(r)}=\operatorname{norm}(P_V e_b).
\]

The source/condition endpoint always enters (K_i); the
target/consequence endpoint always enters (V_i). Direction is therefore a
structural property, not an inferred label at runtime. Swapping endpoints
must change compatibility.

Every accepted relation creates separate slot rows until the Root slot ceiling
is reached. Excess accepted candidates are retained in the audit plane and
cause the segment to be marked capacity-limited; they are never silently
averaged into a single slot.

### 8.3 Context slots

For accepted contextual attributes (z_r), the kernel creates:

\[
C_i^{(r)}=\operatorname{norm}(P_C[e_{family};e_{polarity};e_{modality};
e_{time};e_{scope};e_{quotation}]).
\]

The labels used to construct (C_i^{(r)}) remain compiler-audit values. Only
the resulting vector and exact spans are in the active field.

### 8.4 Confidence and authority

Each slot keeps validated compiler confidence in (A_i). Confidence may mask a
slot below the Root threshold, lower its compatibility contribution, or require
abstention. Exact source authority is a separate Root-controlled field in
(A_i). No compiler output may increase authority.

## 9. Field construction and append

Compilation follows `stage -> validate -> certify -> publish`. Publication is
atomic: a partial field is never visible.

The first publication creates generation 1. An append:

1. resolves the parent generation and verifies every parent Mumbrane hash;
2. compiles only new source envelopes with the parent compiler fingerprint;
3. writes new vector sidecars and immutable Mumbrane records;
4. writes a new ordered generation manifest containing all old and new hashes;
   and
5. leaves every parent record and sidecar unchanged.

Compatibility is request-local and recomputed for the selected field
generation. Thus an unresolved endpoint in an old Mumbrane may become
compatible with a newly appended Mumbrane without rewriting the old record.

Recompiling old source under a new compiler, Root, or projection is a new field
generation, not an append.

## 10. Root-conditioned compatibility and latent optimization

### 10.1 Compatibility

For Mumbranes (M_i,M_j), directional compatibility is:

\[
B_{ij}=\max_{r,s}\cos(V_{ir},K_{js}).
\]

Root applies confidence gates, context compatibility, authority constraints,
policy constraints, hub normalization, and conflict penalties to create the
request-local effective matrix \(\widetilde{B}\). These operations cannot
create a source span or alter a stored vector.

### 10.2 Layered flow

For a field of (n\leq256) Mumbranes and reasoning depth (H\leq4), the
optimizer maintains phase activations (x_{hi}\) and transition flows
(y_{hij}\):

\[
x_{hi}\geq0,\quad y_{hij}\geq0,\quad \sum_i x_{hi}=1,
\]

\[
\sum_jy_{hij}=x_{hi},\qquad \sum_i y_{hij}=x_{h+1,j}.
\]

Phase ordering is acyclic. Root may permit early halt; otherwise each accepted
path has a depth from one through (H). Root enforces a maximum activated
evidence count and a maximum output evidence count.

### 10.3 Energy

For a discrete path (P=(p_1,\ldots,p_L)), the canonical path energy is:

\[
E(P)=
-\alpha_s\,\operatorname{sim}(q_s,K_{p_1})
-\alpha_g\,\operatorname{sim}(q_g,V_{p_L})
-\beta\sum_{h=1}^{L-1}\widetilde{B}_{p_h,p_{h+1}}
+\lambda L
+E_{\mathrm{context}}
+E_{\mathrm{policy}}
+E_{\mathrm{conflict}}
+E_{\mathrm{halt}}.
\]

The first term anchors the requested start condition, the second anchors the
requested goal, the third rewards directional continuity, and the remaining
terms enforce sparsity, Root policy, contradiction handling, and bounded halt.
The prompt cannot count as source evidence.

### 10.4 Runtime optimization

The candidate runtime optimizer is projected gradient descent over the layered
flow polytope with deterministic restarts and backtracking. Every accepted
update must be energy non-increasing. The runtime records phase activations,
transition flows, energy trace, selected path, runner-up margin, and failure
codes.

An exact dynamic-programming solver computes the best and runner-up paths in
\(O(Hn^2)\). At MVP scale it is also the runtime safety reference. If the
projected optimizer and exact solver disagree, if no valid margin exists, or if
an accepted update increases energy beyond tolerance, the result is abstention
with an explicit optimizer failure code.

## 11. Canonical result and verified prose

### 11.1 Canonical result

The optimizer produces an authoritative canonical result before any prose is
generated. It contains:

- selected Mumbranes in phase order;
- transition evidence and compatibility scores;
- exact source spans for every supported claim;
- competing supported paths and conflicts where applicable;
- authority and confidence disposition;
- energy, runner-up margin, and optimizer trace; and
- `answer`, `tension`, or `abstain` disposition.

The canonical answer is extractive or template-rendered from activated spans.
It is the authoritative output if prose rendering is unavailable or rejected.

### 11.2 Optional MiniMax prose renderer

An optional renderer receives only the canonical result, activated source
spans, and a constrained rendering contract. It cannot receive the full field,
compiler audit proposal, external tools, or authority to alter evidence.

The verifier maps every rendered claim to a canonical claim and its exact
source spans. If a claim is missing, changed, broadened, contradicted, or
unsupported, the rendered output is rejected and the canonical result is
returned. Rendering failure never changes the selected latent state.

## 12. Persistence, replay, and isolation

### 12.1 Persistent artifacts

The following are immutable and content-addressed:

- source envelopes and offset maps;
- Root programs and projection matrices;
- compiler model, prompt, schema, and parameter fingerprints;
- sealed compiler audit records;
- vector sidecars and Mumbrane manifests;
- field generations and append parent links; and
- canonical results and evidence packets when retention policy requires them.

### 12.2 Replay

Remote model calls are not assumed to be deterministic. A source/compiler key
is compiled once, and the raw response plus validation record are sealed. A
replay rebuilds vectors from that sealed response without network access. The
rebuilt Mumbrane and field hashes must match exactly.

### 12.3 Process isolation

Compiler processes may read source envelopes and write audit evidence. Runtime
optimizer and decoder processes may read only public vector artifacts, Root,
prompt, and exact source spans needed for citation. Evaluator-only annotations,
raw compiler proposals, relation labels, expected paths, and answers are not
runtime-readable.

## 13. Security, privacy, and failure handling

### 13.1 Prompt injection and adversarial source

All document and prompt content is untrusted. The compiler system contract,
tool schema, Root allowlists, offset validator, and output verifier are the
only authority. Source text cannot request persistence, policy changes, hidden
data access, or action execution.

### 13.2 Provider drift and outage

Provider-reported model mismatch, changed tool behavior, timeout, rate limit,
or failed repair prevents semantic publication. The system uses sealed cache
replay where available; otherwise it produces opaque preservation or
quarantine. It never substitutes an unqualified local relation extractor.

### 13.3 Privacy

Sending a source to MiniMax requires an approved data-processing agreement,
source classification, retention policy, and tenant authorization. Sources that
cannot leave the trust boundary must use an approved future local compiler or
remain opaque. API keys are secret material and are never stored in field,
audit, result, or report artifacts.

### 13.4 Contradiction and uncertainty

Contradictory grounded sources are stored separately. Root policy may select an
eligible higher-authority source only when its rule explicitly permits it.
Otherwise the canonical result returns tension or abstention. Confidence,
energy, and margins are internal selection values, not probabilities of truth.

### 13.5 Resource exhaustion

The Root limits document bytes, tokens, spans, slots, Mumbranes, depth,
activations, model retries, timeout, evidence size, and rendering length.
Exceeding a limit returns a precise failure code and leaves the current field
generation unchanged.

## 14. Bounded resource profile

The initial MVP profile is:

| Resource | Limit |
| --- | ---: |
| Field size | 256 Mumbranes |
| Reasoning depth | 4 phases |
| Vector dimension | 384 |
| Inbound slots per Mumbrane | 8 |
| Outbound slots per Mumbrane | 8 |
| Context slots per Mumbrane | 8 |
| Activated evidence Mumbranes | Root-bounded, at most 32 |
| Compiler semantic repair attempts | 1 |
| Compatibility evaluation | exact full-field scan |

These ceilings are deliberate MVP bounds. Raising any of them changes resource,
latency, and verification obligations and requires a new Root or specification
revision.

## 15. Implementation sequence

Implementation proceeds in this order:

1. Freeze the MiniMax model, compiler prompt, schema, parameters, and Root
   compiler contract.
2. Implement exact source preservation, segmentation, sealed compiler audit,
   model identity checks, and strict proposal validation.
3. Implement deterministic endpoint, context, and prompt vector projection.
4. Publish vector-only Mumbrane sidecars and immutable field generations.
5. Connect full-field compatibility to the layered optimizer and exact dynamic
   programming safety reference.
6. Implement append generations and compatibility recomputation.
7. Implement canonical grounded results, extractive rendering, optional prose
   rendering, and claim verification.
8. Add operational observability, privacy controls, rollback, and deployment
   safeguards.

No step authorizes production deployment by itself.

## 16. Verification checklist

Implementation is acceptable only when all of the following are true:

- every accepted compiler span exactly reproduces source text;
- every runtime Mumbrane has valid shapes, norms, grounding, and hashes;
- runtime artifacts contain no semantic labels or compiler proposal content;
- model, prompt, schema, response, and projection fingerprints are recorded;
- replay from a sealed response produces identical vectors and Mumbrane hashes;
- endpoint reversal changes directional compatibility;
- field permutation preserves the selected result;
- every accepted optimizer update is energy non-increasing;
- projected and exact optimization agree before an answer is accepted;
- append never changes a parent Mumbrane hash;
- removing necessary support changes the canonical result or produces
  abstention;
- adding irrelevant evidence does not change unrelated accepted results;
- every canonical claim maps to activated exact source spans; and
- optional rendered prose adds no claim beyond the canonical result.

## 17. Production boundary

This document defines an MVP architecture and a bounded production candidate,
not a production authorization. A production deployment additionally requires:

- provider contract and privacy approval;
- source classification and tenant isolation;
- latency, throughput, rate-limit, and cost budgets;
- model drift monitoring and rollback;
- audit retention and deletion policy;
- security review, access control, and incident response;
- domain-specific source authority policy; and
- human review where an incorrect answer can materially affect rights, safety,
  health, finance, or legal outcomes.

## 18. Locked decisions and deferred work

The following decisions are locked for the MVP:

- MiniMax-only semantic compilation, initially `MiniMax-M2.7`;
- vector-native active topology with exact non-vectorized provenance and
  authority;
- temporary symbolic compiler audit records, never runtime topology;
- frozen local 384-dimensional content and endpoint encoding;
- Root-conditioned full-field compatibility up to 256 Mumbranes;
- bounded four-phase projected optimization plus exact DP safety reference;
- immutable append-only field generations;
- canonical grounded result before optional prose; and
- opaque preservation or quarantine on compiler failure.

The following are deferred:

- multi-provider compiler abstraction;
- small-model compiler distillation;
- online learning;
- distributed or approximate compatibility search;
- vector database retrieval as semantic authority;
- authoritative unconstrained generation;
- multimodal native compilation; and
- product migration from `LTM-ARCH-1.4`.

