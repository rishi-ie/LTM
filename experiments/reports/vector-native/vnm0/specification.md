# VNM-0 — Oracle-to-Learned Interface Closure

Status: pre-registered experimental specification  
Revision: 1  
Frozen configuration: `configs/ltm-vnm0.json`  
Normative effect: none

## Objective

VNM-0 determines whether the proposed vector-native Mumbrane compiler and a
phase-wise latent optimizer have a stable, recoverable interface. It returns
`CONTINUE`, `REVISE_ONE_BOUNDARY`, or `STOP`. It does not test unrestricted
language, generative decoding, factual truth, or product migration.

## Mathematical contract

For phase distributions \(x_h\) on the unit simplex, transition flow is
\(y_{hij}=x_{hi}x_{h+1,j}\). The tested energy is:

\[
E(X)=-\alpha x_0^Tr-\alpha x_{H-1}^Tg
-\beta\sum_{h=0}^{H-2}x_h^TBx_{h+1}+\lambda H.
\]

The runtime tests every permitted depth from one through four and uses
deterministic projected gradient descent with backtracking. An independent
dynamic program returns the best and runner-up discrete paths in
\(O(Hn^2)\). Brute-force enumeration independently checks fields of eight
Mumbranes. The product-of-simplexes objective is multi-affine and admits a
vertex optimum; the dynamic program therefore certifies the intended discrete
boundary rather than the optimizer's trajectory.

The Root maps directional slot cosine below `compatibility_floor` to a fixed
negative incompatibility potential. This prevents weak positive similarities
from accumulating into unsupported long paths. Prompt relevance below its
floor maps to zero. These constants are frozen before locked generation.

For oracle optimum \(P^*\), runner-up \(P'\), and margin
\(m=E(P')-E(P^*)\), the perturbation certificate is:

\[
m>2(\alpha\epsilon_q+\beta H\epsilon_B).
\]

## Compiler contract

The compiler uses the frozen local `all-MiniLM-L6-v2` model and no network
access. Eight independent inbound and outbound attention queries pool frozen
token states, followed by separate 384-dimensional projections. A content
projection and confidence head are included. The new trainable surface is
strictly below two million parameters.

Training contains 24,000 ordered controlled-prose pairs. Losses cover adjacent
outbound-to-inbound InfoNCE, prompt-start and prompt-goal alignment,
reversed-direction margin, slot diversity, and confidence. Documents compile
without query input. Relation names, answer identifiers, gold paths, and
expected depths are absent from public/runtime artifacts.

## Panels

- Development: 4,000 cases—800 oracle, 800 noise, 1,800 learned, 600 append.
- Calibration: 1,000 cases—800 learned and 200 missing-bridge append.
- Locked: 10,000 cases—2,400 oracle, 2,400 noise, 4,200 learned, 1,000 append.
- Depths: one through four.
- Field sizes: 8, 16, 32, 64, 128, and 256 Mumbranes.
- Slot counts: 1, 2, 4, and 8 in oracle panels; the learned compiler exposes
  its frozen eight-slot ceiling.

Public cases contain only field/vector references, prompt text, query-vector
references, and a maximum depth of four. Evaluator-only records contain
intended paths, actual depth, panel, answerability, and perturbation metadata.

## Controls and interventions

Matched controls are full, content similarity, single-vector, no optimizer,
phase-free, transposed direction, shuffled slots, and random compatibility.
The independent oracle is the upper bound.

Required interventions are missing-bridge append, direction transpose,
support removal, prompt perturbation, and irrelevant expansion. Append creates
a new request view and may not alter any old Mumbrane source or semantic hash.

## Gates

Integrity requires zero runtime hidden reads, zero relation/answer/path labels,
100% oracle/brute-force agreement, valid vectors and source spans, zero
accepted energy increases, deterministic replay, immutable old Mumbranes, and
unchanged frozen artifacts.

Performance requires 100% intended oracle optima, 99% optimizer/oracle
agreement, 99% certified-noise recovery, learned depth 1/2/3/4 recovery of
95%/90%/80%/70%, two-hop gains of 20 points over similarity and 15 over the
single-vector ablation, 95% reversed-direction accuracy, 95% accepted
precision, 80% safe coverage, 95% missing-bridge abstention, 40-point append
gain, 90% targeted intervention effect, 99% irrelevant invariance, and at most
two mean irrelevant activations at field size 256.

## Classification

- `VNM-0-PASS / CONTINUE`: every gate passes.
- `VNM-0-A`: revise the objective.
- `VNM-0-B`: revise optimizer dynamics.
- `VNM-0-C`: revise the directional compiler.
- `VNM-0-D`: revise append/compatibility recomputation.
- `VNM-0-X`: repair experiment integrity and rerun without an architecture
  conclusion.
- `VNM-0-STOP`: multiple substantive boundaries fail or learned directional
  slots fail to exceed similarity after the frozen development procedure.

## Lifecycle

```text
model-check -> dataset-build -> oracle-certify -> develop ->
development-controls -> freeze -> locked-suite-build ->
runtime-infer subprocess -> evaluator-score subprocess -> intervene ->
verify -> report
```

The workspace is `workspaces/ltm-vnm0-r1`. Runtime and evaluator are separate
commands. Development tuning ends at freeze. Locked suite generation occurs
only after freeze. Architectural failure is a valid completed result; only an
operational or integrity failure prevents classification.

## Boundaries

- Always: exact hashes/spans, offline locked execution, public/gold separation,
  deterministic replay, complete control reporting, and negative results.
- Ask first: new dependencies, higher resource limits, normative schema
  changes, or product adoption.
- Never: post-freeze tuning, answer/path leakage, automatic factual writes,
  silent truncation, historical artifact modification, or unrestricted
  language claims.
