# Latent Topology Models — Core Vision

> **Status:** normative mission and prototype contract; not a capability claim
>
> **Recorded:** 2026-08-16
>
> **Current architecture:** [`LTM-ARCH-1.4`](architecture/architecture-lock-v2.md)

## The idea

A Latent Topology Model turns a body of supplied information into a persistent,
structured field. A question is represented inside that same field. The field
then undergoes query-conditioned dynamics that select a new state. The answer is
decoded only from the selected state and the factors that caused it to be
selected.

```text
documents or data
→ compile into a predefined field structure
→ persistent information field

user question
→ compile into the same field structure
→ query-conditioned field
→ optimize / settle / solve
→ selected latent state
→ verified active factors
→ decoded answer
```

The field is the system's supplied world model. Its structure determines what
can interact, its factors determine which states are compatible, and its
dynamics determine which compatible state is selected for a question.

The core claim to demonstrate is:

> A structured field compiled from supplied data can be conditioned by a
> question, can settle into a reproducible state that best satisfies the
> applicable field constraints, and can decode a coherent answer whose content
> is determined by that state rather than by factual knowledge hidden in a
> generative model's weights.

## 1. The field has a predefined structure

Before data is compiled, the field has a versioned schema defining the kinds of
units, relations, variables, constraints and factors it can contain. Compilation
places supplied information into this structure; it does not invent a new
structure for every question.

At minimum, the structure must be able to represent:

- exact source evidence and provenance;
- content units such as claims, observations, definitions and events;
- entities, values and explicit relationships;
- polarity, uncertainty, conditions, attribution, scope and time;
- agreement, opposition and unresolved ambiguity;
- registered operators or factor laws used by the field dynamics.

The current architecture calls persistent field units **Mumbranes**. That name
and its concrete schema may change without changing this vision.

## 2. Compilation constructs the field

Compilation transforms documents or data into field units and factors while
retaining an exact path back to the supplied source.

```text
source
→ candidate interpretation
→ grounding and structural validation
→ atomic field update
```

The compiler may use a pretrained model for language perception, but model
output is only a proposal. Accepted persistent content must be grounded in the
source or stored explicitly as unresolved opaque evidence. The compiler must
not silently promote a plausible interpretation into a field fact.

Adding, correcting or retracting supplied information changes the field without
retraining the field dynamics.

## 3. The question enters the same field

A user question is compiled into request-scoped field units, variables and
clamps. It uses the same identities, types, relations and factor vocabulary as
the persistent field.

The question may specify:

- the unknown state or value to resolve;
- relevant scope, time, authority or reality;
- explicit constraints in the request;
- an allowlisted reasoning or response policy.

The question conditions a request-time field state. It does not rewrite the
persistent source field.

## 4. Field dynamics select a state

Once the question is present, the runtime applies a registered field procedure.
Depending on the field law, this may be described as energy minimization,
constraint satisfaction, attractor dynamics, equilibrium search or exact
solving.

The name is secondary. The required behavior is:

1. construct the query-conditioned variables and applicable factors;
2. evaluate their joint compatibility;
3. search for the best admissible state;
4. retain the active units, relations and factor contributions;
5. expose alternatives, contradictions or insufficient support;
6. produce a reproducible state and objective value.

The selected state must be a result of the compiled field, the question and the
registered dynamics. A language model may not secretly choose the result.

### What “the entire field” means

The entire persistent field is authoritative, but every field unit does not
need to be materialized in every numerical step. Exact partitioning, indexes or
associative retrieval may construct a smaller active problem only when the
runtime can account for excluded information and demonstrate that decisive
applicable factors were not silently removed.

Therefore whole-field participation means:

- every applicable field unit is eligible to affect the result;
- excluded units have a reproducible exclusion reason or coverage certificate;
- adding irrelevant information does not change the result;
- adding, removing or changing decisive information can change the result;
- the persistent field remains unchanged by a query.

## 5. Satisfaction is conditional, not forced agreement

“Satisfy all the data” does not mean that contradictory sources are forced into
one harmonious answer. It means that the selected state is evaluated against
all applicable factors defined by the field structure.

If the applicable data is mutually compatible, the state should satisfy it. If
it is incomplete, ambiguous or contradictory, the state must preserve that
condition through uncertainty, alternatives, tension or abstention.

Low energy or a high score is not by itself proof. Hard structural constraints,
source boundaries and verification remain authoritative.

## 6. The selected state explains the answer

The output of the dynamics is not merely an answer string. It is an inspectable
state containing:

- the selected conclusion or unresolved alternatives;
- the field units activated for the question;
- the factors that favored or opposed the selected state;
- exact supporting and conflicting evidence;
- objective values, margins and residuals where applicable;
- a derivation or replay object sufficient for independent verification.

This state is the semantic authorization boundary for decoding.

## 7. Decoding communicates the state

The decoder converts the verified selected state into a useful response. It may
use deterministic templates, a small local model or a constrained language
model, but it receives only the authorized state and evidence required to
express it.

The decoder may improve presentation. It may not:

- add a factual claim absent from the selected state;
- omit a required contradiction, uncertainty or qualification;
- use unrelated field data or hidden parametric knowledge as evidence;
- change the result selected by the field dynamics.

Decoder failure must preserve the canonical state and fall back to a direct,
less fluent rendering.

## 8. Verification is independent of selection and prose

An independent verifier must reproduce or check:

- the field generation and question;
- the applicable factors and exclusions;
- the selected state and objective;
- hard constraints and factor contributions;
- supporting, opposing and missing evidence;
- the derivation from field state to authorized claims;
- the absence of persistent mutation during the request.

The verifier authorizes the semantic result before natural-language fluency is
considered. If it cannot verify the state, the runtime must not answer as though
the result were established.

## 9. Role of trained models

This vision does not require every component to be free of pretrained weights.
It requires a strict authority boundary:

- supplied data in the field is factual authority;
- field structure and registered dynamics are reasoning authority;
- pretrained models may propose language interpretations or render authorized
  states;
- pretrained hidden states, embeddings and generated prose are never factual
  authority on their own.

The prototype succeeds when changing the compiled data predictably changes the
answer without training new reasoning weights, while changing or disabling the
decoder cannot change the canonical semantic result.

## 10. Minimum complete prototype

The core vision is implemented in prototype form when one runnable system can:

1. compile a frozen multi-document corpus into a persistent structured field;
2. preserve exact evidence, provenance, qualifiers and explicit relations;
3. place unseen questions into the same field structure;
4. run genuine query-conditioned field dynamics;
5. produce direct, compositional, contradictory and unsupported outcomes;
6. expose every decisive active factor and relevant exclusion;
7. independently replay and verify the selected state;
8. decode no claim beyond the verified state;
9. answer repeatedly without changing the persistent field;
10. pass causal tests in which decisive evidence changes results while
    irrelevant evidence does not.

The minimum prototype is bounded. It does not need unrestricted language,
textbook scale, arbitrary reasoning depth or general intelligence. Its claim is
complete only for the frozen field structure, factor laws and evaluation domain
that it passes.

## Success criteria

A prototype evaluation must include at least:

- direct retrieval from one source;
- synthesis requiring two or more source units;
- an explicit contradiction or competing-source case;
- a scope or time distinction;
- an unsupported question that selects uncertainty or abstention;
- removal of decisive evidence causing the answer to change or disappear;
- addition and permutation of irrelevant evidence leaving the result stable;
- optimizer/verifier agreement and provider-free replay;
- zero decoder-added accepted claims;
- an unchanged persistent field hash across every question.

## Final principle

> Compile supplied information into a predefined persistent field. Put the
> question into that same field. Let registered dynamics select the state that
> best satisfies every applicable factor. Verify the complete state and its
> causal evidence. Decode only what that state authorizes.
