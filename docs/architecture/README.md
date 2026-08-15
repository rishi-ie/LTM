# Architecture documents

- [Normative LTM-ARCH-1.4 lock](architecture-lock-v2.md)
- [Historical LTM-ARCH-1.3 lock](architecture-lock-v1.md)
- [Mother Architecture thesis](mother-architecture.md) — canonical comprehensive explanatory companion
- [Best-evidenced equilibrium target](best-equilibrium.md) — selected L7/L9 equilibrium and Frontier LLM handoff contract
- [Vector-Native Mother MVP architecture](vector-native-mother-mvp-specification.md) — separate non-normative implementation design
- [Parasite v1 implementation specification](parasite-v1-implementation.md) — candidate vector-native conversational pipeline
- [Parasite v1 Technical Runtime Architecture — Root v7](parasite-v1-technical-runtime-architecture-v7.md) — as-built candidate, qualification status, and integration boundaries
- [Component internals](component-internals.md) — compiler, field, optimization, and decoder
- [Canonical LTM v1 architecture](overview.md)
- [Mumbrane semantic topology and FieldIR execution bridge](semantic-topology.md)
- [Runtime pipeline](runtime-pipeline.md)
- [Evidence boundary](evidence-boundary.md)
- [Scaling laws](scaling-laws.md)
- [FieldIR v1 compatibility contract](fieldir-v1.md)

LTM-ARCH-1.4 is the current architecture lock. LTM-ARCH-1.3 is immutable
historical evidence. The Mother Architecture and component
internals are its protected explanatory companions. The other documents are explanatory views
and background; experiment reports remain authoritative for measurements.

Across these documents, persistent LTM size is stated first as canonical
Mumbrane count `M`; ports, bytes, topology and request-active work remain
secondary descriptors rather than alternative architecture-size metrics.

## Post-L9 evidence status

`LTM-ARCH-1.4` is normative for Parasite 0.2. PARASITE-P1 is a bounded
historical prototype pass;
B1–B3 and L10 are negative results; L10.1 is development-only and authorized
19 incorrect local-official answers; S1–S16 have no authoritative scaling
measurements. G2.15–G2.17 safely failed independent raw-text coverage, and
G2.19 additionally failed its attention-causality boundary; G2.20 measured a
small source-faithful proposition index, and G2.21 provides a local exact-
mathematics transactional lane. G2.22 failed its simple-element pilot, G2.23
failed dependency classification, and G2.24 validated exact sentence storage
but not retrieval. None establishes learned semantic causality, latent
reasoning over sentence Mumbranes, or corpus-scale raw-text robustness, so
none changes the adopted compiler.
L11 failed fresh-policy compilation, while L12 remains development-only local
compiler/policy-bridge evidence. Repository reconciliation on 2026-08-10
preserves these classifications without changing `LTM-ARCH-1.3`.
See the
[series reconciliation](../experiments/series-summary.md#post-l9-evidence-reconciliation).
