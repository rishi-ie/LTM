# Latent Topology Models — Vision

> **Architecture:** `LTM-ARCH-1.4` — [normative release lock](docs/architecture/architecture-lock-v2.md)
>
> **Vision recorded:** 2026-08-10; release boundary updated 2026-08-13
>
> **Status:** architectural direction, not a capability claim

## The vision

An LTM is a persistent reasoning system whose world model is the information
compiled into its latent dynamic field.

Large bodies of source material—textbooks, manuals, research, records, rules,
observations and conversations—are compiled into canonical Mumbranes. Together,
those Mumbranes form a persistent representation of what the system has been
given. The system reasons from that field rather than asking a pretrained model
to regenerate an answer from its weights.

The complete flow is:

```text
Source information
→ compiler
→ source-faithful Mumbranes
→ persistent latent dynamic field
→ deterministic topology, indexes and minimaps

User prompt
→ request Mumbranes
→ compatible field region
→ latent optimization
→ independently verified latent state
→ decoder
→ natural-language response
```

An exploratory four-tier successor is documented in the
[LTM-ARCH-1.4 Root-Mumbrane proposal](docs/architecture/root-mumbrane-proposal-v1.md).
It is not a revision of this normative vision or a capability claim.

The core idea is simple:

> The compiled data forms the world model. The optimizer reasons over that
> world model. The decoder communicates only what the verified field state
> authorizes.

## 1. The compiler builds the world model

The compiler is the system's language-perception and world-model construction
boundary. Its job is to preserve supplied information faithfully and express
its directly supported structure as Mumbranes.

For text, the compiler should identify only the structure needed for reliable
storage and later reasoning:

- directly stated claims, observations and events;
- definitions, instructions, preferences, questions and corrections;
- explicit relationships;
- negation, uncertainty, quotation, attribution, conditions, scope and time;
- exact source text, offsets, hashes and authority metadata.

The compiler does not need to calculate every possible relation in a document.
It does not pre-solve future questions, rank facts by presumed importance,
derive hidden conclusions or invent a complete reasoning graph. Unsupported
language can remain an opaque, source-backed Mumbrane until later evidence or a
more capable compiler supplies a safe interpretation.

### Attention and deterministic writing

A language attention model may inspect the complete source and propose records,
context and explicit relations. It supplies language perception, not factual
authority.

```text
text
→ attention-based proposals
→ deterministic source and schema verification
→ atomic Mumbrane transaction
```

The deterministic writer derives persistent IDs, provenance, reality and scope
bindings, validates G1 roles and relation direction, and commits the transaction
atomically. A neural proposal that cannot be supported by an exact source span
is rejected or preserved opaquely. It cannot silently become a field fact.

The desired compiler property is therefore not unrestricted interpretation. It
is high-coverage, source-faithful construction with zero invented accepted
semantics.

## 2. Mumbranes are the persistent units of the field

A Mumbrane is a canonical persistent unit representing content or an explicit
operator, together with its ports, context, provenance, region and optional
non-authoritative geometry.

Mumbranes retain the distinction between:

- what the source explicitly states;
- contextual qualifications on that statement;
- explicit relationships between statements;
- derived request-time states produced by reasoning.

Derived conclusions do not become source facts merely because the optimizer
activated them. Persistent mutation requires a separate authorized transaction.

The primary size of an LTM is the number of canonical Mumbrane units in the
active persistent generation:

```text
LTM size = canonical persistent Mumbrane count
```

Ports, topology density, source bytes, packed bytes, compatible partitions and
request-active factors remain important secondary measurements.

## 3. The field is the system's world representation

When a textbook is compiled, its source-backed Mumbranes become part of the
field. When several compatible sources are compiled, their Mumbranes coexist,
including agreement, opposition, different authorities, different time ranges
and unresolved contradictions.

The field is not assumed to contain objective truth. It contains a faithful,
auditable representation of supplied information. Provenance, source authority,
scope, reality and time determine which statements are applicable to a request.

The field remains the factual authority. Transformer hidden states, attention
weights, embeddings, optimizer activations and decoder text are never factual
authority by themselves.

## 4. Topology, indexes and minimaps are derived from Mumbranes

The compiler's committed structure provides the basis for the field topology.
From canonical Mumbranes, the runtime can deterministically construct:

- type and predicate indexes;
- document and provenance indexes;
- scope, time, tenant and reality partitions;
- explicit relation neighborhoods;
- topology summaries;
- vector proposal indexes;
- hierarchical minimaps.

A minimap is a routing structure over the field. It helps locate a compatible
complete region without replacing the underlying Mumbranes or becoming a new
source of truth.

```text
request
→ minimap routing
→ compatible persistent Mumbranes
→ latent optimization
```

Minimaps must be reproducible from the committed generation. Their correctness
must be checked through coverage certificates so that efficient routing cannot
silently remove decisive evidence.

The full field can therefore contribute structurally while only the relevant,
compatible partition participates directly in a request's optimization.

## 5. A prompt enters the field once

A user prompt is compiled into immutable request-scoped Mumbranes and clamps.
It enters the request state once. The prompt does not continuously steer the
optimizer through repeated language-model calls.

Request Mumbranes specify the question, constraints, scope, reality and any
allowlisted reasoning policy. They do not rewrite the persistent world model.

```text
persistent field generation
+ immutable request Mumbranes
+ request-scoped policy overlay
→ one bounded reasoning problem
```

The same persistent field may answer many questions without recompiling its
source corpus. Query execution must leave the persistent field hash unchanged.

## 6. Latent optimization performs the reasoning

The optimizer reasons only from applicable Mumbranes, registered factor laws
and the request state. It searches for a globally compatible latent state that
best satisfies the supplied facts, relations, constraints and reasoning policy.

The optimizer may:

- propagate explicit relations;
- compose compatible factors;
- preserve positive and negative evidence;
- expose alternatives and contradictions;
- apply source weighting and quorum rules;
- discover candidate conclusions from activated outcomes.

It may not add missing facts, cross tenant or reality boundaries, treat low
energy alone as proof, or bypass exact constraints.

Exact execution and equilibrium optimization remain separate lanes. When an
exact proof is available, exact replay remains authoritative. Equilibrium is
used for registered compositional problems whose final state can be
independently reproduced.

## 7. Verification authorizes the result

The optimizer proposes a final latent state. It does not authorize its own
answer.

An independent verifier checks:

- the field and request hashes;
- the applicable region and minimap coverage;
- complete factor and atom states;
- exact constraints and proof paths;
- objective and residual agreement;
- reality, tenant, scope and time isolation;
- the candidate conclusion and its opposition;
- the absence of unauthorized factual mutation.

If verification cannot reproduce the result, the system abstains, reports
alternatives or quarantines the output. Safe incompleteness is preferable to an
unsupported conclusion.

## 8. The decoder communicates authorized state

The decoder receives a constrained, verified bundle rather than unrestricted
access to the whole field.

It converts the authorized latent result into natural language while preserving:

- the conclusion or alternatives;
- required qualifications and opposition;
- uncertainty or inconsistency;
- provenance and supporting evidence;
- the boundary of what was not established.

The decoder may improve clarity and fluency. It may not add claims, omit
authorization-relevant qualifications or reinterpret the verified state.

## 9. The intended intelligence model

The intended intelligence of LTM does not come from a single opaque pretrained
state. It comes from the interaction of:

```text
compiled world knowledge
× explicit topology
× registered reasoning laws
× request-scoped policies
× latent optimization
× independent verification
```

Adding well-compiled knowledge expands the world model. Improving topology and
minimaps expands efficient access. Improving registered factor laws expands the
reasoning operations the system can perform. None of these alone guarantees
intelligence; the complete verified pipeline is the architecture.

## 10. What current evidence supports

The existing experiments provide controlled evidence for important parts of
this vision:

- persistent Mumbrane representation, provenance and replay;
- exact structured execution over registered relations;
- bounded fixed-law equilibrium on supplied-formal acyclic fields;
- controlled request-scoped reasoning-policy overlays;
- strict decoder authorization and independent verification;
- safe failure and abstention in several raw-text compiler experiments;
- local source-faithful text and exact-mathematics compilation mechanisms.

Since that earlier evidence, F1–F5 established the Root-driven structured
runtime and controlled conversational bootstrap; F6 remains failed for broad
natural conversation; F6.1 establishes its safe-disagreement successor; F7
establishes confirmed local tools; F8 establishes bounded planning; and F9
establishes bounded whole-stack composition. These are preserved experimental
evidence, not a claim that every package is canonically consolidated.

The experiments do not yet establish:

- robust unrestricted text compilation;
- a complete textbook-scale world model;
- authoritative minimap retrieval scaling;
- reasoning over arbitrarily large or cyclic fields;
- complete cross-domain abstraction discovery;
- general intelligence.

`LTM-ARCH-1.4` is therefore the sole current normative architecture for
Parasite 0.2. The terminal prototype demonstrates a usable local bootstrap,
while the full textbook/world-model demonstration remains future work. This
vision does not promote unrestricted language, large-scale retrieval, cyclic
optimization, broad knowledge, autonomous agency, consciousness, or AGI.

## 11. The next decisive demonstration

The clearest end-to-end test of this vision is:

```text
one substantial textbook
→ frozen attention-assisted source-faithful compiler
→ persistent Mumbrane field
→ deterministic minimaps
→ unseen factual and multistep questions
→ request compilation
→ latent optimization
→ independent evidence-completeness and state verification
→ constrained natural-language decoder
```

The experiment must report compiler fidelity, Mumbrane count, minimap coverage,
retrieval completeness, reasoning accuracy, accepted precision, abstention,
verification agreement, latency and memory. It must distinguish compiler,
routing, optimization and decoder failures.

Passing that test would demonstrate the central vision on one bounded knowledge
domain. It would not by itself prove unrestricted language understanding or
general intelligence, but it would show that compiled data can function as a
persistent world model for verified latent reasoning.

## Final principle

> Compile information faithfully. Preserve it as persistent Mumbranes. Derive
> topology and minimaps from the field. Compile each request once. Reason through
> latent optimization. Verify the complete result independently. Decode only
> what the verified state authorizes.
