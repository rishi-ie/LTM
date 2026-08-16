# G2.19 — Attention-Causal Robust Paragraph Compiler

G2.19 is an isolated compiler experiment intended to test whether one shared
`all-MiniLM-L6-v2` pass can causally improve short-paragraph compilation over
the deterministic G2.18 baseline. Record, context and direct-relation heads
are required to consume the same hidden state, while deterministic writers,
source verification and the existing Parasite G1/Mumbrane/FieldIR transaction
path remain authoritative.

The intended boundary is English paragraphs of at most 128 wordpieces and
eight sentences. The authoritative track requires exact source spans, typed
records, context attachment, direct relations, one encoder pass, zero invented
semantics, atomic persistence and a hidden-state perturbation control that
materially changes semantic selections. A qualifying `G2.19-A` also requires
fresh natural and blind-authored independently adjudicated text.

The experiment is isolated under `experiments/packages/Parasite-G2-19/`; it does not modify or
replace Parasite or G2.18. A pass would authorize a later integration task,
not silently change the canonical compiler.
