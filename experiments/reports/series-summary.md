# LTM Experiment-Series Evidence Compendium

> **Evidence cutoff:** 2026-08-09
> **Registry:** [`registry.json`](registry.json)  
> **Normative architecture:** [LTM-ARCH-1.3](../architecture-history/architecture-lock-v1.md)
> **Explanatory architecture:** [Mother Architecture](../../architecture/mother-architecture.md)

This document is the human-readable history of the 107 experiments registered at
the evidence cutoff. The registry is the machine-readable status authority; the
linked reports are the sole authority for measured results. A specification says
what an experiment intended to test. It is never evidence that the test passed.

## 1. Status and authority legend

| Label | Meaning |
|---|---|
| **PASS** | The registered authoritative boundary passed its mechanical gates. |
| **CONTROLLED_PASS** | A deliberately bounded or split classification passed; the stated boundary matters. |
| **FAILED** | A measured gate failed. Negative evidence remains useful and immutable. |
| **DEVELOPMENT_ONLY** | Implementation or development measurements exist, but no qualifying locked pass exists. |
| **ADOPTED_PROVISIONAL** | Engineering retained a component despite an experimental failure; its authority is constrained. |
| **UNCLASSIFIED** | No authorized pass/fail classification exists. |
| **PLANNED** | The experiment has not been executed. |

Maturity in the architecture documents has a related but different meaning:
**Validated** names a passing experimental boundary, **Provisional** names an
engineering choice without a qualifying pass, and **Planned** names intended but
untested work.

## 2. Global timeline and dependency map

```mermaid
flowchart LR
    M["MICRO: early latent mechanisms"] --> I1["I1–I2: relation-free inference"]
    G1["G1: exact topology"] --> G2["G2.x: compiler program"]
    G2 --> G214["G2.14: supplied-span conversation gate"]
    G214 --> G215["G2.15: routed raw-text failure"]
    G215 --> G216["G2.16: elementwise low coverage"]
    G216 --> G217["G2.17: element-head low coverage"]
    G217 --> G218["G2.18: source-faithful paragraph field"]
    G218 --> G219["G2.19: attention not causal"]
    G219 --> G220["G2.20: proposition index; causality unproven"]
    G220 --> G221["G2.21: exact mathematical source compiler"]
    G221 --> G222["G2.22: 4B pilot integrity failure"]
    G222 --> G223["G2.23: dependency classification failure"]
    G223 --> G224["G2.24: sentence storage pass; retrieval below gate"]
    G1 --> GX["G3–G14: address, execute, verify, persist"]
    R["R1–R2: representation"] --> INT["Integration I1: FieldIR v2"]
    INT --> GX
    I1 --> I23["I2.1–I2.3: navigation studies"]
    I23 --> I3["I3/I3.1: exact formal search"]
    I3 --> L1["L1: grounded 64-step capacity"]
    L1 --> L2["L2: math language development"]
    L2 --> L3["L3: compiled 45-step linear reality"]
    L3 --> L4["L4: branching proof failure"]
    L4 --> L5["L5: pending learned equilibrium"]
    L5 --> L6["L6: development-only equilibrium"]
    L6 --> L7["L7: fixed-law equilibrium pass"]
    L7 --> L8["L8: provisional policy equilibrium"]
    GX --> A["Architecture audit and LTM-ARCH-1.3"]
    L8 --> L9["L9: compositional policy equilibrium"]
    L9 --> L10["L10: objective-law failure"]
    L10 --> L101["L10.1: development benchmark probe"]
    L101 --> L11["L11: fresh-policy false acceptance"]
    L11 --> L12["L12: local compiler/policy bridge"]
    L12 --> L13["L13: minimal-topology corpus failure"]
    P1["P1: bounded Parasite acceptance"]
    P12["P12: frozen-field topology absent"] --> P13["P13: request-local topology below gate"]
    B1["B1: ARC preflight failure"] --> B2["B2: handoff preflight failure"] --> B3["B3: prior completeness failure"] --> B4["B4: FOLIO fragment coverage failure"]
    S["S1–S16: scaling implementations, not measurements"]
    L9 --> A
```

The dependency graph is not a ladder of monotonically improving scores. Several
branches test different mechanisms. In particular, L1's verified 64-step search,
L3's controlled 45-step compiled path, and L7's 20-body fixed equilibrium are
different capabilities and must not be merged into one “hop count.”

## Post-L9 evidence reconciliation

The entries below were added after the ARCH-1.3 lock. They update the evidence
record without changing the normative architecture. P1 is a bounded controlled
runtime acceptance pass. B1–B3 are negative ARC-style development results.
L10 is a negative objective-law result; L10.1 is development-only because its
planned independent complete-state verification was not implemented. S1–S16
have configurations but no authoritative scaling measurements. G2.15–G2.17
are safe-but-low-coverage raw-text failures. G2.18 is a source-faithful
paragraph-to-field development result whose gold still needs blind adjudication,
and G2.19 did not demonstrate attention causality.

## 3. MICRO series — early latent-mechanism studies

| ID | Status / classification | Hypothesis and result | Architectural lesson | Sources |
|---|---|---|---|---|
| **MICRO-LTM-1** — Micro latent equilibrium | FAILED / historical negative evidence | Early bounded equilibrium study; it did not establish a product reasoning path. | A small latent state reaching a numerical equilibrium is not enough to establish semantic reasoning. | [Spec](micro-ltm/01/specification.md) · [Report](micro-ltm/01/report.md) |
| **MICRO-LTM-2** — Micro latent compression | FAILED / historical negative evidence | Tested compression as a latent mechanism; retained only as a legacy report. | Compression quality cannot substitute for exact semantic authority or causal inference evidence. | No tracked specification · [Report](micro-ltm/02/report.md) |
| **MICRO-LTM-3** — Differentiable latent field | FAILED / `MICRO-LTM-3-E` | The exact path passed, but the strict latent-only mechanism failed. | Exact and soft computation must be evaluated independently; passing exact fallback cannot validate latent dynamics. | [Spec](micro-ltm/03/specification.md) · [Report](micro-ltm/03/report.md) |

These failures motivated the architecture's hard separation between exact
semantic topology and soft or equilibrium state.

## 4. G series — topology, compiler, execution, memory, and serving

### 4.1 G1: exact semantic authority

| ID | Status / classification | Boundary, result, and adoption | Sources |
|---|---|---|---|
| **G1** — Executable conversational topology | PASS / `G1-A` | Validated the registered controlled ontology and became the exact topology authority. It does not compile language. | [Spec](gaps/g01/specification.md) · [Report](gaps/g01/report.md) |

### 4.2 G2 compiler sequence

The long G2 sequence is one of the most important negative-result records in the
repository. It rules out the idea that a single frozen sentence embedding, a
large correlated structural target, or unconstrained coordinate prediction is
already a reliable semantic compiler.

| ID | Status / classification | Authoritative boundary and principal result | Lesson / adoption | Sources |
|---|---|---|---|---|
| **G2** — Natural-language topology compiler | FAILED / registered G2 compiler failure | Raw controlled-language compiler; no locked compiler metrics were produced. | Raw language remains open. | [Spec](gaps/g02/specification.md) · [Report](gaps/g02/report.md) |
| **G2.1** — Frozen reasoning embedding kernel | FAILED / `G2.1-C` | Frozen MiniLM representation was inadequate. | Semantic similarity alone did not encode the required topology. | [Spec](gaps/g02-1/specification.md) · [Report](gaps/g02-1/report.md) |
| **G2.2** — Sentence reasoning compiler | FAILED / `G2.2-C-FROZEN-REPRESENTATION-INSUFFICIENT` | Sentence-to-topology representation gate failed. | More classifier structure did not repair an insufficient frozen representation. | [Spec](gaps/g02-2/specification.md) · [Report](gaps/g02-2/report.md) |
| **G2.3** — Hierarchical sentence compiler | UNCLASSIFIED / no locked classification | Development-only hierarchical controlled compiler. | No capability was adopted from an unclassified run. | [Spec](gaps/g02-3/specification.md) · [Report](gaps/g02-3/report.md) |
| **G2.4** — Atom-vector topology compiler | FAILED / sentence-core failure | Sentence-core failed; identity and cross-sentence linking were not tested authoritatively. | Atom vectors alone were not a sufficient compiler. | [Spec](gaps/g02-4/specification.md) · [Report](gaps/g02-4/report.md) |
| **G2.5** — Typed atom coordinate compiler | ADOPTED_PROVISIONAL / experimental failure with engineering waiver | Supplied typed atoms; 81.75% exactness and 199 reversal false accepts. | Retained only as a proposal generator. High-impact outputs require strict validation, preview, confirmation, or abstention. | [Spec](gaps/g02-5/specification.md) · [Report](gaps/g02-5/report.md) |
| **G2.6** — G1-constrained atom-pair compiler | FAILED / `G2.6-B` | Gold-content routing kernel recorded 84.37%, below its gate. | Exact ontology constraints helped validity but not enough for reliable selection. | [Spec](gaps/g02-6/specification.md) · [Report](gaps/g02-6/report.md) |
| **G2.7** — Frozen atom-coordinate compiler | FAILED / `G2.7-B` | Development gate failure. | Frozen coordinates remained insufficient. | [Spec](gaps/g02-7/specification.md) · [Report](gaps/g02-7/report.md) |
| **G2.8** — Versioned golden-atom compiler | FAILED / `G2.8-B` | Gold-content topology-kernel development gate failed. | Versioning did not solve semantic discrimination. | [Spec](gaps/g02-8/specification.md) · [Report](gaps/g02-8/report.md) |
| **G2.9** — Post-attention golden-query compiler | FAILED / `G2.9-B` | Gold-query comparator development gate failed. | Post-attention comparison alone was insufficient. | [Spec](gaps/g02-9/specification.md) · [Report](gaps/g02-9/report.md) |
| **G2.10** — Behavioral topology coordinates | FAILED / `G2.10-B` | Supplied-atom behavioral cells were safe but had inadequate coverage. | Abstention can protect precision, but low coverage is still a failed compiler boundary. | [Spec](gaps/g02-10/specification.md) · [Report](gaps/g02-10/report.md) |
| **G2.11** — Atomic attention-to-Mumbrane compiler | FAILED / `G2.11-B` | Atomic coordinate basis failed its kernel. | Predicting a large correlated structural basis was retired. | [Spec](gaps/g02-11/specification.md) · [Report](gaps/g02-11/report.md) |
| **G2.12** — Factorized operator-role compiler | FAILED / `G2.12-B` | Gold-span factorized kernel reached only 59.79% accepted precision. | Factorization was architecturally cleaner but did not establish a reasoning compiler. | [Spec](gaps/g02-12/specification.md) · [Report](gaps/g02-12/report.md) |
| **G2.13** — Conversational Mumbrane compiler | FAILED / `G2.13-B` | Controlled conversation predictor retained 115 incorrect accepted predictions. | Its frozen predictor became an input to G2.14, but its acceptance policy was rejected. | [Spec](gaps/g02-13/specification.md) · [Report](gaps/g02-13/report.md) |
| **G2.14** — Margin-gated conversational compiler | PASS / `G2.14-A` | Supplied semantic spans; accepted precision 1.00, safe coverage 0.9998, and zero incorrect accepted predictions. | Adopted as the supplied-span conversation gate. Raw segmentation and the canonical Mumbrane writer remain absent. | [Spec](gaps/g02-14/specification.md) · [Report](gaps/g02-14/report.md) |
| **G2.15** — Routed-attention raw-text compiler | FAILED / `G2.15-S` | The completed 4,800-case run had zero incorrect accepted transactions, but independent graph exactness was 34.5% and answerable coverage was 0%. | Verification failed closed; routed attention did not establish usable independent raw-text coverage. | [Spec](gaps/g02-15/specification.md) · [Report](gaps/g02-15/report.md) |
| **G2.16** — Elementwise raw-text compiler | FAILED / `G2.16-S` | Generated graph exactness was 100%; on 800 fresh cases, exactness was 40.875%, answerable coverage 0%, and incorrect accepts zero. | Element decomposition did not transfer from generated fixtures to independent text. | [Spec](gaps/g02-16/specification.md) · [Report](gaps/g02-16/report.md) |
| **G2.17** — Shared-attention element-head compiler | FAILED / `G2.17-S` | Generated graph exactness was 100%; independent exactness was 25%, answerable coverage 0%, and incorrect accepts zero. | The shared-state element-head design remained safe but did not reach useful coverage. | [Spec](gaps/g02-17/specification.md) · [Report](gaps/g02-17/report.md) |
| **G2.18** — Source-faithful paragraph-to-Mumbrane compiler | DEVELOPMENT_ONLY / `G2.18-S` | On 64 short paragraphs, source fidelity, typed-record precision, explicit-record coverage, direct-relation precision, context accuracy, and restart/readback were all 1.00 with zero invented records. Gold was generated by an independent parser, not blind adjudication. | Demonstrates the minimal data-preservation and atomic field path; it does not establish a robust general compiler or reasoning. | [Spec](gaps/g02-18/specification.md) · [Report](gaps/g02-18/report.md) |
| **G2.19** — Attention-causal paragraph compiler | FAILED / `G2.19-F` | An 800-row development run retained exact source/persistence diagnostics, but shuffling attention token states changed zero semantic selections on the measured eight-case control. | The heads remained lexical and untrained; attention was decorative, so no compiler upgrade is authorized. The planned natural/blind corpus was not executed. | [Spec](gaps/g02-19/specification.md) · [Report](gaps/g02-19/report.md) |
| **G2.20** — Source-faithful proposition-index compiler | DEVELOPMENT_ONLY / `G2.20-S` | A 7,000-case local locked run reached 1.00 source, proposition and direct-relation agreement with zero invented semantics and one encoder forward per paragraph. Origins were 5,000 generated, 1,800 repository-natural and 200 blind-authored. The hidden-state-shuffled control fell to 0.00 exactness through safe opaque fallback. | Full 100,000/5,000/5,000 training/development/calibration lifecycle executed. The independent panel is not predominantly blind-authored (200/2,000), so this remains bounded evidence and no compiler upgrade is authorized. | [Spec](gaps/g02-20/specification.md) · [Report](gaps/g02-20/report.md) |
| **G2.21** — Transactional semantic compiler | DEVELOPMENT_ONLY / `G2.21-S` | A local locked exact-mathematics lane preserved source spans, hashes, and Mumbrane round trips through source-faithful transactions. | It does not establish causal MiniLM proposal value, independently authored prose coverage, or general language compilation. | [Spec](gaps/g02-21/specification.md) · [Report](gaps/g02-21/report.md) |
| **G2.22** — Frozen 4B simple-element Mumbrane compiler | FAILED / `G2.22-PILOT-INTEGRITY-FAIL` | The fresh pilot preserved source bytes but accepted one invented semantic record; complete semantic exactness was 0.00. | The full independent qualification panel did not run; no adoption or B5 authorization exists. | [Spec](gaps/g02-22/specification.md) · [Report](gaps/g02-22/report.md) |
| **G2.23** — Batched-attention sentence Mumbrane compiler | FAILED / `G2.23-C` | Sentence boundaries, source preservation, and one-Mumbrane-per-sentence storage passed; dependency accuracy was 0.7592. | Open/closed gates failed and retrieval was not measured. | [Spec](gaps/g02-23/specification.md) · [Report](gaps/g02-23/report.md) |
| **G2.24** — Exact sentence-Mumbrane compiler | DEVELOPMENT_ONLY / `G2.24-STORE-A / G2.24-RETRIEVAL-S` | 500/500 document occurrences and 9,452 exact sentence Mumbranes passed source, replay, and representation checks. | Retrieval was below gate; blind recall was invalid due ID mismatch and duplicate exact wording. No optimizer or reasoning claim is made. | [Spec](gaps/g02-24/specification.md) · [Report](gaps/g02-24/report.md) |

### 4.3 G3–G9: controlled execution spine

| ID | Status | Validated boundary and adopted component | Limitation | Sources |
|---|---|---|---|---|
| **G3** — Prompt addressing | PASS / `G3-A` | Addressing over controlled topology. | Requires structured addresses. | [Spec](gaps/g03/specification.md) · [Report](gaps/g03/report.md) |
| **G4** — Active frontier | PASS / `G4-A` | Bounded indexed frontier traversal. | Does not prove unrestricted retrieval. | [Spec](gaps/g04/specification.md) · [Report](gaps/g04/report.md) |
| **G5** — Coverage certificate | PASS / `G5-A` | Coverage certification over registered region summaries. | A certificate is only as strong as the registered summary contract. | [Spec](gaps/g05/specification.md) · [Report](gaps/g05/report.md) |
| **G6** — Typed relation engine | PASS / `G6-A` | Exact hard reasoning over registered G1 relations. | Cannot infer missing relations from language. | [Spec](gaps/g06/specification.md) · [Report](gaps/g06/report.md) |
| **G7** — Structured latent optimizer | PASS / `G7-A` | Registered quadratic soft reconciliation. | Not a universal reasoning engine. | [Spec](gaps/g07/specification.md) · [Report](gaps/g07/report.md) |
| **G8** — Memory-bounded reduction | PASS / `G8-A` | Order-independent reduction over bounded batches. | Only registered reductions are authorized. | [Spec](gaps/g08/specification.md) · [Report](gaps/g08/report.md) |
| **G9** — Independent verifier | PASS / `G9-A` | Independent verification for registered corruption families. | Unknown schemas still require fail-closed behavior. | [Spec](gaps/g09/specification.md) · [Report](gaps/g09/report.md) |

### 4.4 G10–G15: realization, memory, persistence, and serving

| ID | Status / classification | Result and adoption | Limitation | Sources |
|---|---|---|---|---|
| **G10** — Conversational decoder | CONTROLLED_PASS | The original run was model-limited; closure came through G10.1. | No unrestricted decoder pass. | [Spec](gaps/g10/specification.md) · [Report](gaps/g10/report.md) |
| **G10.1** — Strict surface realization | PASS / `G10.1-S-A` | Adopted constrained realization of prevalidated candidates. | Not free-form factual generation. | [Spec](gaps/g10-1/specification.md) · [Report](gaps/g10-1/report.md) |
| **G11** — Conversation lifecycle | PASS / `G11-A` | Adopted session lifecycle for already structured events. | Does not compile raw turns. | [Spec](gaps/g11/specification.md) · [Report](gaps/g11/report.md) |
| **G12** — Persistent storage | PASS / `G12-A` | Adopted incremental persistence for controlled topology. | Production durability remains open. | [Spec](gaps/g12/specification.md) · [Report](gaps/g12/report.md) |
| **G13** — Large-context storage scaling | PASS / `G13-A` | Adopted indexed scale layout within the controlled 1M–100M study. | Not a production-throughput claim. | [Spec](gaps/g13/specification.md) · [Report](gaps/g13/report.md) |
| **G14** — Unified benchmark | CONTROLLED_PASS / `G14-C-A`, product not ready | Structured/gold composition evidence passed. | Raw-language product remained not ready. | [Spec](gaps/g14/specification.md) · [Report](gaps/g14/report.md) |
| **G15** — Serving and isolation | PLANNED / not run | Intended production operations boundary. | Unimplemented; no report or metrics. | No tracked spec or report |

### 4.5 F6.1 and F9: calibrated conversation and persisted composition

| ID | Status / classification | Result and adoption | Limitation | Sources |
|---|---|---|---|---|
| **F6.1** — Calibrated natural conversational bridge | PASS / `F6.1-A` | Verified disagreement produces clarification without semantic mutation. | Bounded ordinary-English proposal and grounded rendering only. | [Spec](four-level/f061/specification.md) · [Report](four-level/f061/report.md) |
| **F9** — Integrated local Parasite | PASS / `F9-A` | Preserved the qualified F4/F5/F6.1/F7/F8 composition in one local persisted instance. | Experimental composition only; it is not unrestricted language or autonomous action. | [Spec](four-level/f09/specification.md) · [Report](four-level/f09/report.md) |

## 5. R series — representation audits

| ID | Status / classification | Result and adoption | Limitation | Sources |
|---|---|---|---|---|
| **LTM-R1** — Vector-native representation audit | PASS / `LTM-R1-A` | Validated numeric active representation compatibility across G1–G14. | Used controlled exact topology. | [Spec](representation/r01/specification.md) · [Report](representation/r01/report.md) |
| **LTM-R2** — Universal Mumbrane representation | PASS / `LTM-R2-A` | Established Mumbrane IR v1 as the normative future semantic target. | The implementation remains isolated pending product promotion. | [Spec](representation/r02/specification.md) · [Report](representation/r02/report.md) |

## 6. Integration series

| ID | Status / classification | Result and adoption | Limitation | Sources |
|---|---|---|---|---|
| **LTM-I1** — Canonical FieldIR v2 integration | PASS / `LTM-I1-A` | Validated FieldIR v2 as the packed execution bridge for confirmed topology. | Does not validate raw-language compilation. | [Spec](integration/i01/specification.md) · [Report](integration/i01/report.md) |
| **LTM-I2.1** — Root-conditioned compiler qualification | DEVELOPMENT_ONLY | Implements a public/gold-separated raw-source-to-certified-Mumbrane evaluation harness. | No frozen independent corpus or locked result. | [Spec](integration/i02/specification.md) · [Report](integration/i021/report.md) |
| **LTM-I2.2** — Transactional Parasite integration | DEVELOPMENT_ONLY | Implements certificate, persistence, replay and fault evaluation around Parasite v0.3. | No frozen lifecycle result. | [Spec](integration/i022/specification.md) · [Report](integration/i022/report.md) |
| **LTM-I2.3** — Real conversational qualification | DEVELOPMENT_ONLY | Defines the 300-conversation ordinary-use qualification boundary. | No normal-use claim until all LTM-I2 gates pass. | [Spec](integration/i023/specification.md) · [Report](integration/i023/report.md) |

`topology_field_ir` is intentionally not registered as an experiment. It is a
product execution package whose evidence comes from the integration experiment.

## 7. I series — latent-inference research

| ID | Status / classification | Hypothesis and result | Architectural lesson | Sources |
|---|---|---|---|---|
| **I1** — Relation-free Mumbrane inference | FAILED / `I1-B` | A local relation-free energy representation failed at body representation. | Associative completion was not enough to establish compositional reasoning. | [Spec](inference/i01/specification.md) · [Report](inference/i01/report.md) |
| **I2** — Multiscale minimap inference | FAILED / `I2-C` | Anonymous-transition multiscale field failed the local transition boundary. | Hierarchical summaries cannot compensate for an invalid local transition law. | [Spec](inference/i02/specification.md) · [Report](inference/i02/report.md) |
| **I2.1** — Aligned transition navigation | PASS / `I2.1-A` | Identity-addressed observed transitions passed their controlled boundary. | This was navigation over aligned transitions, not arbitrary inference. | [Spec](inference/i02-1/specification.md) · [Report](inference/i02-1/report.md) |
| **I2.2** — Global content-addressed navigation | PASS with post-hoc boundary correction | Deterministic observed-successor traversal passed. | It did not validate the proposed energy/minimap theory and cannot be promoted to relation-free reasoning. | [Spec](inference/i02-2/specification.md) · [Report](inference/i02-2/report.md) |
| **I2.3** — Hermetic summary-dependent inference | DEVELOPMENT_ONLY | Opaque learned-summary development retained 37 incorrect accepted candidates. | No locked claim; false acceptance remained a blocker. | [Spec](inference/i02-3/specification.md) · [Report](inference/i02-3/report.md) |
| **I3** — Latent-guided formal math | DEVELOPMENT_ONLY | Built local formal rewriting and exact checking. | The exact formal kernel was useful; learned search had no authoritative locked pass. | [Spec](inference/i03/specification.md) · [Report](inference/i03/report.md) |
| **I3.1** — Branching mathematical reality search | DEVELOPMENT_ONLY | Supplied formal bodies with a search prototype. | Development corpus and minimap/cost controls did not establish a locked capability. | [Spec](inference/i03-1/specification.md) · [Report](inference/i03-1/report.md) |

## 8. L series — capacity and equilibrium studies

| ID | Status / classification | Principal evidence | Architectural lesson / limitation | Sources |
|---|---|---|---|---|
| **L1** — Frozen multihop limit characterization | CONTROLLED_PASS / `L1-A` | 20/20 cases at every tested depth 1–64 in grounded formal and opaque panels; independently replayed proofs; the per-depth 20/20 Wilson lower bound is about 83.9%. | Shows observed grounded search/transport capacity through 64, not arbitrary 64-hop mathematics and not equilibrium depth. | [Spec](limits/l01/specification.md) · [Report](limits/l01/report.md) |
| **L2** — Ordinary mathematical-language compilation | DEVELOPMENT_ONLY | Conservative controlled-math compiler implementation began; no locked result. | Ordinary language to trusted formal reality remains open. | [Spec](limits/l02/specification.md) · [Report](limits/l02/report.md) |
| **L3** — Compiled 45-hop mathematical reality | CONTROLLED_PASS / `L3-A` | Controlled prose/notation compiled into source-backed, independently replayable 45-step standard-math paths. | The mostly linear corpus did not make learned scorer, goal anchor, or remaining-cost head causally necessary; no broad branching claim. | [Spec](limits/l03/specification.md) · [Report](limits/l03/report.md) |
| **L4** — Unseen branching mathematical proof discovery | FAILED / `L4-C` development stop | Twelve-case pre-lock stop: 33.3% answerable success, 27.4% proposal recall@16, and failed scorer/goal/value causal controls. | Local branching proposal selection is an unsolved learned-search boundary. | [Spec](limits/l04/specification.md) · [Report](limits/l04/report.md) |
| **L5** — Compiled multi-hypothesis latent field equilibrium | UNCLASSIFIED / pending authoritative execution | Implementation and a pending report exist, but no measured classification is authorized. | It must remain neither pass nor failure until its authoritative lifecycle is executed and audited. | [Spec](limits/l05/specification.md) · [Report](limits/l05/report.md) |
| **L6** — Causal mathematical reality equilibrium | DEVELOPMENT_ONLY | Bounded smoke implementation only; authoritative training, locked field, independent oracle, and causal run remain pending. | Learned-geometry equilibrium was not established. | [Spec](limits/l06/specification.md) · [Report](limits/l06/report.md) |
| **L7** — Fixed-law mathematical reality equilibrium | CONTROLLED_PASS / `L7-A` | On the supplied-formal acyclic 512-body probe, all 240 cases were exact, depth-20 cases passed, contradictions and alternatives agreed with the independent oracle, and execution completed in 27.34 seconds. | Validates a zero-parameter fixed-law equilibrium through 20 bodies within this field. It does not validate cycles, minimap scale, raw language, literal counterfactual arithmetic chains, or unrestricted mathematics. | [Spec](limits/l07/specification.md) · [Report](limits/l07/report.md) |
| **L8** — Compiled reasoning-policy equilibrium | DEVELOPMENT_ONLY / reduced probe | Sixteen opaque supplied-formal observations with zero trainable parameters reached 1.00 independent equilibrium agreement, 1.00 policy-twin divergence and zero incorrect accepted conclusions. | Provisional support that compiled policy can change a fixed-law equilibrium without mutating the field. It is not the complete L8 suite or general post-transformer evidence. | [Spec](limits/l08/specification.md) · [Report](limits/l08/report.md) |
| **L9** — Compositional reasoning-policy equilibrium | CONTROLLED_PASS / `L9-A` reduced probe | Eighty observations over four query-independent 64-factor fields reached 1.00 compiler exactness, independent full-state/objective agreement, policy-winner reversal and signed depth-20 propagation. | Validates bounded controlled-English request-policy overlays, not arbitrary language, persistent policy lifecycle, cycles or scaling. | [Spec](limits/l09/specification.md) · [Report](limits/l09/report.md) |
| **L10** — Compiled benchmark-knowledge mastery | FAILED / `L10-D` | Generated endpoint accuracy was 1.00, but the registered objective increased. | Correct labels cannot validate an energy mechanism when its own objective law fails. | [Spec](limits/l10/specification.md) · [Report](limits/l10/report.md) |
| **L10.1** — Global-energy benchmark-knowledge probe | DEVELOPMENT_ONLY | Generated accuracy was 1.00 only with both field knowledge and policy; local official results were Boolean 1.00, tracking 1.00, deduction 0.1467, with 19 incorrect authorized outputs. | Independent full-state/objective replay and process separation were absent, so this is not an authoritative benchmark result. | [Spec](limits/l10-1/specification.md) · [Report](limits/l10-1/report.md) |
| **L11** — Fresh natural-language policy compilation | FAILED / `L11-B` | On 80 fresh-policy cases, MiniLM accepted one path-decay paraphrase as opposition disclosure and accepted six invalid policies; accepted-state agreement was 0.975. | Fresh natural-language policy text is not authorized to affect L9 optimization through this mapper. | [Spec](limits/l11/specification.md) · [Report](limits/l11/report.md) |
| **L12** — Compiled topology and fresh-policy audit | DEVELOPMENT_ONLY / `L12-S` | The local bounded bridge reached exact fresh-versus-canonical L9 state agreement and exact formal replay. | Independently authored locked prose/policy evidence and historical I3 policy compatibility are absent. | [Spec](limits/l12/specification.md) · [Report](limits/l12/report.md) |
| **L13** — Minimal-Mumbrane reasoning topology boundary | FAILED / `L13-CORPUS` | Tracks D/E with explicit or evaluator topology reached 1.00 on the generated panel; request-local discovery reached 0.115 and produced 75 incorrect accepts. | The independent blind panel was absent, so this is a corpus-integrity failure and generated ceiling evidence only. | [Spec](limits/l13/specification.md) · [Report](limits/l13/report.md) |

The L-series chain is therefore:

```text
L1 → L2 → L3 → L4 → L5 → L6 → L7 → L8 → L9 → L10 → L10.1 → L11 → L12 → L13
```

It records a scientific course correction: from measuring exact search depth, to
testing compilation, to exposing branching weakness, to distinguishing learned
geometry from a deterministic field-satisfaction law.

## 9. Prototype and benchmark series

| ID | Status / classification | Result and limit | Sources |
|---|---|---|---|
| **PARASITE-P1** — Bounded prototype acceptance | CONTROLLED_PASS / `PARASITE-P1-A` | 72/72 supplied-formal acyclic cases were exact with zero incorrect accepted conclusions. | [Spec](prototype/p01/specification.md) · [Report](prototype/p01/report.md) |
| **A3P** — Semantic policy-compiler compatibility | CONTROLLED_PASS / `A3P-A` | On the frozen 80-case L9 panel, semantic policy-source retrieval reached 1.00 recall@10 and exact compilation reproduced the historical optimized state at 1.00 agreement. Exact policy text, not embeddings, remained instruction authority. | [Spec](prototype/a3p/specification.md) · [Report](prototype/a3p/report.md) |
| **P5** — Controlled whole-pipeline vision probe | DEVELOPMENT_ONLY / `P5-S` | Controlled depth-20 mechanisms ran with perfect accepted precision, but accuracy was 0.772, coverage 0.715 and full-state agreement 0.572. | [Spec](prototype/p05/specification.md) · [Report](prototype/p05/report.md) |
| **P9-R3** — Signed-energy optimizer recovery | DEVELOPMENT_ONLY / `P9-R3-S` | Runtime/reference agreement was 1.00 across 324 reconstructed cases and the linear panel reached 1,024 steps. The family-labelled fixtures reused linear topology, so mixed-family 256-hop capacity was not recovered. | [Spec](prototype/p09-r3/specification.md) · [Report](prototype/p09-r3/report.md) |
| **P12** — Frozen Python-field prompt diagnostic | FAILED / `P12-F` | The immutable 8,192-unit field had 41 clamps, zero factors and zero ports; direct accuracy was 0.60 and multi-hop accuracy 0.00 while the evaluator ceiling was 1.00. The persisted semantic topology was the first boundary. | [Spec](prototype/p12/specification.md) · [Report](prototype/p12/report.md) |
| **P13** — Request-local topology boundary | FAILED / `P13-R3-S` | Evidence-complete rate was 0.85, retrieval recall 0.9118 and exact-topology accuracy 1.00; all 34 M3 topology proposals were rejected, leaving discovered-topology accuracy 0.00. | [Spec](prototype/p13/specification.md) · [Report](prototype/p13/report.md) |
| **B1** — ARC prior field | FAILED / `B1-PREFLIGHT-FAIL` | 5% shadow pass@2; public evaluation was not authorized. | [Spec](benchmarks/b01/specification.md) · [Report](benchmarks/b01/report.md) |
| **B2** — ARC reasoning handoffs | FAILED / `B2-PREFLIGHT-FAIL` | All four shadow tracks were 0%; public evaluation was not authorized. | [Spec](benchmarks/b02/specification.md) · [Report](benchmarks/b02/report.md) |
| **B3** — Comprehensive visual knowledge | FAILED / `B3-B` | Executable prior coverage was incomplete and zero macros were accepted; generated/shadow/public evaluation did not run. | [Spec](benchmarks/b03/specification.md) · [Report](benchmarks/b03/report.md) |
| **B4** — FOLIO dual-lane logic | FAILED / `B4-B` | Official archive audit found only 7/226 (3.10%) protected formulas executable by B4-R2’s safe formal fragment; scoring and text lane were not authorized. | [Spec](benchmarks/b04/specification.md) · [Report](benchmarks/b04/report.md) |

## 10. S series — local scaling-law implementations

S1–S16 are DEVELOPMENT_ONLY. Their configurations exist, but the required
dedicated corpora, independent evaluators, frozen repetitions, and S16 surface
were not completed. Therefore no scaling coefficient, pricing law, or safe
multidimensional envelope is evidence. [Status report](scaling/s-series.md).

## 11. Architecture-audit series

| ID | Status / classification | Result | Sources |
|---|---|---|---|
| **LTM-A2** — Full architecture evidence audit | CONTROLLED_PASS / bounded audit | Reconciled repository evidence and open boundaries. It is an audit, not a new capability experiment. | [Spec](../../docs/audits/2026-08-06-ltm-architecture-viability-audit-specification.md) · [Report](../../docs/audits/2026-08-06-ltm-architecture-viability-audit.md) |

## 12. Cross-series decision trace

| Architectural concern | Evidence trace | Current decision |
|---|---|---|
| Representation | G1 → R1 → R2 → integration I1 | Mumbrane IR v1 is normative; FieldIR v2 is the implemented packed bridge; G1 remains exact authority. |
| Compiler | G2–G2.13 failures → G2.14 pass | Use narrow, calibrated, fail-closed compiler modules. Supplied-span conversation routing is validated; raw segmentation and unrestricted reasoning compilation are open. |
| Retrieval | G3–G5, G13, I2 sequence | Use indexes, bounded frontiers, coverage certificates, and explicit cache validity. Do not call deterministic successor traversal “latent inference.” |
| Exact reasoning | G6, I3/I3.1, L1, L3, L4 | Exact transitions and proof replay are authoritative. Grounded linear depth is strong; unseen branching selection remains weak. |
| Equilibrium | MICRO failures, G7, L5/L6, L7, L8, L9 | Keep G7 soft reconciliation separate. For bounded acyclic user realities, L7's fixed unlearned satisfaction law is validated; L8 is provisional and L9 validates a reduced controlled-English policy overlay. |
| Verification | G9, G10.1, formal/equilibrium evaluators | Independent replay or fixed-point verification authorizes claims; internal confidence never does. |
| Decoder | G10 → G10.1 | Render only an authorized result bundle. A language model may phrase, but may not add facts. |
| Persistence and scale | G11–G13 | Use session isolation, assistant non-evidence, atomic transactions, replay, deletion, and indexed storage. Production serving remains G15. |

## 13. Failed approaches and what they ruled out

1. **Similarity is not topology.** G2.1–G2.2 rejected the assumption that frozen
   sentence embeddings alone reliably determine exact operator, role, direction,
   polarity, and context.
2. **More correlated outputs are not semantic authority.** G2.11's atomic
   coordinate basis and G2.12's factorization both failed their locked kernels.
3. **An accurate classifier still needs an acceptance boundary.** G2.13's false
   accepts motivated the monotonic G2.14 margin gate.
4. **Exact fallback cannot validate a latent mechanism.** MICRO-LTM-3 and the I2
   sequence showed that success from deterministic traversal must be separated
   from success caused by energy or geometry.
5. **Linear depth is not branching discovery.** L1 and L3 demonstrated grounded
   transport/search depth; L4 showed that selecting among competing proof actions
   remained difficult.
6. **State movement is not causal evidence by itself.** L5 and L6 were not
   promoted; L7 instead tested whether an explicit, fixed satisfaction law makes
   the field data causally determine the equilibrium.
7. **Generated success is not benchmark mastery.** L10.1 reached 1.00 on its
   generated panel but authorized 19 incorrect local-official outputs; a low
   energy state must still be independently reproduced before authorization.

## 14. Current adopted architecture

The evidence-backed architecture is post-transformer and internally hybrid
between exact topology and continuous energy:

```text
source/archive
→ modular fail-closed compiler
→ Mumbrane exact substrate
→ G1 validation and FieldIR packing
→ indexed address/frontier/coverage
→ exact G6 or bounded L7 equilibrium lane
→ independent G9/proof/fixed-point verification
→ G10.1 constrained realization
→ G11–G13 lifecycle and persistence
```

Transformers may temporarily assist compilation or realization, but they are
replaceable boundary adapters—not persistent state, reasoning authority,
factual authority, or verification authority.

Validated components are never allowed to lend authority to an unvalidated
neighbor. For example, G2.14 does not validate raw span extraction, L1 does not
validate L7 at 64 bodies, and L7 does not validate a general-purpose decoder.

## 15. Open experimental questions

- Can raw conversational and mathematical language be compiled with exact spans,
  context, provenance, and canonical Mumbrane output at acceptable coverage?
- Can the canonical G2.14 writer be completed and validated transactionally?
- Does the L7 fixed law remain unique and useful on cyclic fields?
- Can minimap retrieval preserve complete factor influence at materialized scale?
- How does fixed-law equilibrium behave beyond 20 bodies and with many candidates?
- Can unseen branching proof selection pass without leaking route structure?
- Can a production G15 service enforce tenant, reality, evaluator, and cache
  isolation under load?
- What renderer provides fluent answers while maintaining exact claim audit?
- Can an independently verified global factor representation cover logical
  deduction without unsafe authorization?
- Can S1–S16 be completed before any API cost or scaling claim is made?

## 16. Compact registry appendix

This appendix is intentionally one row per registered experiment. Detailed
metrics remain in the linked reports.

| Experiment | Series | Status | Classification |
|---|---|---|---|
| F1 | F | PASS | F1-A — ROOT FIELD CAUSALITY PASS |
| F2 | F | PASS | F2-A — FOUR-TIER COMPOSITION PASS |
| F3 | F | PASS | F3-A — ROOT-DRIVEN BOOTSTRAP PASS |
| F4 | F | PASS | F4-A — DYNAMIC REALITY CONSTRUCTION PASS |
| F5 | F | PASS | F5-A — CONTROLLED CONVERSATIONAL BOOTSTRAP PASS |
| F6 | F | FAILED | F6-C — NATURAL CONVERSATIONAL BRIDGE NOT ESTABLISHED |
| F7 | F | PASS | F7-A — CONTROLLED TOOL AUTHORITY PASS |
| F8 | F | PASS | F8-A — BOUNDED DELEGATED PLANNING PASS |
| MICRO-LTM-1 | MICRO | FAILED | historical negative evidence |
| MICRO-LTM-2 | MICRO | FAILED | historical negative evidence |
| MICRO-LTM-3 | MICRO | FAILED | MICRO-LTM-3-E |
| G1 | G | PASS | G1-A |
| G2 | G | FAILED | registered G2 compiler failure |
| G2.1 | G | FAILED | G2.1-C |
| G2.2 | G | FAILED | G2.2-C-FROZEN-REPRESENTATION-INSUFFICIENT |
| G2.3 | G | UNCLASSIFIED | no locked classification |
| G2.4 | G | FAILED | G2.4-r1 sentence-core failure |
| G2.5 | G | ADOPTED_PROVISIONAL | experimental failure; engineering waiver |
| G2.6 | G | FAILED | G2.6-B |
| G2.7 | G | FAILED | G2.7-B |
| G2.8 | G | FAILED | G2.8-B |
| G2.9 | G | FAILED | G2.9-B |
| G2.10 | G | FAILED | G2.10-B |
| G2.11 | G | FAILED | G2.11-B |
| G2.12 | G | FAILED | G2.12-B |
| G2.13 | G | FAILED | G2.13-B |
| G2.14 | G | PASS | G2.14-A |
| G2.15 | G | FAILED | G2.15-S safe but low coverage |
| G2.16 | G | FAILED | G2.16-S safe but low coverage |
| G2.17 | G | FAILED | G2.17-S safe but low coverage |
| G2.18 | G | DEVELOPMENT_ONLY | G2.18-S |
| G2.19 | G | FAILED | G2.19-F attention not causal |
| G2.20 | G | DEVELOPMENT_ONLY | G2.20-S independent panel not predominantly blind-authored |
| G2.21 | G | DEVELOPMENT_ONLY | G2.21-S bounded exact mathematical source compiler evidence |
| G2.22 | G | FAILED | G2.22-PILOT-INTEGRITY-FAIL; one invented accepted record; full qualification not executed |
| G2.23 | G | FAILED | G2.23-C open/closed dependency failure; sentence storage passed but retrieval was not measured |
| G2.24 | G | DEVELOPMENT_ONLY | G2.24-STORE-A / G2.24-RETRIEVAL-S; blind recall invalid due ID mismatch and exact-wording ambiguity |
| G3 | G | PASS | G3-A |
| G4 | G | PASS | G4-A |
| G5 | G | PASS | G5-A |
| G6 | G | PASS | G6-A |
| G7 | G | PASS | G7-A |
| G8 | G | PASS | G8-A |
| G9 | G | PASS | G9-A |
| G10 | G | CONTROLLED_PASS | closed through G10.1 |
| G10.1 | G | PASS | G10.1-S-A |
| G11 | G | PASS | G11-A |
| G12 | G | PASS | G12-A |
| G13 | G | PASS | G13-A |
| G14 | G | CONTROLLED_PASS | G14-C-A / G14-P-NOT-READY |
| G15 | G | PLANNED | not run |
| LTM-R1 | R | PASS | LTM-R1-A |
| LTM-R2 | R | PASS | LTM-R2-A |
| LTM-I1 | INTEGRATION | PASS | LTM-I1-A |
| I1 | I | FAILED | I1-B |
| I2 | I | FAILED | I2-C |
| I2.1 | I | PASS | I2.1-A |
| I2.2 | I | PASS | I2.2-A with boundary correction |
| I2.3 | I | DEVELOPMENT_ONLY | no locked classification |
| I3 | I | DEVELOPMENT_ONLY | no locked classification |
| I3.1 | I | DEVELOPMENT_ONLY | no locked classification |
| L1 | L | CONTROLLED_PASS | L1-A |
| L2 | L | DEVELOPMENT_ONLY | no locked result |
| L3 | L | CONTROLLED_PASS | L3-A |
| L4 | L | FAILED | L4-C |
| L5 | L | UNCLASSIFIED | pending authoritative execution |
| L6 | L | DEVELOPMENT_ONLY | no locked result |
| L7 | L | CONTROLLED_PASS | L7-A |
| L8 | L | DEVELOPMENT_ONLY | reduced probe; provisional mechanism evidence |
| L9 | L | CONTROLLED_PASS | L9-A reduced controlled-English policy composition probe |
| L10 | L | FAILED | L10-D objective nonincrease failure |
| L10.1 | L | DEVELOPMENT_ONLY | incomplete verification harness; 19 incorrect authorized answers |
| L11 | L | FAILED | L11-B fresh policy compiler false acceptance |
| L12 | L | DEVELOPMENT_ONLY | L12-S local compiler/policy bridge evidence |
| L13 | L | FAILED | L13-CORPUS independent-panel and discovery failure |
| PARASITE-P1 | P | CONTROLLED_PASS | PARASITE-P1-A bounded prototype acceptance |
| A3P | P | CONTROLLED_PASS | A3P-A semantic policy compatibility pass |
| P5 | P | DEVELOPMENT_ONLY | P5-S controlled pipeline below gate |
| P9-R3 | P | DEVELOPMENT_ONLY | P9-R3-S linear optimizer recovery only |
| P12 | P | FAILED | P12-F persisted topology absent |
| P13 | P | FAILED | P13-R3-S request-local topology below gate |
| B1 | B | FAILED | B1-PREFLIGHT-FAIL |
| B2 | B | FAILED | B2-PREFLIGHT-FAIL |
| B3 | B | FAILED | B3-B visual representation/prior failure |
| S1 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S2 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S3 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S4 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S5 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S6 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S7 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S8 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S9 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S10 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S11 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S12 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S13 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S14 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S15 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| S16 | S | DEVELOPMENT_ONLY | no authoritative scaling measurement |
| LTM-A2 | AUDIT | CONTROLLED_PASS | bounded audit |
