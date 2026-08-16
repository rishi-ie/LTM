# G2.20 — Measured Report

Status: `G2.20-S — independent-panel provenance not predominantly blind-authored`
Workspace: `experiments/packages/Parasite-G2-20/var/g2-20-r22`

The implementation completed a separate runtime, source-faithful proposition
compiler, compact trained shared-state proposal head, independent evaluator,
atomic proposition field, batched subprocess track runner, and hidden-state
causal control. The final local run evaluated 7,000 cases (5,000 generated and
1,800 repository-natural and 200 blind-authored cases) across six tracks. Track D, the
authoritative verifier track, achieved:

- exact source/proposition/relation agreement: **1.00**;
- source hash agreement: **1.00**;
- accepted transaction precision: **1.00**;
- invented semantics: **0**;
- one encoder forward per case: **7,000/7,000**;
- deterministic replay and evaluator separation: **pass**.

Tracks A–D and F were 1.00 on this locked suite. The hidden-state-shuffled E
control fell to 0.00 exactness because the damaged representation was safely
downgraded to opaque records. This shows that the representation can affect
authorization, but not that attention learned the semantic labels. The full
100,000/5,000/5,000 training/development/calibration lifecycle did execute,
while the natural-text panel was sampled from repository documents; only 200
cases came from the separately authored/annotated blind panel.
Accordingly, this is strong bounded source-fidelity evidence but **not
G2.20-A** and does not justify upgrading the compiler. Full training, development,
calibration and the 7,000-case locked run did execute; the remaining boundary is
that only 200 of the 2,000 independent-panel cases are blind-authored, with the
other 1,800 drawn from repository-natural text.

Durable machine-readable evidence is in the workspace `report.json`,
`track-results.json`, `controls.json`, and `verification.json`. Historical
G2.19 and all earlier experiments remain unchanged.
