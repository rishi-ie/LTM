# LTM Mother Architecture — Proposed LTM-ARCH-1.5

> **Status:** selected architecture proposal; not an implementation or capability claim
>
> **Normative release lock:** [`LTM-ARCH-1.4`](architecture-lock-v2.md)
>
> **Mission contract:** [Latent Topology Models — Core Vision](../vision.md)
>
> **Detailed equilibrium reference:** [BEA-1.0](best-equilibrium.md)
>
> **Proposal recorded:** 2026-08-16

Proposed `LTM-ARCH-1.5` does not supersede `LTM-ARCH-1.4`. It becomes a
candidate for a future lock only after a conforming implementation passes the
prototype qualification defined here. Historical experiment classifications
remain unchanged.

This document defines one primary computational core:

```text
compiled atoms and factors
→ immutable request clamps
→ equilibrium over the whole applicable field
→ independently verified latent state
→ authorized deterministic decoding
```

Language compilation, associative retrieval and fluent realization are
proposal-only bridges around that core. They are not persistence, factual,
reasoning or verification authority.

## 1. Status and evidence vocabulary

This architecture uses four maturity labels:

- **Validated** — directly supported by a registered experiment within its
  recorded data, input and resource boundary.
- **Implementation-derived** — observed in code or configuration without a
  matching locked capability result.
- **Selected architecture** — chosen composition of validated components whose
  end-to-end composition is not yet itself validated.
- **Planned** — required or desirable but not demonstrated.

The architecture is a **selected architecture**. L7, L9, G7 and LTM-R2 retain
their individual validated boundaries; composing their lessons into this
proposal does not create a new measured result. Raw-language compilation,
scaled coverage and unrestricted decoding remain planned.

If this document conflicts with the current release lock or a measured report,
the lock governs released contracts and the report governs measured claims.

## 2. Core vision and invariants

An LTM compiles supplied information into a persistent field with a predefined,
versioned structure. A question is represented in the same structure as an
immutable request. Registered field dynamics select a query-conditioned latent
state. An independent verifier authorizes the state before a decoder expresses
it.

The architecture has these non-negotiable invariants:

1. **The field is factual authority.** Accepted source-grounded units, not
   vectors, hidden states, optimizer activations or generated prose, represent
   what the system was supplied.
2. **Topology is semantic authority.** Identities, roles, direction, polarity,
   modality, scope, time, provenance and hard legality are exact.
3. **Request state is ephemeral.** Questions, clamps, activations, residuals,
   traces and answers do not mutate persistent facts.
4. **Every applicable factor participates.** The bounded prototype materializes
   the complete applicable field. A later scaled system may exclude detail only
   through a reproducible coverage certificate.
5. **The optimized object is a complete state.** Supporting paths explain the
   state; the runtime does not optimize one path and discard alternatives.
6. **Contradiction remains visible.** Positive and negative support coexist.
   Conflict produces tension, alternatives or abstention rather than explosion
   or silent collapse.
7. **Low energy is not proof.** Hard constraints and independent replay
   authorize results.
8. **Authority cannot increase downstream.** A compiler proposal, incomplete
   field, failed equilibrium or unauthorized claim cannot be promoted by a
   later component.
9. **Failure is explicit.** Ambiguity, missing topology, unsupported cycles,
   non-convergence, incomplete coverage and decoder violations fail closed.
10. **Knowledge changes without retraining reasoning weights.** Adding,
    correcting or retracting compiled data changes the field generation, not
    the registered field law.

## 3. Grounded architectural decisions

| Evidence | Validated boundary | Decision in Proposed 1.5 |
| --- | --- | --- |
| [LTM-R2](../experiments/reports/representation/r02/report.md) | 1,024 evaluator-owned bodies, 4,096 profile executions, 320/320 registered attacks rejected, exact packed replay | Retain Mumbrane IR v1 as the persistent semantic contract and FieldIR v2 as its derived execution view |
| [L7 `r3`](../experiments/reports/limits/l07/report.md) | 512 supplied-formal acyclic bodies, 240 prompts, 1.0000 exactness and independent-equilibrium agreement through depth 20, zero accepted objective increases | Use the deterministic signed, source-normalized fixed law as the primary equilibrium core |
| [L9 `r19`](../experiments/reports/limits/l09/report.md) | 80 controlled observations, full state/objective agreement, policy reversal and signed depth-20 propagation at 1.00, zero trainable parameters | Permit only request-scoped, allowlisted policy terms over the L7 law |
| [G7](../experiments/reports/gaps/g07/report.md) | 240 locked bounded soft-reconciliation cases with independent quadratic-oracle agreement and preserved hard conclusions | Keep projected-gradient soft reconciliation separate and deferred from the prototype core |

Additional negative and bounded evidence constrains the proposal:

- raw language has not been shown to compile reliably into unrestricted exact
  semantic topology;
- learned or compressed geometry cannot replace authoritative explicit ports;
- exact long-path execution does not establish fixed-law equilibrium at the
  same depth;
- branching discovery, cycles and scaled complete-frontier retrieval remain
  independent open boundaries.

The research informs distinct responsibilities:

- classical associative memory motivates query-conditioned stable states;
- modern Hopfield systems motivate associative access to explicit stored
  patterns, but not semantic authorization;
- energy-based recurrent systems motivate registered non-increasing dynamics;
- PSL/NeuPSL-style systems motivate typed relational variables, factors and
  joint constraint evaluation;
- LTM evidence adds source authority, exact topology, signed equilibrium,
  replay and constrained realization.

## 4. Persistent compiled field

### 4.1 Field generation

A `FieldGeneration` is an immutable, content-addressed snapshot:

```text
FieldGeneration
    generation_hash
    parent_generation_hash
    root_profile_hash
    atoms
    factors
    contexts
    provenance
    source_groups
    semantic_indexes
    optional_geometry
```

The primary semantic objects are:

```text
Atom
    stable identity
    subject / predicate / object or value
    positive and negative channels
    modality, scope, time and reality
    provenance and source grouping

Factor
    registered operator
    named directional input ports
    named directional output ports
    hard applicability mask
    base weight, authority and confidence
    exact supporting evidence
```

An atom is a possible signed semantic state. A factor defines a registered
interaction among atoms. Opaque source evidence may be stored without becoming
an executable atom or factor.

### 4.2 Mumbrane and FieldIR mapping

Mumbrane IR v1 remains the universal persistent representation:

- content Mumbranes represent atoms, evidence, entities, events and values;
- operator Mumbranes represent factors, relations and constraints;
- named ports preserve input/output roles, direction, arity and ordinals;
- coordinates preserve polarity, modality, reality, scope, time and other
  exact context;
- provenance retains source identity, spans, hashes and derivation;
- vector bundles are optional, separately hashed sidecars.

FieldIR v2 is a deterministic packed execution projection of the same meaning.
It is not a second ontology or factual store. Pack, reload and replay must
preserve exact signatures independent of insertion order.

### 4.3 Authority boundary

Exact field structure owns meaning and legality. Continuous geometry may route,
rank, cluster or initialize soft state. It may not:

- create an absent relation or operator;
- repair a missing role or direction;
- promote opaque text into an executable fact;
- determine polarity, scope, time or source authority;
- select or authorize the final answer.

## 5. Compilation transaction and language bridge

Compilation transforms a source envelope into one atomic field transaction:

```text
immutable source bytes
→ candidate semantic proposal
→ exact grounding and schema validation
→ canonical atoms, factors, context and provenance
→ deterministic Mumbrane / FieldIR projection
→ atomic generation publication
```

A conforming compiler must preserve source bytes, offsets, hashes, identity,
polarity, modality, roles, direction, scope, time, reality, authority and
source grouping. If required semantics are uncertain, it returns opaque
evidence, clarification or quarantine; it does not guess a repair.

A pretrained language model may implement a **document-language bridge**. It
receives the source envelope and public schema and returns a proposal only. It
has no write credential, future question, expected answer, evaluator path or
verification authority. Deterministic validation alone authorizes persistence.

The first conforming prototype may consume controlled structured data or a
bounded grammar. Unrestricted document compilation is not a prerequisite for
proving the field-state core and is not claimed by Proposed 1.5.

## 6. Request representation

A `RequestProgram` is an immutable request-scoped object:

```text
RequestProgram
    request_hash
    pinned_generation_hash
    target property or variable
    unknown position or candidate sort
    positive and negative clamps
    reality, scope and requested time
    temporary request facts
    allowlisted policy overlay
    resource limits
```

The question enters the same atom, factor and context vocabulary as the field.
It may identify an unknown property or value, clamp explicit assumptions and
select an allowed policy. It may not contain an answer ID, hidden route,
expected factor path or persistent mutation.

A language model may propose a `RequestProgram`, but exact validation must
confirm registered identities, types, clamps and policy opcodes. Ambiguous
targets require clarification.

## 7. Applicability and whole-field participation

For request `q`, exact masks select the applicable field by tenant, reality,
scope, time, modality, lifecycle and registered operator legality.

“The entire field is optimized” means:

1. every applicable answer-changing atom and factor is eligible to affect the
   state;
2. every factor included in the applicable field is evaluated jointly;
3. positive, negative and competing candidates remain represented;
4. irrelevant additions and storage permutation leave the result unchanged;
5. adding, removing or changing decisive evidence can change the result;
6. the persistent generation hash remains unchanged during a request.

The minimum prototype literally materializes every applicable atom and factor.
It does not use a minimap, approximate top-k retrieval or an uncertified active
window. Its bounded field size is part of its capability claim.

A later scaled system may construct an active frontier only when a
`FrontierCertificate` records all opened units and factors and proves that
unopened compatible regions cannot change the authorized disposition. Without
that certificate the result is `incomplete_frontier`, not a factual answer.

## 8. Latent state and registered objective

### 8.1 State

The request-time `LatentState` is:

\[
X_q=(x_+,x_-,f,t)
\]

where:

- \(x_{j,+},x_{j,-}\in[0,1]\) are positive and negative activation for atom
  \(j\);
- \(f_b\in[0,1]\) is activation for factor \(b\);
- \(t_j\in[0,1]\) is explicit tension at atom \(j\).

Prompt assumptions initialize and clamp their signed atom channels. All other
atom, factor and tension variables begin at the registered neutral state. The
prompt meaning itself does not drift.

### 8.2 Factor satisfaction

For factor \(b\), all-premise conjunction completeness is:

\[
C_b(x)=\min_{i\in inputs(b)}x_i
\]

An exact mask \(M_b\in\{0,1\}\) enforces reality, scope, time and hard
applicability. The factor target is:

\[
F_b=M_bC_b(x)
\]

Its registered effective weight is:

\[
W_b=base_b\cdot authority_b\cdot confidence_b\cdot policy_b
\]

The optional \(policy_b\) is an allowlisted request-time multiplier. It cannot
change persistent topology, provenance, exact masks or Root laws.

### 8.3 Source-normalized support and contradiction

Equivalent support from one source counts once. Incoming support for atom
\(j\), polarity \(s\), is aggregated over independent source groups:

\[
A_{j,s}=1-\prod_{g\in independent\ sources}
\left(1-\max_{b\in g\to(j,s)}W_bF_b\right)
\]

Positive and negative support coexist. Tension is:

\[
T_j=\min(A_{j,+},A_{j,-})
\]

Contradiction therefore remains localized and attributable. Duplicate records
from one source cannot manufacture quorum or authority.

### 8.4 Objective

The registered objective measures complete field dissatisfaction:

\[
E(X_q)=
\lambda_cE_{clamp}
+\lambda_f\sum_b(f_b-F_b)^2
+\lambda_a\sum_{j,s}(x_{j,s}-A_{j,s})^2
+\lambda_t\sum_j(t_j-T_j)^2
+\lambda_sE_{sparsity}
\]

The profile may contain the evidence-grounded L7 relational-satisfaction term
described in [BEA-1.0](best-equilibrium.md). Every coefficient, tolerance and
term is versioned and hash-bound. An implementation may not add a hidden score
or model judgment inside the objective.

Energy measures compatibility with the registered law. It does not create
truth, repair topology or override hard constraints.

## 9. Dynamics, convergence and candidate selection

### 9.1 Synchronous dynamics

The prototype uses the BEA synchronous fixed-law update:

```text
initialize immutable prompt clamps
initialize every other state variable to neutral
repeat:
    snapshot the complete applicable state
    compute every factor target from that snapshot
    compute every atom and tension target from the same logical sweep
    propose one bounded synchronous update
    recompute the complete objective
    accept only a non-increasing proposal
until state change, equation residual and objective change meet tolerance
```

All factors observe the same prior snapshot. Repeated sweeps, not hidden route
injection, propagate influence through multiple factor applications.

The optimizer selects the complete `LatentState`. Supporting and opposing paths
are reconstructed afterward for explanation and verification; they are not the
optimized object.

### 9.2 Convergence

A state is eligible for authorization only when:

- every variable remains inside its registered bounds;
- immutable clamps are unchanged;
- accepted updates never increase the objective beyond tolerance;
- maximum equation residual is within tolerance;
- state and objective changes are within tolerance;
- the sweep limit is not exceeded;
- an independent implementation reproduces the state and disposition.

Cyclic fields, multiple stable equilibria and non-convergent cases are outside
the first prototype. They return `unsupported_cycle` or
`incomplete_equilibrium` rather than invoking an unregistered fallback.

### 9.3 Candidate and disposition

Only atoms matching the request target and exact context are answer candidates.
Candidate discovery uses the verified signed activation, opposition, null state
and registered margin.

Possible dispositions are:

- `answer` — one supported candidate has the required signed margin;
- `alternatives` — multiple candidates remain within the alternative margin;
- `tension` — material positive and negative support must be disclosed;
- `unknown` — the field has insufficient applicable support;
- `clarification_required` — the request target or scope is ambiguous;
- `incomplete_equilibrium` — dynamics or verification did not qualify;
- `quarantine` — integrity, provenance or authorization failed.

Abstention is a first-class state outcome, not a decoder preference.

## 10. Independent verification and causal accounting

The component that proposes a state does not authorize it. An independent
verifier consumes the pinned `FieldGeneration`, validated `RequestProgram`,
registered profile and proposed state. It does not consume optimizer shortcuts,
language-model reasoning or expected answers.

An `EquilibriumCertificate` contains:

```text
EquilibriumCertificate
    field, request, profile and policy hashes
    complete signed atom state
    complete factor and tension state
    factor targets and individual objective contributions
    total objective, residuals and convergence trace
    candidate set, null state, runner-up and margin
    supporting and opposing factor paths
    provenance and independent source groups
    applicability or frontier exclusions
    verifier disposition and certificate hash
```

The verifier independently recomputes:

- applicability and hard masks;
- factor, atom and tension targets;
- source normalization and policy multipliers;
- objective, residual, candidate set and disposition;
- support/opposition paths and provenance;
- field immutability and all artifact identities.

The prototype qualification must also establish causal accounting:

- removing each claimed decisive factor changes the selected support,
  disposition or certificate;
- adding or permuting irrelevant factors does not change the result;
- duplicating one source does not manufacture independent support;
- swapping polarity, endpoints, scope, time or reality produces the registered
  response;
- a state swap or corrupted contribution fails independent replay.

## 11. Authorized decoding

An `AuthorizedResultBundle` is the only semantic input to decoding:

```text
AuthorizedResultBundle
    disposition
    permitted claims or alternatives
    required uncertainty and opposition
    exact supporting and conflicting evidence
    permitted source labels and citations
    prohibited unsupported claims
    equilibrium certificate hash
    authorization hash
```

The prototype baseline is deterministic rendering. It maps the authorized
bundle to a canonical response without interpreting unopened field data or
adding claims. Decoder failure returns the same canonical semantic result in a
less fluent form.

A pretrained model may implement a **fluent-realization bridge**. It receives
only the bundle and permitted quotation spans, emits a proposal, and has no
field, mutation, optimizer or verification authority. Every emitted factual
claim, required qualification and citation must audit back to the bundle.

Changing, disabling or replacing the renderer must not change the canonical
semantic result.

## 12. Associative retrieval and coverage bridge

Literal full-field execution is normative for the first prototype. Retrieval
is a later scaling bridge, not part of its correctness argument.

Modern-Hopfield-style association, vectors, indexes and hierarchical summaries
may later propose regions relevant to a request. Exact topology then opens the
corresponding atoms, factors, context and opposition. A coverage service widens
the frontier until all answer-changing influence is present or bounded.

Retrieval components may improve cost. They may not:

- define semantic compatibility on their own;
- discard exact opposing evidence without accounting;
- turn nearest-neighbor similarity into entailment;
- certify their own completeness;
- change the field law or candidate disposition.

An uncertified subset returns `incomplete_frontier`. It is never optimized and
decoded as though it were the entire applicable field.

## 13. Prototype conformance

### 13.1 Required bounded pipeline

A conforming Proposed 1.5 prototype must execute one frozen vertical slice:

```text
controlled multi-document data
→ validated atoms and factors
→ immutable complete FieldGeneration
→ unseen RequestProgram
→ literal full-applicable-field BEA equilibrium
→ independent EquilibriumCertificate
→ AuthorizedResultBundle
→ deterministic response
→ provider-free replay
```

The bounded field schema, factor laws, source corpus, request grammar, maximum
field size and resource limits must be frozen before evaluation.

### 13.2 Required cases

The qualification panel must contain:

1. one-source direct support;
2. composition requiring at least two factors and sources;
3. positive and negative evidence for one candidate;
4. competing candidates within the alternative margin;
5. a scope, time or reality distinction;
6. an unsupported request selecting `unknown`;
7. missing-premise conjunction failure;
8. authority reversal with disclosed opposition;
9. decisive-factor removal;
10. irrelevant addition, source duplication and storage-order invariance;
11. corrupted state, objective and provenance rejection;
12. decoder-added claim rejection and deterministic fallback.

### 13.3 Completion gates

Prototype completion requires:

- exact source and topology round trip for every accepted field unit;
- optimizer/verifier full-state, objective and disposition agreement of 1.00;
- accepted precision of 1.00 and zero incorrect accepted conclusions;
- zero accepted objective increases;
- correct contradiction, alternative, unknown and clarification dispositions;
- decisive-factor response and irrelevant-data invariance of 1.00;
- zero decoder-added accepted claims;
- provider-free replay agreement of 1.00;
- unchanged persistent generation hash across every request;
- frozen artifacts sufficient for an independent rerun.

Passing these gates validates only the frozen bounded architecture. It does not
establish unrestricted language, arbitrary field scale, cycles, general theorem
proving or general intelligence.

## 14. Maturity and deferred work

### Validated components at their recorded boundaries

- Mumbrane IR v1 and FieldIR v2 representation/replay in LTM-R2;
- exact registered topology and hard execution in the existing G-series;
- L7 signed, source-normalized, acyclic fixed-law equilibrium;
- L9 controlled request-scoped policy influence over signed equilibrium;
- G7 bounded projected-gradient reconciliation as a separate soft lane;
- independent replay and constrained realization in their registered suites.

### Selected but unvalidated composition

- direct Mumbrane-native BEA as the primary prototype inference core;
- one complete `FieldGeneration` and `RequestProgram` producing a full
  `LatentState`, `EquilibriumCertificate` and `AuthorizedResultBundle`;
- deterministic end-to-end decoding from the independently verified state.

### Planned bridges and extensions

- unrestricted raw-language document and request compilation;
- associative retrieval with decisive-evidence coverage certification;
- cyclic and multiple-equilibrium fields;
- branching discovery and long mixed operator families;
- arbitrary natural-language policies;
- fluent model-generated realization;
- projected-gradient reconciliation integrated with BEA under a new evidence
  boundary;
- textbook, 100K/1M-field and production scaling;
- multi-tenant deployment, service topology, economics and operational safety;
- planning, tool use and autonomous lifecycle extensions.

None of these planned capabilities is required to demonstrate the bounded core.
None is authorized by a Proposed 1.5 document change.

## 15. Final architectural statement

Proposed `LTM-ARCH-1.5` defines an LTM as a persistent compiled factor field
whose query-conditioned intelligence is a complete, signed, source-normalized
latent equilibrium over exact semantic topology.

The field owns supplied knowledge. The registered factor law owns dynamics.
The request owns immutable clamps. The optimizer proposes a complete state. An
independent verifier owns authorization. The decoder owns presentation only.

The first prototype proves this core on a bounded, literal full field. Language
models and associative memory may later help compile, locate and express field
content, but they remain outside factual and reasoning authority.

This proposal does not supersede `LTM-ARCH-1.4`. Only a frozen implementation,
qualification report and explicit future lock revision can do that.

## 48. Selected Frontier-LLM-to-BEA target pipeline

This heading is retained for compatibility with existing documentation links.
The former Frontier-LLM-to-BEA target is mapped into Proposed 1.5 as three
non-authoritative bridges around one authoritative field-state core:

```mermaid
flowchart TD
    Source["Immutable source envelope"] --> Compiler["Optional document-language bridge\nproposal only"]
    Compiler --> Validate["Deterministic grounding and validation"]
    Validate --> Field["Immutable compiled factor field"]
    Prompt["User question"] --> Request["Optional request-language bridge\nproposal only"]
    Request --> Clamp["Validated RequestProgram and clamps"]
    Field --> Core["Whole-applicable-field BEA state"]
    Clamp --> Core
    Core --> Verify["Independent full-state verification"]
    Verify --> Bundle["AuthorizedResultBundle"]
    Bundle --> Render["Deterministic renderer"]
    Bundle -. optional .-> Fluent["Fluent-realization bridge\nproposal only"]
```

The prototype does not require any Frontier LLM. If one is used later, it may
propose compilation, request interpretation or surface language only. It never
persists facts, runs inside equilibrium, verifies a state or authorizes an
answer.
