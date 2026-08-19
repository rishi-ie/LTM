# Moth Architecture 1.1 — Qualified Conversational Signed Reasoning

## Simple summary

Moth stores the user's exact conversation as immutable token evidence. At
question time, a reasoning dimension turns only explicitly registered facts
and rules into a signed factor graph. Parasite v19 then finds the equilibrium
of that graph. Moth reads the positive and negative activation of the asked
proposition and returns `true`, `false`, `tension`, or `unknown` together with
the exact facts and rules that produced it.

The encoder is used only when new user text is compiled. It is not called when
Moth reasons, verifies, answers, or replays an answer. Assistant output is not
evidence. Forgetting publishes a new session overlay that excludes the
specified earlier user turn.

MOTH-GRQ-3 directly qualified this pipeline for bounded, controlled natural
conversation, signed facts, one- and two-premise implications, contradictions,
missing premises, session isolation, conversation checkpoints, and chains of
up to eight rules.

## 1. Status and relationship to Architecture 1.0

Architecture 1.1 is a successor evidence lock. It does not alter or replace
the complete runtime definition in `MOTH-ARCHITECTURE-1.0.md`.

The preserved Architecture 1.0 file hash is:

```text
778727f3e1cd9c548d832b497f7bb41425984e7cb5d7b9dc1bdf805f8a15c281
```

Architecture 1.1 adds the directly qualified general signed-proposition
dimension, rule-enabled transport law, strict conversational-operation schema,
independent expectation oracle, and MOTH-GRQ-3 evidence.

The bounded claim is:

> Within the frozen controlled-natural-chat envelope, Moth can accumulate
> explicit signed facts and acyclic conditional rules across user conversation
> turns and use unchanged Parasite v19 equilibrium to derive a verified signed
> proposition that was not directly asserted.

This does not claim unrestricted language understanding, implicit premises,
commonsense, arbitrary program induction, cycles, probabilistic language,
pronoun resolution, or general intelligence.

## 2. Qualified pipeline

```text
controlled user conversation
→ immutable BGE token compilation
→ persistent generation + immutable session overlay
→ exact registered fact/rule grounding
→ signed proposition and rule-enabled atoms
→ source-normalized BEA factors
→ unchanged Parasite v19 equilibrium
→ independent projection reconstruction
→ independent signed fixed-point oracle
→ unchanged Parasite v19 verification
→ authorized true/false/tension/unknown
→ deterministic response and encoder-free replay
```

The persistent token field remains topology-neutral. It contains source bytes,
token IDs, offsets, contextual vectors, ownership, provenance, and hashes. It
does not persist propositions, rules, answers, decisions, or request topology.

## 3. Signed proposition model

The logical unit is

\[
p = holds(o,s),
\]

where \(o\) is an explicit object serial and \(s\) is an explicit state serial.
Canonical text is

\[
n(x)=strip(collapseWS(casefold(NFC(x)))).
\]

Domain-separated identities are

\[
I_o(x)=SHA256(\texttt{moth-grq/object/1}\Vert 0x00\Vert UTF8(n(x))),
\]

\[
I_s(x)=SHA256(\texttt{moth-grq/state/1}\Vert 0x00\Vert UTF8(n(x))).
\]

The proposition identity is the ordered pair

\[
p(x,s)=holds(I_o(x),I_s(s)).
\]

Each proposition has two independent state channels:

\[
x_p^+\in[0,1],\qquad x_p^-\in[0,1].
\]

The architecture is paraconsistent: positive and negative support may coexist.
Contradictory evidence therefore produces tension rather than allowing one
polarity to erase the other.

## 4. Conversational state

At checkpoint \(t\), the effective field is

\[
G_t=G_{persistent}\oplus G_{session,t}.
\]

Only user declarative statements enter \(G_{session,t}\). Assistant turns and
questions have evidence authority zero.

A forget operation is an explicit structured operation

```text
speaker: forget
turn_index: j
```

with the invariant

\[
0\le j<t
\]

and \(j\) must identify a still-active earlier user turn that compiled at least
one declarative statement. Forgetting publishes a successor overlay

\[
O_{t+1}=O_t\setminus\{turn_j\}.
\]

Historical overlays remain immutable and replayable.

## 5. Fact and rule lowering

A signed fact with polarity \(\sigma\in\{-1,+1\}\) lowers to

\[
asserts()\rightarrow p^\sigma.
\]

Every rule \(r\) receives a separate rule-enabled atom:

\[
enabled(r).
\]

The source sentence asserts the rule's availability:

\[
asserts()\rightarrow enabled(r)^+.
\]

A one-premise signed implication lowers to

\[
enabled(r)^+\land p^\sigma\rightarrow q^\tau.
\]

A two-premise conjunction lowers to

\[
enabled(r)^+\land p_1^{\sigma_1}\land p_2^{\sigma_2}
\rightarrow q^\tau.
\]

The enabled assertion carries the rule source's authority and independent
source grouping. The implication factor is dimension-owned with authority,
confidence, and base weight equal to one.

This prevents multiplicative attenuation across depth. For a chain of depth
\(d\), supported activation is bounded by the weakest decisive source:

\[
x_{q_d}=\min(x_{fact},x_{enabled(r_1)},\ldots,x_{enabled(r_d)}).
\]

It is not repeatedly multiplied by the session authority at every hop.

## 6. Source normalization

For factor \(f\), the effective support weight is

\[
w_f=\min(1,a_f c_f b_f),
\]

where \(a_f\) is authority, \(c_f\) confidence, and \(b_f\) base weight.

Within an independent-source group, duplicate support is normalized by maximum:

\[
m_{g,p}^{\sigma}=\max_{f\in g,\;out(f)=p^\sigma}(w_f z_f).
\]

Independent groups combine by noisy OR:

\[
x_p^\sigma=1-\prod_g(1-m_{g,p}^{\sigma}).
\]

Repeated statements by one conversational user share one source key and cannot
manufacture independent evidence.

## 7. Equilibrium dynamics

For an assertion factor,

\[
z_f=1.
\]

For an all-premises implication factor,

\[
z_f=\min_{\ell\in inputs(f)}x_\ell.
\]

Parasite v19 iterates factor activation and signed atom aggregation until its
registered residual tolerance is met or the sweep ceiling is reached. Moth does
not select truth before this solve. The pre-solve field contains no
`decision(true)`, `decision(false)`, or `decision(unknown)` atoms.

The queried proposition is the sole target. Its decoded disposition is

\[
true\iff x_p^+\ge0.5\land x_p^-<0.5,
\]

\[
false\iff x_p^-\ge0.5\land x_p^+<0.5,
\]

\[
tension\iff x_p^+\ge0.5\land x_p^-\ge0.5,
\]

\[
unknown\iff x_p^+<0.5\land x_p^-<0.5.
\]

Cycles, overflow, incomplete equilibrium, or verifier disagreement are not
silently decoded as ordinary unknowns.

## 8. Verification boundary

Authorization requires

\[
V_{projection}\land V_{oracle}\land V_{v19}.
\]

The projection verifier independently reconstructs:

- conversation bytes, sentence spans, and turn order;
- object and state serials;
- accepted and rejected facts and rules;
- signs, rule direction, conjunction membership, and graph depth;
- proposition and enabled-atom inventories;
- factor operators, inputs, outcomes, provenance, and hashes;
- field, request, target, and program identities.

The semantic oracle independently computes the complete signed fixed point. If
\(Q_d(p,\sigma)\) is support after depth \(d\), then a one-premise rule yields

\[
Q_{d+1}(q,\tau)=\max\left(
Q_d(q,\tau),
\min(Q_d(p,\sigma),Q_0(enabled(r),+))
\right).
\]

For conjunction:

\[
Q_{d+1}(q,\tau)=\max\left(
Q_d(q,\tau),
\min(Q_d(p_1,\sigma_1),Q_d(p_2,\sigma_2),Q_0(enabled(r),+))
\right).
\]

The unchanged Parasite verifier reconstructs applicability, the complete atom
and factor state, objective, residual, trajectory, selected target polarity,
and decisive-factor counterfactuals.

Any disagreement quarantines the result before decoding.

## 9. Strict panel and operation integrity

MOTH-GRQ-3 added an exact admission boundary because earlier experiment panels
encoded invalid conversational operations.

Before semantic execution, every blind artifact must pass:

- exact top-level, case, turn, and checkpoint keys;
- registered speaker and operation representation;
- prior-active-user-turn validation for forgetting;
- exact controlled grammar validation;
- checkpoint index and identifier validation;
- acyclic depth and resource validation;
- an independent signed fixed-point recomputation of every expected result;
- canonical panel manifest verification.

This admission oracle does not use BGE vectors, Parasite's solver, runtime
predictions, or hidden model behavior. It verifies that the test itself is a
well-defined signed propositional problem before the system is evaluated.

## 10. Replay and immutability

Replay runs with the encoder and network unavailable. It loads archived source
bytes, compiled token artifacts, session overlays, grounded program, field,
request, projection certificate, BEA certificate, authorization, and result.

It then independently reconstructs the program, reruns solve and verification,
recreates authorization and deterministic output, and requires byte-identical
identities. Corruption of any material layer must quarantine.

The qualified run confirmed zero request-time encoder calls and zero network
calls. The original Moth source and Parasite v19 remained unchanged.

## 11. MOTH-GRQ-3 evidence

Permanent classification:

```text
MOTH-GRQ-3-A — CONVERSATIONAL OPTIMIZER REASONING PASS
```

Evidence identities:

```text
freeze identity
abd890ec134abd6a0d6473987b7613425d4bc39644993f31d1ec7c35e0da34ef

panel manifest identity
c937f937b347e9f8836dfb363c48d3e94fa772000d15275445b431698538da4b

result identity
bbfd8e7032f41a2940e27358337dfbbf6d1ed16a5912e636ecf5470d73972977

result report file SHA-256
eb09452351419e051e342cb21c97c419504382564e264e3d9b368988f5f85bd7

blind panel file SHA-256
707ab0e5daa2cd3bb5b5a14ef89812d9437b414dc1974560d88be3849c0d18

Parasite v19 root file SHA-256
45c852c465be0bef88af7aa6aba97d0c328954af6e5ead138897a4b6c3140242
```

Observed gates:

| Gate | Result |
|---|---:|
| Blind checkpoint accuracy | 1.00 |
| Causal-control agreement | 1.00 |
| Projection-verifier agreement | 1.00 |
| Independent full-state agreement | 1.00 |
| BEA state/objective agreement | 1.00 |
| Encoder-free replay | 1.00 |
| Corruption quarantine | 1.00 |
| Request-time encoder calls | 0 |
| Network calls | 0 |
| Counterexamples | 0 |

The panel contained 80 blind conversations, 80 paired controls, and 176
checkpoint decisions. The integrity lane quarantined all 15 corrupted artifact
classes.

## 12. Qualified and open components

Directly qualified within the controlled boundary:

- live user-turn compilation and same-turn visibility;
- immutable session overlays and session isolation;
- explicit object/state identity;
- positive and negative facts;
- signed one-premise implications;
- signed two-premise conjunctions;
- one-to-eight-hop derivation;
- contradiction and tension preservation;
- missing-premise unknown;
- conversation checkpoint state changes;
- forgetting of prior user evidence;
- assistant non-evidence;
- rule-enabled authority transport;
- unchanged BEA equilibrium and verification;
- deterministic authorized output;
- encoder-free replay and corruption quarantine.

Still open and explicitly unqualified:

- unrestricted or ambiguous natural language;
- pronouns, aliases, and implicit object identity;
- implicit premises and commonsense;
- modality, probability, time, causality, and counterfactuals;
- cyclic and nonmonotonic reasoning;
- arbitrary user-authored dimensions expressed only as prose;
- large-field retrieval and production scaling;
- production security, availability, and operational readiness;
- general intelligence.

## 13. Closure statement

MOTH-GRQ-3 supplies direct integrated evidence that, within its registered
bounded language and resource envelope, the Moth optimizer can reason through a
conversation: it preserves explicit user evidence across turns, changes the
latent state when evidence is added or forgotten, transports support through
signed multi-hop rules, preserves contradictions, selects the correct target
polarity through unchanged Parasite equilibrium, and reproduces the result
without the encoder.

This closes bounded conversational signed-proposition reasoning positively. It
does not close the broader research questions listed above.
