# LTM Documentation

This is the canonical documentation index. The
[results ledger](roadmap/results-ledger.md) is the only cross-experiment status
authority.

## Architecture

- [LTM vision](../vision.md)
- [Architecture index](../architecture/README.md)
- [Normative LTM-ARCH-1.4 lock](../architecture/architecture-lock-v2.md)
- [Historical LTM-ARCH-1.3 lock](../experiments/architecture-history/architecture-lock-v1.md)
- [Mother Architecture thesis](../architecture/mother-architecture.md)
- [Best-evidenced equilibrium target](../architecture/best-equilibrium.md)
- [Compiler, field, optimization, and decoder internals](../architecture/component-internals.md)
- [Vector-Native Mother MVP architecture](../experiments/architecture-history/vector-native-mother-mvp-specification.md) — separate non-normative MVP design
- [Canonical LTM architecture](../architecture/overview.md)
- [Mumbrane semantic topology and FieldIR execution bridge](../architecture/semantic-topology.md)
- [Runtime pipeline](../architecture/runtime-pipeline.md)
- [Evidence boundary](../architecture/evidence-boundary.md)
- [Scaling laws and runtime metrics](../experiments/architecture-history/scaling-laws.md)
- [LTM-R1 compatibility contract](../architecture/fieldir-v1.md)
- [Parasite v1 active runtime](../runtime/README.md)
- [Archived Parasite 0.2 runtime](../experiments/archive/parasite-0.2/README.md)
- [Semantic-LTM research index](../experiments/semantic-ltm.md) — isolated research package and evidence boundary

## Audits

- [LTM v1 foundation audit](audits/2026-08-05-ltm-v1-foundation-audit.md)
- [Fresh architecture viability audit](audits/2026-08-06-ltm-architecture-viability-audit.md)
- [Repository link audit](audits/repository-link-audit-2026-08-18.md)
- LTM-R1 vector-native representation audit: [specification](../experiments/reports/representation/r01/specification.md) · [report](../experiments/reports/representation/r01/report.md) — PASS
- LTM-R2 universal Mumbrane representation audit: [specification](../experiments/reports/representation/r02/specification.md) · [report](../experiments/reports/representation/r02/report.md) — PASS on evaluator-owned semantic bodies
- LTM-I1 canonical FieldIR v2 integration: [specification](../experiments/reports/integration/i01/specification.md) · [report](../experiments/reports/integration/i01/report.md) — PASS on confirmed/evaluator-generated topology

## Latent-inference studies

- I1 relation-free Mumbrane latent inference: [specification](../experiments/reports/inference/i01/specification.md) · [report](../experiments/reports/inference/i01/report.md) — `I1-B` body-representation failure; authoritative r5 run
- I2 multiscale minimap latent dynamic inference: [specification](../experiments/reports/inference/i02/specification.md) · [report](../experiments/reports/inference/i02/report.md) — `I2-C` local-transition failure; fail-fast at development gate
- I2.1 aligned transition and minimap navigation: [specification](../experiments/reports/inference/i02-1/specification.md) · [report](../experiments/reports/inference/i02-1/report.md) — controlled terminal-completion pass; not arbitrary reasoning
- I2.2 global content-addressed minimap navigation: [specification](../experiments/reports/inference/i02-2/specification.md) · [report](../experiments/reports/inference/i02-2/report.md) — historical traversal demonstration; post-hoc mechanism/integrity audit required
- I2 dynamic-field mechanism audit: [evidence audit](audits/2026-08-06-i2-dynamic-field-mechanism-audit.md) — post-hoc audit: current I2 evidence does not prove the full field-law claim
- I2.3 hermetic field-law hardening: [specification](../experiments/reports/inference/i02-3/specification.md) · [report](../experiments/reports/inference/i02-3/report.md) — summary-dependent development reaches 97.67% answerable exactness through attempted depths 1–64, but is blocked by 97.85% frontier recall and 37 false accepts; no frontier-LLM superiority claim
- I3 latent-guided formal mathematical hopping: [specification](../experiments/reports/inference/i03/specification.md) · [report](../experiments/reports/inference/i03/report.md) — development stopped at the causal-control boundary; exact proof replay works, but no locked classification was authorized
- I3.1 branching mathematical reality search: [specification](../experiments/reports/inference/i03-1/specification.md) · [report](../experiments/reports/inference/i03-1/report.md) — development implementation; body-backed content-index reopening and goal-conditioned branch scoring are causal; hierarchical minimap and remaining-cost mechanisms are not yet validated

## Limit studies

- [Complete 94-experiment series summary](../experiments/reports/series-summary.md)
- L1 frozen multihop capacity: [specification](../experiments/reports/limits/l01/specification.md) · [report](../experiments/reports/limits/l01/report.md) — observed grounded formal and opaque traversal capacity through 64 hops; not arbitrary mathematics
- L2 controlled mathematical-language compilation: [specification](../experiments/reports/limits/l02/specification.md) · [report](../experiments/reports/limits/l02/report.md) — development-only
- L3 controlled mathematical ingestion and replay: [specification](../experiments/reports/limits/l03/specification.md) · [report](../experiments/reports/limits/l03/report.md) — controlled indexed 45-step evidence
- L4 unseen branching proof discovery: [specification](../experiments/reports/limits/l04/specification.md) · [report](../experiments/reports/limits/l04/report.md) — development gate failure
- L5 compiled multi-hypothesis equilibrium: [specification](../experiments/reports/limits/l05/specification.md) · [report](../experiments/reports/limits/l05/report.md) — pending authoritative execution; unclassified
- L6 causal learned-equilibrium attempt: [specification](../experiments/reports/limits/l06/specification.md) · [report](../experiments/reports/limits/l06/report.md) — development-only historical attempt
- L7 fixed-law mathematical equilibrium: [specification](../experiments/reports/limits/l07/specification.md) · [report](../experiments/reports/limits/l07/report.md) — `L7-A` controlled acyclic depth-20 pass
- L8 compiled reasoning-policy equilibrium: [specification](../experiments/reports/limits/l08/specification.md) · [report](../experiments/reports/limits/l08/report.md) — development-only reduced isolated probe; full suite remains open
- L9 compositional reasoning-policy equilibrium: [specification](../experiments/reports/limits/l09/specification.md) · [report](../experiments/reports/limits/l09/report.md) — `L9-A` reduced controlled-English signed-policy probe
- L10 compiled benchmark knowledge: [specification](../experiments/reports/limits/l10/specification.md) · [report](../experiments/reports/limits/l10/report.md) — FAILED objective-law gate
- L10.1 global-energy benchmark probe: [specification](../experiments/reports/limits/l10-1/specification.md) · [report](../experiments/reports/limits/l10-1/report.md) — DEVELOPMENT ONLY; not benchmark mastery
- L11 fresh policy compilation: [specification](../experiments/reports/limits/l11/specification.md) · [report](../experiments/reports/limits/l11/report.md) — FAILED false-accept boundary
- L12 compiler/policy bridge: [specification](../experiments/reports/limits/l12/specification.md) · [report](../experiments/reports/limits/l12/report.md) — DEVELOPMENT ONLY
- L13 minimal-Mumbrane topology boundary: [specification](../experiments/reports/limits/l13/specification.md) · [report](../experiments/reports/limits/l13/report.md) — `L13-CORPUS`; explicit-topology ceiling only
- P5, P9-R3, P12 and P13 reconciliation: [series summary](../experiments/reports/series-summary.md#9-prototype-and-benchmark-series)
- [Post-L9 prototype, benchmark, and scaling reconciliation](../experiments/reports/series-summary.md#post-l9-evidence-reconciliation)
- [Machine-readable experiment registry](../experiments/reports/registry.json)
- [Human series index](../experiments/reports/README.md)

## Roadmap

- [Parasite 0.2 next-session handoff](roadmap/parasite-0.2-handoff.md)
- [Remaining gaps to a shipping LTM](roadmap/remaining-gaps.md)
- [Falsifiable experiment program](roadmap/experiment-program.md)
- [Cumulative results ledger](roadmap/results-ledger.md)
- [LTM v1 build plan](roadmap/ltm-v1-build-plan.md)

## Foundational experiment

- [CNTG-1-R2 report](../experiments/reports/cntg-1-r2/report.md)

## MICRO-LTM mechanism studies

- MICRO-LTM-1: [specification](../experiments/reports/micro-ltm/01/specification.md) · [report](../experiments/reports/micro-ltm/01/report.md)
- MICRO-LTM-2: [report](../experiments/reports/micro-ltm/02/report.md)
- MICRO-LTM-3: [specification](../experiments/reports/micro-ltm/03/specification.md) · [report](../experiments/reports/micro-ltm/03/report.md)

## Shipping-gap experiments

| Experiment | Specification | Report | Result |
| --- | --- | --- | --- |
| G1 | [Topology](../experiments/reports/gaps/g01/specification.md) | [Report](../experiments/reports/gaps/g01/report.md) | PASS |
| G2 | [Language compiler](../experiments/reports/gaps/g02/specification.md) | [Report](../experiments/reports/gaps/g02/report.md) | ENGINEERING COMPLETE — G2.14 supplied-span conversation pass plus provisional safety-gated G2.5 reasoning |
| G2.1 | [Reasoning embedder](../experiments/reports/gaps/g02-1/specification.md) | [Report](../experiments/reports/gaps/g02-1/report.md) | FAILED |
| G2.2 | [Sentence-level reasoning compiler](../experiments/reports/gaps/g02-2/specification.md) | [Report](../experiments/reports/gaps/g02-2/report.md) | FAILED — frozen representation insufficient |
| G2.3 | [Hierarchical sentence-to-topology compiler](../experiments/reports/gaps/g02-3/specification.md) | [Report](../experiments/reports/gaps/g02-3/report.md) | DEVELOPMENT ONLY — NO LOCKED CLASSIFICATION |
| G2.4-r1 | [Atom-vector topology language compiler](../experiments/reports/gaps/g02-4/specification.md) | [Report](../experiments/reports/gaps/g02-4/report.md) | SENTENCE-CORE FAILURE; linker/memory phase still open |
| G2.5 | [Typed atom coordinate compiler](../experiments/reports/gaps/g02-5/specification.md) | [Report](../experiments/reports/gaps/g02-5/report.md) | ADOPTED PROVISIONAL BASELINE — measured classification remains failed |
| G2.6 | [Dual-prototype atom-pair compiler](../experiments/reports/gaps/g02-6/specification.md) | [Report](../experiments/reports/gaps/g02-6/report.md) | FAILED — joint routing kernel failure |
| G2.7 | [Frozen semantic reasoning-atom compiler](../experiments/reports/gaps/g02-7/specification.md) | [Report](../experiments/reports/gaps/g02-7/report.md) | DEVELOPMENT GATE FAILED — locked run not authorized |
| G2.8 | [Versioned golden-atom topology compiler](../experiments/reports/gaps/g02-8/specification.md) | [Report](../experiments/reports/gaps/g02-8/report.md) | DEVELOPMENT GATE FAILED — topology kernel failure; locked run not authorized |
| G2.9 | [Post-attention golden-query compiler](../experiments/reports/gaps/g02-9/specification.md) | [Report](../experiments/reports/gaps/g02-9/report.md) | DEVELOPMENT GATE FAILED — comparator kernel failure; locked run not authorized |
| G2.10 | [Behavioral topology coordinate compiler](../experiments/reports/gaps/g02-10/specification.md) | [Report](../experiments/reports/gaps/g02-10/report.md) | DEVELOPMENT GATE FAILED — behavioral coordinate is separable but learned reconstruction coverage is insufficient; locked run not authorized |
| G2.11 | [Atomic attention-to-Mumbrane compiler](../experiments/reports/gaps/g02-11/specification.md) | [Report](../experiments/reports/gaps/g02-11/report.md) | `G2.11-B` — latest r3 kernel precision `0.9357`, safe coverage `0.7025`; extraction phase stopped |
| G2.12 | [Factorized atomic operator–role compiler](../experiments/reports/gaps/g02-12/specification.md) | [Report](../experiments/reports/gaps/g02-12/report.md) | `G2.12-B` — r3 gold-span kernel precision `0.5979`, safe coverage `0.6783`, severe accepted errors `1,158`; fail-fast stop |
| G2.13 | [Conversational Mumbrane compiler](../experiments/reports/gaps/g02-13/specification.md) | [Report](../experiments/reports/gaps/g02-13/report.md) | `G2.13-B` — act F1 `0.9992`, accepted precision `0.9425`, reference accuracy `0.9167`, 115 incorrect accepted predictions; fail-fast stop |
| G2.14 | [Margin-gated conversational compiler](../experiments/reports/gaps/g02-14/specification.md) | [Report](../experiments/reports/gaps/g02-14/report.md) | `G2.14-A` — supplied-span pass; accepted precision `1.0000`, safe coverage `0.9998`, zero incorrect accepted predictions |
| G3 | [Addressing](../experiments/reports/gaps/g03/specification.md) | [Report](../experiments/reports/gaps/g03/report.md) | PASS |
| G4 | [Active frontier](../experiments/reports/gaps/g04/specification.md) | [Report](../experiments/reports/gaps/g04/report.md) | PASS |
| G5 | [Coverage certificate](../experiments/reports/gaps/g05/specification.md) | [Report](../experiments/reports/gaps/g05/report.md) | PASS |
| G6 | [Relation engine](../experiments/reports/gaps/g06/specification.md) | [Report](../experiments/reports/gaps/g06/report.md) | PASS |
| G7 | [Structured optimizer](../experiments/reports/gaps/g07/specification.md) | [Report](../experiments/reports/gaps/g07/report.md) | PASS |
| G8 | [Memory-bounded batching](../experiments/reports/gaps/g08/specification.md) | [Report](../experiments/reports/gaps/g08/report.md) | PASS |
| G9 | [Independent verifier](../experiments/reports/gaps/g09/specification.md) | [Report](../experiments/reports/gaps/g09/report.md) | PASS |
| G10 | [Verified decoder](../experiments/reports/gaps/g10/specification.md) | [Report](../experiments/reports/gaps/g10/report.md) | PASS VIA G10.1; ORIGINAL RUN MODEL-LIMITED |
| G10.1 | [Strict FieldIR surface realization](../experiments/reports/gaps/g10-1/specification.md) | [Report](../experiments/reports/gaps/g10-1/report.md) | PASS |
| G11 | [Memory lifecycle](../experiments/reports/gaps/g11/specification.md) | [Report](../experiments/reports/gaps/g11/report.md) | PASS |
| G12 | [Persistent storage](../experiments/reports/gaps/g12/specification.md) | [Report](../experiments/reports/gaps/g12/report.md) | PASS |
| G13 | [1M-to-100M scale](../experiments/reports/gaps/g13/specification.md) | [Report](../experiments/reports/gaps/g13/report.md) | PASS (controlled) |
| G14 | [Unified benchmark](../experiments/reports/gaps/g14/specification.md) | [Report](../experiments/reports/gaps/g14/report.md) | CONTROLLED PASS / PRODUCT NOT READY |

## Integration validation

| Experiment | Specification | Report | Result |
| --- | --- | --- | --- |
| LTM-I1 | [Canonical FieldIR v2 integration](../experiments/reports/integration/i01/specification.md) | [Report](../experiments/reports/integration/i01/report.md) | `LTM-I1-A` — canonical representation path passes; G2.5 handoff remains diagnostic |
| LTM-I2.1 | [Root-conditioned compiler qualification](../experiments/reports/integration/i02/specification.md) | [Report](../experiments/reports/integration/i021/report.md) | DEVELOPMENT ONLY — no frozen independent corpus or locked result |
| LTM-I2.2 | [Transactional Parasite integration](../experiments/reports/integration/i022/specification.md) | [Report](../experiments/reports/integration/i022/report.md) | DEVELOPMENT ONLY — no frozen lifecycle/fault result |
| LTM-I2.3 | [Real conversational qualification](../experiments/reports/integration/i023/specification.md) | [Report](../experiments/reports/integration/i023/report.md) | DEVELOPMENT ONLY — no ordinary-use qualification result |
| VNM-0 | [Oracle-to-learned interface closure](../experiments/reports/vector-native/vnm0/specification.md) | — | PRE-REGISTERED — separate non-normative vector-native MVP experiment |

## Conventions

- [Repository layout and future experiment convention](conventions/repository-layout.md)
