# L9 — Compositional Reasoning-Policy Equilibrium

L9 tests whether bounded controlled-English reasoning instructions compile into
a signed policy that changes an independently verified fixed-law equilibrium
over unseen contradictory paths through 20 applications.

The isolated runtime is [Parasite-L9](../../../packages/Parasite-L9/README.md). It
has zero trainable parameters and does not import the L8 optimizer, evaluator,
corpus or controls. Controlled English is authoritative; arbitrary language,
unrestricted mathematics, cyclic fields and scaled retrieval are outside the
boundary.

The locked probe contains four query-independent 64-factor realities and 80
observations: policy compilation, depths 1/5/10/20, positive and negative
signed paths, policy twins, conjunctions, alternatives, unknowns and storage
controls. Runtime predictions are scored by an independent evaluator that
replays the complete activation state, factor state, disposition and selected
literal.

L9 specifically corrects L8’s known limitations: negative intermediates are
first-class signed inputs, objectives are recomputed from state, policies are
controlled-English inputs, and policy twins must reverse between two accepted
polarities rather than merely changing candidate to unknown.
