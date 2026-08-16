# G2.18 — Source-Faithful Paragraph-to-Mumbrane Compilation

G2.18 is an isolated compiler experiment. It tests whether short, previously
unseen English paragraphs can be preserved as minimal source-backed records in
the existing Parasite G1/Mumbrane/FieldIR substrate. It deliberately does not
construct a complete inferred graph or claim general language understanding.

The authoritative attempt is `experiments/packages/Parasite-G2-18/var/g2-18-r7`. The runtime uses
one shared `all-MiniLM-L6-v2` pass per paragraph, bounded to 128 wordpieces and
eight sentences, then deterministic record/context/relation writers and the
existing atomic field store.

The locked panel contains 64 cases: 32 locally pinned natural paragraphs and
32 blind-authored paragraphs. Source text is evaluator-visible only through
the public case file; evaluator gold is separate. The current implementation
uses an independent deterministic parser for gold construction. Blind
adjudicated gold remains the required follow-up before a full G2.18-A claim.
