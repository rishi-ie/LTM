# SEMANTIC-LTM-ARCH-1.2 — Joint Token-Role Runtime Architecture Lock

> **Status:** normative research architecture lock, published 2026-08-18.
>
> **Supersedes:** `SEMANTIC-LTM-ARCH-1.1`, recorded SHA-256
> `9b79c332fbbccf481f177650d949091485e47a096001a28b6aa8789ebf646348`.
>
> **Primary evidence:** [ISLQ-3](../experiments/reports/prototype/islq-3/report.md),
> result `a9c61112c0a19136ff667d69d0e91aea952485ba75b39bdb5f4cd7b3d1ceff87`.
>
> **Evidence boundary:** ISLQ-3 passed 32/32 cases and 32/32 paired controls,
> but that panel had already been observed through ISLQ-1 and ISLQ-2. This lock
> is regression-qualified, not blind-generalization-qualified.
>
> **Product boundary:** this document does not supersede
> [LTM-ARCH-1.4](architecture-lock-v2.md), promote production, or modify
> Parasite v19.

Normative **MUST**, **MUST NOT**, **SHOULD**, and **MAY** have their standards
meanings. “Tested” means directly exercised by the immutable ISLQ-3 run.
“Open” means required for a stronger successor, not already proven.

---

## 1. Locked thesis

~~~text
compile
explicit natural-language bytes
→ frozen tokenizer and contextual encoder
→ immutable uncompressed contextual-token field

execute
token field + structured endpoints + active dimensions
→ exhaustive sentence hypotheses
→ one identity-role binding per factual hypothesis
→ exhaustive joint latent states
→ relation-specific and real unknown witnesses
→ categorical relation probabilities
→ witness-scoped positive BEA factors
→ unchanged Parasite v19 equilibrium
→ verification → authorization → deterministic decoding
→ encoder-free replay
~~~

The compiler does not publish entities, facts, polarity, rules, relations,
proofs, BEA factors, or answers. Runtime dimensions define the bounded concept
and operator vocabulary. Runtime enumerates interpretations, binds identity
inside each factual interpretation, and finds the lowest-energy witness for
each possible relation and for unknown.

The relation registry is exactly:

~~~text
same_meaning
entails
contradicts
unknown
~~~

The first three are explicit categorical candidates. `unknown` is the best
real no-relation latent witness, not an arbitrary constant and not a BEA atom.

The central rule is:

> Identity, semantic role, and relation are evaluated inside the same latent
> state. Mutually exclusive relation labels compete categorically; losing
> labels are never converted into synthetic negative claims.

---

## 2. Tested boundary and non-claims

### 2.1 Directly tested

- Two to four explicit sentences per field.
- At most 32 content WordPieces per sentence, plus special tokens.
- Exactly three active concepts per tested request; architectural maximum three.
- Positive and explicitly negated unary facts.
- Positive two-concept conjunctions.
- Positive universal unary implications.
- Same meaning, directional entailment, contradiction, and unknown.
- Direction reversal, one-hop and two-hop reachability, and missing premises.
- Shared document vocabulary that must not become subject identity.
- Every ordered endpoint pair and every registered relation.
- Unchanged Parasite v19 solve and verify.
- Deterministic authorization, decoding, and replay.
- Zero request-time encoder calls, network calls, and v19 changes.

The 32 cases and 32 controls contained four of each:

~~~text
same meaning
conjunction entailment
contradiction
direction reversal
one-hop entailment
two-hop entailment
missing premise
identity distractor
~~~

### 2.2 Tested ontology

| Canonical dimension | Registered alias |
| --- | --- |
| `amber` | `amber-marked` |
| `archive-cleared` | `cleared for archives` |
| `baker` | `bread maker` |
| `cobalt` | `cobalt-marked` |
| `greenhouse-cleared` | `cleared for greenhouses` |
| `inspected` | `inspection-complete` |
| `locked` | `secured` |
| `poet` | `verse writer` |
| `reviewed` | `review-complete` |
| `steward` | `ledger steward` |
| `violet` | `violet-marked` |
| `warden` | `orchid warden` |

Operator lexicon:

~~~text
negation: not
conjunction: and
universal: every | all
~~~

Aliases and operators are runtime profile data. They are not persistent field
semantics.

### 2.3 Explicit non-claims

This lock does not establish unrestricted English, unseen-concept acquisition,
automatic ontology discovery, arbitrary paraphrase understanding, pronouns,
aliases, coreference, implicit or pragmatic premises, modality, metaphor,
sarcasm, counterfactuals, temporal/numerical/spatial logic, disjunction,
existential quantification, negated universal rules, cyclic reasoning,
large-scale retrieval, production readiness, consciousness, AGI, or general
intelligence. It is not a fresh blind natural-language result.

Low energy means consistency with the registered field/profile, not truth
independent of the sources and ontology.

---

## 3. Invariants

1. Persistent representation is request-independent and topology-neutral.
2. Ordered contextual token rows, exact bytes, offsets, IDs, and provenance are
   persistent authority; sentence pooling cannot replace them.
3. Runtime meanings, roles, rules, proofs, relations, and factors are ephemeral.
4. Every bounded hypothesis, joint state, ordered pair, and relation participates.
5. Identity is selected per factual hypothesis before relation evaluation.
6. A shared residual word is not identity unless that serial wins the identity
   role independently in both endpoints.
7. Unknown is the cheapest valid no-relation or identity-mismatch state.
8. Relation labels form one categorical distribution.
9. Categorical competition does not create negative BEA claims.
10. Negative BEA evidence can represent only direct source-grounded opposition;
    that extension was not exercised in ISLQ-3.
11. Reachability is computed inside each witness. Generic all-triples
    composition factors are forbidden.
12. Parasite v19 remains unchanged and is the BEA equilibrium authority.
13. Projection structure, lowering, and BEA state verify before authorization.
14. Decoding cannot add claims.
15. Identical sealed inputs produce identical decisions and replay.

---

## 4. Components and authority

~~~mermaid
flowchart LR
  S["Exact source bytes"] --> C["Frozen BGE encoder"]
  C --> F["Uncompressed contextual-token field"]
  Q["Structured request + active dimensions"] --> H["All sentence hypotheses"]
  F --> H
  H --> J["Joint identity-role states"]
  J --> W["Relation and unknown witnesses"]
  W --> P["Categorical probabilities"]
  P --> L["Positive witness-scoped BEA factors"]
  L --> B["Unchanged Parasite v19"]
  W --> PV["Projection/lowering verifier"]
  B --> BV["v19 verifier"]
  PV --> A["Authorization"]
  BV --> A
  A --> D["Deterministic decoder"]
~~~

Components:

1. frozen contextual compiler;
2. immutable uncompressed token field;
3. runtime hypothesis generator;
4. joint latent optimizer;
5. BEA adapter and unchanged equilibrium;
6. verification, authorization, decoding, and replay boundary.

Authority order:

~~~text
trusted root/source envelope
> exact bytes and provenance
> tokenizer/encoder identity
> contextual token rows
> sealed runtime profile
> exhaustive latent-state trace
> verified categorical program
> verified BEA certificate
> authorization
> rendered response
~~~

---

## 5. Frozen representation root

### 5.1 Encoder

~~~text
model: BAAI/bge-large-en-v1.5
revision: d4532f2586b716fbde44bc9fb1c5f4e4e0f590cb
family: BERT
hidden size: 1,024
layers: 24
heads: 16
intermediate size: 4,096
maximum positions: 512
execution: CPU, evaluation mode
gradients/request-time calls: disabled
~~~

Pinned hashes:

~~~text
model manifest
e52d1bd1b35ccc34fd4855c8f605eb23268529cf40842e1be19764275d431a6d
model.safetensors
45e1954914e29bd74080e6c1510165274ff5279421c89f76c418878732f64ae7
config.json
446712fac367857b4b1302762fe1cd7bfa8b3c4b77b4dc5d77c4025407660896
tokenizer.json
d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66
tokenizer_config.json
9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3
vocab.txt
07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3
~~~

The full model directory belongs to the manifest. Mutable revisions are
forbidden after acquisition.

### 5.2 Tokenization and token rows

Tested call:

~~~python
tokenizer(
    texts,
    padding=True,
    truncation=False,
    return_offsets_mapping=True,
    return_special_tokens_mask=True,
    return_tensors="pt",
)
~~~

Padded length including special tokens MUST be at most 34. Keep rows whose
attention mask is active, special-token mask is false, and offset end exceeds
offset start. For final hidden state (h_{it}\in\mathbb R^{1024}):

\[
\hat h_{it}=h_{it}/\|h_{it}\|_2.
\]

The tested implementation converts to float64 before normalization. Nonfinite
or zero-norm rows must fail. No pooled sentence vector is semantic authority.

### 5.3 Persistent record

Each persistent token record contains token anchor, token ID, source/sentence
IDs, character and UTF-8 byte spans, position/window ownership, normalized
contextual row, and source/model/numeric hashes.

The compiler MUST NOT publish identity role, concept assignment, fact,
polarity, conjunction, rule, reachability, relation, unknown witness, BEA
factor, equilibrium, or answer.

ISLQ-3 exercised immutable in-memory BGE token rows. It did not separately
requalify BGE-specific atomic disk publication. Content-addressed publication,
crash atomicity, and multi-window ownership remain inherited mechanical
requirements from the SVF compiler experiments.

---

## 6. Request and profile

Tested request:

~~~text
case/request ID
ordered subject sentence index
ordered object sentence index
three active canonical dimensions
relation registry
standard reality/global scope
64 BEA sweeps
~~~

Natural-language question parsing was not tested. Endpoints and dimensions are
structured inputs.

Profile identity commits to the model/tokenizer manifest, concepts and aliases,
operator words, structural registry, all equations and coefficients, serial
domain, relation precedence, temperature, limits, and profile hash. Any change
creates a new profile revision.

---

## 7. Span enumeration and serial identity

Enumerate every contiguous retained-token span of one to four tokens. Surface
bytes run from the first token character start through the last token end. A
span must contain an alphanumeric and start/end at source or non-alphanumeric
boundaries.

Normalize:

~~~text
Unicode NFC → casefold → collapse Unicode whitespace → strip
~~~

For normalized surface (n), ordered token IDs (I), and token count (m):

\[
serial=SHA256(\texttt{"islq-identity-serial/1"},n,I,m).
\]

This is exact textual/token identity, not alias or coreference identity.

Structural registry:

~~~text
a all an and according confirms every is not of record register reports
states that the to
~~~

A residual span is excluded if it is structural, overlaps a hypothesis's
occupied concept/operator interval, or contains any structural normalized word.

---

## 8. Exhaustive sentence hypotheses

Let active dimensions be (\mathcal K), (K\le3). Find the earliest exact
canonical/alias span for each dimension and earliest operator span. Define:

\[
A(x)=0.99\text{ if present, otherwise }0.01.
\]

Let (p_k=A(concept_k)), (n=A(not)), (c=A(and)), and
(u=A(every\ or\ all)).

Positive fact:

\[
score(fact(k,+))=\max(10^{-9},p_k(1-n)(1-u)(1-c)).
\]

Negative fact:

\[
score(fact(k,-))=\max(10^{-9},p_kn(1-u)).
\]

Positive conjunction for (k<l):

\[
score(conjunction(k,l))=\max(10^{-9},p_kp_lc(1-u)).
\]

For ordered (k\ne l):

\[
direction(k,l)=
\begin{cases}0.99,&start(k)<start(l)\text{ and both exist}\\0.01,&otherwise,
\end{cases}
\]

\[
score(rule(k\rightarrow l))=\max(10^{-9},p_kp_lu\,direction(k,l)).
\]

Unknown:

\[
score(unknown)=
\begin{cases}0.01,&\text{any active concept exists}\\0.99,&\text{none exists.}
\end{cases}
\]

Occupied intervals are concept and required operator spans. Unknown has no
atoms, rule, intervals, or identity.

Hypothesis count:

\[
H(K)=2K+\binom K2+K(K-1)+1,
\qquad H(3)=16.
\]

Every hypothesis is content-hashed. None is pruned.

This matching is a runtime registered-vocabulary mechanism, not learned
semantic classification. BGE did not decide the tested concept, polarity,
conjunction, or rule labels.

---

## 9. Latent identity-role binding

Each fact/conjunction hypothesis selects exactly one residual span when one
exists. Rules and unknown have no binding.

For candidate (s) and hypothesis (h):

\[
center(s)=(start(s)+end(s))/2,
\]

\[
proximity(s,h)=\max_{q\in occupiedCenters(h)}\frac1{1+|center(s)-q|},
\]

with zero for no occupied center;

\[
specificity(s)=\min(1,|normalized(s)|/12),
\]

\[
coverage(s)=\min(1,tokenCount(s)/4),
\]

\[
R(s,h)=0.5\,proximity+0.3\,specificity+0.2\,coverage.
\]

Choose descending by role weight, normalized character length, token count,
then serial. Store serial, surface, token start/end, and weight.

Cross-sentence logic may use only these selected bindings. It may not search
all residual spans for a convenient shared token.

Binding energy:

\[
E_{bind}(X)=\sum_{i:b_i\ne\varnothing}-\log(\max(R(b_i,h_i),10^{-12})).
\]

The tested role function is positional and lexical. It does not use contextual
vector cosine or attention geometry. This is an exact statement of the passing
implementation.

---

## 10. Joint latent field state

For (M) sentences:

\[
\mathcal X=\mathcal H_1\times\cdots\times\mathcal H_M.
\]

At (M=4,K=3):

\[
|\mathcal X|=16^4=65,536.
\]

Every state is evaluated without retrieval, top-k, beam search, or early
semantic selection.

\[
E_{base}(X)=\sum_i-\log(\max(score(h_i),10^{-12}))+E_{bind}(X).
\]

Selected rules are `(sentence, antecedent, consequent)`. Reject a state if a
depth-first active-stack check finds a dimension cycle.

Seed positive and negative maps from the left endpoint atoms. For three rounds,
process selected rules in sentence order. If antecedent is positive-reachable
and consequent is not, add the consequent and append that rule sentence to its
proof path. Stop at fixed point. Negative atoms do not propagate through
positive universal rules.

---

## 11. Relation derivation and identity gate

Relations require factual/conjunction endpoints. Let their signed atom sets be
(A_i,A_j). Precedence is:

~~~text
same_meaning → contradicts → entails → no relation
~~~

Same meaning:

\[
A_i=A_j.
\]

Contradiction holds when a right atom's inverse is directly present or
polarity-matched inverse-reachable on the left.

Entailment holds when every right positive atom is left positive-reachable and
every right negative atom is directly left negative. Extra left atoms do not
penalize entailment.

Even a derivable relation is inapplicable unless both selected identity
bindings exist and:

\[
serial(b_i)=serial(b_j).
\]

Identity weight:

\[
I(i,j,X)=\sqrt{R(b_i,h_i)R(b_j,h_j)}.
\]

Relation energy:

\[
E_r(i,j,X)=E_{base}(X)-\log(I(i,j,X)).
\]

Minimum witness:

\[
E^*_{ijr}=\min_{X:r(i,j)\land serial(b_i)=serial(b_j)}E_r(i,j,X).
\]

The witness stores state/hypothesis hashes, serial, bindings, identity weight,
proof-path sentence IDs, energy, and trace hash.

---

## 12. Genuine unknown

A fixed unknown penalty is forbidden. A state is an unknown witness when no
relation is derivable or a derivable relation has absent/different endpoint
identity bindings.

\[
E^*_{ij0}=\min_{X:no\ applicable\ relation(i,j)}E_{base}(X).
\]

Unknown records state hash, reason (`no_relation` or `identity_mismatch`), both
bindings, and energy. Cyclic states cannot contribute.

---

## 13. Categorical probabilities

For pair ((i,j)):

\[
\mathbf E_{ij}=[E^*_{same},E^*_{entail},E^*_{contra},E^*_{unknown}].
\]

Unavailable explicit witnesses have (+\infty). With (T=0.1):

\[
p_{ijc}=\frac{\exp(-(E_{ijc}-E_{min})/T)}
{\sum_d\exp(-(E_{ijd}-E_{min})/T)}.
\]

Float64 accumulation is required. Infinite candidates get zero. The invariant
is:

\[
p_{same}+p_{entail}+p_{contra}+p_{unknown}=1
\]

within (10^{-12}) in the tested verifier.

Softmax does not select a relation. All three explicit candidates go to BEA.
Unknown is expressed when no explicit candidate crosses v19's threshold.

---

## 14. Exhaustive categorical BEA lowering

For (M) sentences, enumerate all (M(M-1)) ordered pairs and three explicit
relations:

\[
A=3M(M-1)\le36.
\]

Each atom is:

~~~text
predicate: relation
arguments: subject index, object index, relation ID
sort: Relation
~~~

Emit exactly one positive `asserts` factor per atom:

~~~text
inputs: empty
outcome polarity: +1
authority: 1
confidence: categorical positive mass
base weight: 1
source/group: left endpoint
provenance: exact left sentence span
~~~

Therefore:

\[
F=3M(M-1)\le36.
\]

### 14.1 Forbidden synthetic negatives

If one relation wins, losing relations MUST NOT become negative assertions.
Categorical loss is not source evidence of `not relation`. This repaired
ISLQ-2, where negative losing labels appeared as answer alternatives.

### 14.2 Forbidden generic composition

The tested adapter emits no `all_implies` factor. One-/two-hop reasoning is
inside each minimum-energy witness and sealed proof path. Generic factors over
every sentence triple create artificial cycles and are forbidden. This
repaired ISLQ-1.

### 14.3 Direct opposition extension — open

A future profile may emit a negative factor only for direct source evidence
opposing that same claim. It requires separate tension, provenance,
source-group, and decoder qualification. ISLQ-3 did not exercise it.

---

## 15. Unchanged Parasite v19

Runtime identity:

~~~text
3f05318b2f2ba681532f4d8caea3257e42e8518d8e02d1b180fae53184d3a827
~~~

Relevant root/request constants:

~~~text
root: parasite-root/bea-19
maximum atoms: 2,048
maximum factors: 4,096
maximum premises: 8
maximum depth: 20
root maximum sweeps: 256
request sweeps: 64
residual tolerance: 1e-8
objective tolerance: 1e-10
activation threshold: 0.5
tension threshold: 0.5
alternative margin: 0.05
~~~

The optional root language compiler is not used.

\[
w_f=\min(1,authority_f\,confidence_f\,baseWeight_f).
\]

Within one independent-source group v19 takes maximum mass; across groups it
uses noisy-OR. Tension is the minimum of positive and negative atom state.

\[
E_{BEA}(X)=\sum_f(f_f-\bar f_f)^2+
\sum_{a,s}(x_{a,s}-\bar x_{a,s})^2+
\sum_a(t_a-\bar t_a)^2.
\]

Dispositions:

~~~text
no explicit activation ≥0.5 → unknown
one verified candidate      → answer
direct support + opposition → tension
near-equal candidates       → alternatives
cycle                       → unsupported_cycle
non-convergence             → incomplete_equilibrium
verification disagreement  → quarantine
~~~

ISLQ-3 produced only `answer` and `unknown`.

---

## 16. Verification

### 16.1 Projection structural verifier — tested

It checks relation count (3M(M-1)), unknown count (M(M-1)), finite stored
energies, equal endpoint serials in relation witnesses, identity weight in
((0,1]), four-way mass normalization within (10^{-12}), and a certificate
hash over counts, state hash, unknowns, relations, and failures.

### 16.2 Lowering structural verifier — tested

It checks atom count equals relation count, factor count equals atom count,
every operator is `asserts`, every input list is empty, every outcome polarity
is positive, and a certificate hash over generation/atom/factor IDs/failures.

### 16.3 BEA verifier — tested

Unchanged v19 independently recomputes hashes, applicability, acyclicity,
factor/atom targets, source normalization, trajectory, objective, residual,
candidates, disposition, support/opposition, and counterfactual removal.

### 16.4 Exact limitation

ISLQ-3's projection verifier validates sealed trace structure. It does not
independently rerun BGE, span/hypothesis/state enumeration, identity scoring,
or energy minimization from bytes. Fully independent semantic reconstruction
is open and must not be claimed from this run.

---

## 17. Authorization, decoder, replay

Authorization requires projection verification, lowering verification, and
v19 verification. The bundle contains disposition, selected claims,
alternatives/uncertainty, provenance, certificate hashes, and authorization
hash. The deterministic decoder emits only authorized claim IDs.

Replay reuses sealed projection and BEA field/request, calls no tokenizer or
encoder, reruns v19 solve/verify, reauthorizes/rerenders, and requires identical
certificate, authorization, and canonical response.

ISLQ-3 replay agreement was `1.00`; request-time model calls were zero. Hostile
import-level model-loader isolation was not tested and remains open hardening.

---

## 18. Contracts

| Contract | Lifetime | Content |
| --- | --- | --- |
| EncoderRoot | immutable | model/tokenizer/config/numeric hashes |
| SourceRecord | persistent | exact bytes, context, source authority |
| TokenAnchor | persistent | token ID, offsets, position, vector row |
| VectorFieldGeneration | persistent | immutable uncompressed token field |
| RuntimeProfile | immutable | aliases, operators, equations, limits |
| RuntimeRequest | request | field/profile hashes, endpoints, dimensions |
| SentenceHypothesis | ephemeral | kind, atoms/rule, score, occupied spans |
| IdentityRoleBinding | ephemeral | serial, surface, span, role weight |
| LatentFieldStateTrace | replayable | hypotheses, bindings, rules, energy |
| ConditionalRelationWitness | replayable | state, identity, proof, energy |
| UnknownWitness | replayable | state, reason, bindings, energy |
| CategoricalRelationTrace | replayable | four energies/masses and witness |
| RuntimeFieldProgram | replayable | all pairs, traces, BEA lowering |
| ProjectionCertificate | replayable | projection structural agreement |
| EquilibriumCertificate | replayable | v19 state agreement |
| AuthorizedResultBundle | replayable | disclosure authority |
| RenderedResult | output | contained deterministic response |

All identities are domain-separated canonical SHA-256.

---

## 19. Reference APIs and storage

~~~python
compile_token_field(sources, encoder_root) -> VectorFieldGeneration
publish_generation(field, expected_parent) -> PublicationReceipt
prepare_request(field_hash, endpoints, dimensions, profile_hash) -> RuntimeRequest
enumerate_spans(field, request) -> tuple[TokenSpan, ...]
enumerate_hypotheses(field, request, profile) -> tuple[SentenceHypothesis, ...]
bind_identity_roles(hypotheses, spans, profile) -> tuple[IdentityRoleBinding, ...]
enumerate_joint_states(hypotheses, bindings, limits) -> tuple[LatentFieldStateTrace, ...]
project_relations(states, request, profile) -> RuntimeFieldProgram
lower_categorical_program(program, bea_root) -> tuple[FieldGeneration, RequestProgram]
verify_projection(program) -> ProjectionCertificate
verify_lowering(program, bea_field) -> LoweringCertificate
solve_bea(bea_field, bea_request, root) -> EquilibriumCertificate
verify_bea(bea_field, bea_request, root, proposed) -> EquilibriumCertificate
authorize(projection, lowering, bea) -> AuthorizedResultBundle
decode(bundle) -> RenderedResult
replay(program, bea_field, request, encoder_available=False) -> RenderedResult
~~~

~~~text
semantic-ltm/
  roots/<hash>.json
  encoders/<manifest-hash>/
  sources/<source-hash>.bin
  fields/<field-hash>/{manifest,anchors,contextual-tokens.f32,report}
  profiles/<profile-hash>.json
  requests/<request-hash>.json
  programs/<program-hash>.json
  certificates/{projection,lowering,bea}/<hash>.json
  authorizations/<hash>.json
  results/<hash>.json
~~~

Fields are immutable. All execution artifacts are append-only and cannot
mutate memory.

---

## 20. Complexity and limits

For (N_i) tokens, spans of length at most four:

\[
S_i=\sum_{m=1}^{4}\max(0,N_i-m+1)=O(4N_i).
\]

\[
|\mathcal X|=\prod_i|\mathcal H_i|\le16^4=65,536.
\]

\[
A=F=3M(M-1)\le36.
\]

Tested limits:

~~~text
sentences: 2–4
content WordPieces/sentence: ≤32
active dimensions: 3
span length: 1–4
hypotheses/sentence: 16
joint states: ≤65,536
reachability rounds: 3
relation atoms/factors: ≤36 each
BEA sweeps: 64
~~~

Increasing a semantic limit or adding approximate search requires a new
qualification.

---

## 21. Security and failure laws

Source bytes cannot select profiles, define code, change coefficients/limits,
access credentials/network, mutate roots, call request-time models, alter
verifiers, or mutate fields.

| Condition | Required behavior |
| --- | --- |
| invalid UTF-8/hash | compilation rejection |
| model/tokenizer mismatch | quarantine |
| token overflow | reject/unknown; never silent truncation |
| no active concept | unknown dominates |
| no identity binding | relation inapplicable; unknown |
| identity mismatch | relation inapplicable; unknown |
| cyclic rule state | exclude state |
| no finite unknown | quarantine |
| mass normalization failure | quarantine |
| synthetic negative label factor | reject lowering |
| generic composition input | reject tested lowering |
| non-convergence | incomplete equilibrium |
| verifier/hash disagreement | quarantine |
| decoder claim addition | fallback/quarantine |
| model/network call or field mutation | integrity failure |

No failure becomes an answer.

---

## 22. Correctness properties

Topology neutrality:

\[
C(S,q_1)=C(S,q_2)=C(S).
\]

Joint identity:

\[
witness_r(i,j)\Rightarrow b_i,b_j\ne\varnothing
\land serial(b_i)=serial(b_j).
\]

Real unknown:

\[
E^*_{ij0}=\min_{X\in\mathcal X_0(i,j)}E_{base}(X).
\]

Categorical normalization:

\[
\sum_{c\in\{same,entail,contra,unknown\}}p_{ijc}=1.
\]

No synthetic negation:

\[
p_r<p_s\not\Rightarrow negativeFactor(r).
\]

Witness scope: every transitive relation has an acyclic proof path inside its
minimizing state; no cross-witness composition is implied.

Field immutability, deterministic lowering, claim containment, and
encoder-free replay are mandatory.

---

## 23. Evidence lineage

| Experiment | Result | Locked consequence |
| --- | --- | --- |
| SVF A01–A12 | pass | mechanical contextual-field laws retained |
| SBQ-1 | fail | trained relation head removed as authority |
| ODQ-1 | pass | optimization-defined controlled coordinates validated |
| ODQ-BEA-1 | pass | controlled v19 integration/authorization validated |
| RDFQ-1 | fail | centroid-difference dimensions rejected |
| RDFQ-2 | fail | compressed semantic subspaces rejected |
| JTRQ-1 | fail | uncompressed tokens retained; unary entity role rejected |
| JTRQ-2 | fail | arbitrary shared-span binding rejected |
| ISLQ-1 | fail | fixed unknown and generic composition rejected |
| ISLQ-2 | fail | real unknown retained; synthetic negative labels rejected |
| ISLQ-3 | pass | joint identity role + categorical lowering locked |

Pinned results:

~~~text
ODQ-1 7982616d3b05d68ad2a4a2196880f608997911f34f4c4fd7ad69a629b8fd86a0
ODQ-BEA-1 5452d937fa6ab1eddabb463ea4e212b83718a45f48e14e9f6de80e85fe8ad60c
ISLQ-1 89523041894bac3a8ff0c179ff27ccad4e3a2910d3b188c196e9d810b0c18edb
ISLQ-2 7be4bf7b20b680be848a1b952396a5edefe80108efe617b1bfeb569bd7ba8965
ISLQ-3 a9c61112c0a19136ff667d69d0e91aea952485ba75b39bdb5f4cd7b3d1ceff87
~~~

---

## 24. ISLQ-3 result and completion status

~~~text
classification: ISLQ-3-A — JOINT CATEGORICAL PIPELINE PASS
cases: 32/32
controls: 32/32
projection agreement: 1.00
BEA agreement: 1.00
replay agreement: 1.00
incorrect accepted answers: 0
counterexamples: 0
request-time model calls: 0
network calls: 0
v19 changes: 0
tests: 26/26
runtime: 9.676 seconds
peak RSS: 4,352,524,288 bytes
~~~

Artifacts:

~~~text
result identity a9c61112c0a19136ff667d69d0e91aea952485ba75b39bdb5f4cd7b3d1ceff87
result.json de416c0f219dcc8bed2c71aafa734e05e14c7fc64fd2cbc7ed6be48394873d51
executions.json d3e2a2b1c0106da7cbc1d3f045fe9bfdfa596fd1200be972251936c12805b138
counterexamples.json 4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945
manifests.json 1c49996cfe856887c8b9f50a004bec4ec97e2059a97f6c3f050da7d73f176caf
~~~

The ISLQ-3 manifest pins Architecture 1.1 because the run preceded this
successor. Architecture 1.2 is the post-result lock of the passing mechanism;
it does not alter that manifest.

| Component | Status |
| --- | --- |
| frozen contextual encoder | pinned/exercised |
| uncompressed token authority | exercised in memory; disk publication inherited mechanically |
| runtime aliases/operators | directly passed in registered vocabulary |
| exhaustive hypotheses/states | directly passed |
| latent identity-role selection | directly passed |
| polarity/conjunction/direction | directly passed |
| one-/two-hop reachability | directly passed |
| real unknown witness | directly passed |
| categorical relation competition | directly passed |
| witness-scoped BEA lowering | directly passed |
| v19 equilibrium/verification | directly passed |
| authorization/decoder/replay | directly passed |
| independent semantic reconstruction | open |
| direct signed-source tension in ISLQ path | open |
| fresh blind natural-language panel | open |

The bounded repair pipeline is complete and passing. A broader natural-language
completion claim requires a post-freeze independently authored blind panel.

---

## 25. Reproduction

~~~bash
PYTHONPATH=experiments/packages/Parasite-SVF-BEA-0.1/src:runtime/src \
  .venv/bin/python -m pytest -q \
  experiments/packages/Parasite-SVF-BEA-0.1/tests
~~~

~~~bash
PYTHONPATH=experiments/packages/Parasite-SVF-BEA-0.1/src:runtime/src \
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false \
.venv/bin/python -m parasite_svf islq3-qualify \
  --base-model .models/bge-large-en-v1.5 \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/islq-3-new
~~~

Output directories must be new. Immutable r1 must never be overwritten.

~~~text
implementation: experiments/packages/Parasite-SVF-BEA-0.1/src/parasite_svf/islq3.py
verifier: experiments/packages/Parasite-SVF-BEA-0.1/src/parasite_svf/islq3_verify.py
test: experiments/packages/Parasite-SVF-BEA-0.1/tests/test_islq3.py
result: experiments/packages/Parasite-SVF-BEA-0.1/var/islq-3-r1
~~~

---

## 26. Change control

New architecture and qualification identities are required for any change to:

- encoder/tokenizer/revision/hash or vector numeric law;
- active-dimension count, ontology aliases, operators, or structural words;
- hypothesis kinds, equations, coefficients, floors, or ordering;
- serial normalization/domain;
- identity candidates, role equation, coefficients, or tie order;
- state energy, cycle law, reachability depth, or rule ordering;
- relation precedence/derivation or unknown definition;
- categorical temperature/mass law;
- BEA atom/factor polarity, confidence, provenance, or signed opposition;
- v19 root/solver/verifier/authorization/decoder;
- verification independence, isolation, limits, or replay boundary.

Editorial corrections require a new document hash. Experiment reports/results
remain immutable.

---

## 27. Final locked statement

Semantic-LTM 1.2 persists exact contextual token rows without persistent
semantic interpretation. A sealed runtime profile supplies the active concept
and operator vocabulary. Runtime enumerates every bounded sentence hypothesis,
selects one identity serial within each factual hypothesis, evaluates every
joint latent field state, rejects cyclic rule states, and constructs positive
reachability paths.

For every ordered endpoint pair it finds minimum-energy witnesses for
`same_meaning`, `entails`, `contradicts`, and real `unknown`. These four form
one categorical distribution. All explicit relations enter unchanged Parasite
v19 as positive witness-scoped assertions. Losing labels are not synthetic
negative claims, and proof paths do not become an unconditional composition
graph.

Structural projection/lowering verification and full v19 verification gate
authorization. The deterministic decoder discloses only authorized claims;
replay reproduces them without calling the encoder.

This exact mechanism passed ISLQ-3's complete registered regression panel and
is the locked bounded architecture. It does not by itself establish fresh
blind or unrestricted natural-language generalization.
