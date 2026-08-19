# Moth Runtime 1.1

## Simple summary

Moth 1.1 is Moth 1.0 plus a second, qualified reasoning mode. It still compiles user text into immutable token evidence, but it can also recognize a controlled set of explicit facts and rules across chat turns. It converts those facts and rules into signed Parasite factors, lets Parasite v19 settle the positive and negative state of the question, independently checks the complete state, and returns `true`, `false`, `tension`, or `unknown` with a public evidence lineage.

The original `moth` runtime has not been replaced. Use `moth-1.1` for this version.

## Runtime identity

```text
runtime ID: moth-runtime/1.1
default reasoning dimension: general-reasoning-v1
additional reasoning dimension: software-review-v1
workspace schema: moth-runtime-workspace/1
architecture: MOTH-ARCHITECTURE-1.1
```

The sealed runtime manifest is `config/runtimes/moth-1.1.json`. It pins the architecture, GRQ3 evidence, Parasite root, limits, and every Moth 1.1 production module. Startup rejects a mismatched manifest, architecture, module, dimension, Parasite root, or workspace descriptor.

## Data flow

```text
user sources and user chat turns
→ existing Moth BGE compilation
→ immutable source/token/vector artifacts
→ version-pinned session overlay
→ explicit GRQ fact/rule grounding
→ signed proposition atoms and enabled-rule atoms
→ unchanged Parasite v19 solve and verify
→ independent grammar/lowering reconstruction
→ independent fixed-point semantic oracle
→ authorized disposition and public factor lineage
→ deterministic response or contained MiniMax rendering
→ encoder-free replay
```

Compilation remains topology-neutral. Stored token fields contain source bytes, token anchors, offsets, contextual vectors, compiler identities, and provenance. They do not contain selected answers.

## Signed proposition model

A proposition is:

\[
p(o,s)=holds(I_o(o),I_s(s)).
\]

Object and state serials use NFC normalization, case folding, whitespace collapse, and domain-separated SHA-256:

\[
I_o(o)=H_{moth\text{-}grq/object/1}(n(o)),
\qquad
I_s(s)=H_{moth\text{-}grq/state/1}(n(s)).
\]

Positive and negative facts populate separate BEA polarity channels. A rule has one or two signed premises and one signed conclusion.

Each rule receives an `enabled(r)` atom. Its source asserts that atom, and the dimension supplies the implication:

\[
enabled(r)^+ \land p_1^{\sigma_1}\land\cdots\land p_n^{\sigma_n}
\rightarrow q^\tau,
\qquad n\in\{1,2\}.
\]

This carries source support by the minimum active premise rather than repeatedly multiplying it across a chain:

\[
x_{q_d}=\min(x_{fact},x_{enabled(r_1)},\ldots,x_{enabled(r_d)}).
\]

The runtime creates no `decision(true)` or `decision(false)` atoms. Parasite determines the two target channels. With threshold \(0.5\):

\[
true \iff x_p^+\ge0.5\land x_p^-<0.5,
\]

\[
false \iff x_p^-\ge0.5\land x_p^+<0.5,
\]

\[
tension \iff x_p^+\ge0.5\land x_p^-\ge0.5,
\]

\[
unknown \iff x_p^+<0.5\land x_p^-<0.5.
\]

## Supported conversation envelope

Moth 1.1 general reasoning supports explicit named objects, explicit lower-case states, positive and negative facts, one-premise rules, two-premise conjunction rules, signed premises and conclusions, and registered questions. It supports up to 12 turns, 16 executable statements, 12 objects, 12 states, 12 rules, two premises per rule, depth eight, 128 atoms, 256 factors, and 64 BEA sweeps.

Pronouns, aliases, implicit premises, modality, probability, temporal semantics, disjunction, cycles, ambiguous boundaries, unregistered constructions, and resource overflow produce an abstention or integrity disposition.

## Verification boundary

An answer is authorized only when all of these agree:

\[
V_{workspace}\land V_{field}\land V_{projection}\land V_{oracle}\land V_{BEA}.
\]

The projection verifier independently reparses facts and rules, reconstructs identities, checks graph depth, and checks every atom and factor. The semantic oracle independently computes the signed fixed point without calling Parasite. Parasite’s verifier checks the equilibrium state, objective, residual, trajectory, and decisive factors.

Replay uses archived source and field artifacts. It does not load BGE or call MiniMax. It reconstructs the program, reruns projection verification and Parasite, recreates authorization, and requires the stored semantic result hash.

## Storage

```text
WORKSPACE/moth-v1.1/
  runtime.json
  active.json
  core/moth/                 existing compiler/store artifacts
  reasoning/
    programs/
    request-contracts/
    fields/
    requests/
    projection/
    certificates/
    authorizations/
    results/
    replay/
```

The reasoning directory is separate from the reusable compiler/store tree. A Moth 1.0 workspace is never upgraded in place.

## Evidence

The production implementation preserves the qualified GRQ grammar, contracts, lowering laws, verifier, oracle, and hashes. The sealed GRQ3 panel contains 80 cases, 80 controls, and 176 checkpoints. The production promotion regression reproduced all dispositions and encoder-free replays with 1.00 accuracy.

This is bounded evidence. It is not unrestricted language understanding, commonsense reasoning, arbitrary rule interpretation, cyclic reasoning, or production certification.
