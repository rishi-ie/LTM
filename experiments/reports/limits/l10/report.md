# L10 — Compiled Benchmark-Knowledge Mastery Report

**Status:** FAILED / `L10-D`  
**Source workspace:** `experiments/packages/Parasite-L10/var/l10-r5`
**Source report SHA-256:** `90a90f84f23ce5872e4829d819dad7e30fff588bb4d90d4712bd74af80f0219d`

The generated locked panel reported 1.00 accuracy, depth-20 accuracy, accepted
precision, safe coverage, and full-versus-control gain. However, the registered
objective was not monotonic. The first failed boundary was
`objective_nonincrease`, yielding `L10-D` despite correct endpoint answers.

The result shows that correct labels on a controlled panel cannot validate a
latent-energy mechanism when its own objective law fails. It does not establish
official benchmark performance or benchmark mastery.
