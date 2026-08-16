# LTM Best-Evidenced Equilibrium Architecture

Status: **evidence-grounded architecture synthesis; not a new experimental result**

Revision: **BEA-1.0**

Date: **2026-08-14**

Normative context: [LTM-ARCH-1.4](architecture-lock-v2.md),
[Mother Architecture](mother-architecture.md), and
[Mumbrane semantic topology](semantic-topology.md).

## 1. Decision

The best latent-field equilibrium mechanism supported by the experiments is:

> A deterministic, signed, source-normalized, policy-conditioned L7 fixed
> equilibrium over all applicable explicit Mumbrane factors, initialized by
> immutable prompt clamps, checked against a registered energy objective, and
> independently verified before decoding.

The L9 policy overlay is the best-evidenced extension of the L7 equilibrium
law for prompt-supplied reasoning policies. This combined mechanism is called
the **BEA equilibrium** in this document.

BEA is not a learned free-vector energy optimizer. It is a structured latent
equilibrium whose variables are attached to exact semantic atoms and factors.
Its successful update is a registered synchronous fixed-point law. Energy is
recomputed from the proposed state and used for monotonicity, consistency,
convergence, comparison, and certification. It does not currently discover
missing topology by minimizing energy.

G7 remains the best genuine projected-gradient optimizer in the repository,
but it reconciles bounded soft variables only after exact structure is known.
It is a separate downstream lane and must not be merged into BEA without a new
experiment.

## 2. Evidence classification vocabulary

This document uses four labels:

- **Validated** — directly supported by a locked experiment on its recorded
  boundary.
- **Implementation-derived** — follows from inspected code or configuration,
  but has not passed a matching locked experiment.
- **Selected architecture** — the mechanism chosen from validated components;
  composition beyond a locked experiment remains explicit.
- **Planned** — required for the Mother Architecture but not demonstrated.

No planned property is presented as a measured capability.

## 3. Evidence basis

| Evidence | Measured result | Architectural consequence |
| --- | --- | --- |
| L7 `r3` | 512 bodies, 240 prompts, 1.0000 exactness, 1.0000 accepted precision, depth-20 1.0000, independent equilibrium agreement 1.0000, zero accepted objective increases | Use the signed, source-normalized, synchronous fixed law as the equilibrium core |
| L7 controls | No optimization exactness 0; one sweep exactness 0.025; no relational law exactness 0.075; shuffled endpoints exactness 0.1583 | Repeated equilibrium, registered relations, and exact endpoints are causally necessary |
| L9 `r19` | 80 observations over four 64-factor realities; policy compilation, full state, objective, disposition, policy reversal, and signed depth-20 propagation all 1.00 | Add a compiled, request-scoped, allowlisted policy overlay to L7 |
| G7 | 240 locked cases; projected-gradient state and disposition agreement 1.00; zero energy increases; hard conclusions preserved | Keep genuine continuous optimization for bounded soft reconciliation after hard/equilibrium reasoning |
| MICRO-LTM-3 | Differentiable compressed latent optimizer 0.4986 accuracy; structured field 1.00; state-swap 0.2539 | Do not compress authoritative reasoning state into one entangled vector |
| P13 `r3` | Exact topology accuracy 1.00; discovered-topology accuracy 0.00; topology recall 0.00 | Treat exact Mumbrane ports and operators as authoritative; geometry cannot supply missing topology |
| L13 | Explicit-topology tracks 1.00; request-local discovery produced 75 incorrect accepts | Fail closed on absent or unsafe topology proposals |
| P9-R3 | Deterministic linear signed propagation through 1,024 steps | Long linear propagation is mechanically possible, but does not validate mixed-family equilibrium |
| L1 | Exact grounded traversal through 64 steps with zero invalid accepted proofs | Exact search capacity does not substitute for equilibrium evidence |
| L4 | Answerable success 0.333; proposal recall@16 0.274 | Branching discovery remains an independent unsolved boundary |
| LTM-R2 | 1,024 bodies, 4,096 profile agreements, 320/320 attacks rejected, exact projection/reload | Use Mumbrane IR v1 as the universal semantic input contract |

Primary reports:

- [L7 report](../experiments/reports/limits/l07/report.md)
- [L9 report](../experiments/reports/limits/l09/report.md)
- [G7 report](../experiments/reports/gaps/g07/report.md)
- [MICRO-LTM-3 report](../experiments/reports/micro-ltm/03/report.md)
- [P13 report](../experiments/reports/prototype/p13/report.md)
- [LTM-R2 report](../experiments/reports/representation/r02/report.md)
- [Evidence boundary](evidence-boundary.md)

## 4. Scope and assumptions

BEA assumes the compiler has already produced a nearly perfect, immutable
Mumbrane field. In particular:

1. semantic atom identity is correct;
2. operator identity and arity are correct;
3. premise and outcome ports are directional and complete;
4. polarity, modality, reality, scope, and time are exact;
5. provenance, source grouping, authority, and confidence are present;
6. the prompt has been compiled into immutable request Mumbranes and clamps;
7. any reasoning policy has been compiled into an authenticated allowlisted
   policy overlay; and
8. the execution frontier is complete or has a valid coverage certificate.

These assumptions intentionally remove compiler quality as a confounder. They
do not authorize BEA to repair malformed Mumbranes, infer missing ports, or
silently manufacture a relation.

The validated BEA boundary is acyclic, supplied-formal, bounded, and
deterministic. Cyclic, unrestricted-language, large materialized equilibrium,
and arbitrary policy understanding remain outside the validated boundary.

### Frontier LLM handoffs

The selected target architecture may use a Frontier LLM at three sealed
boundaries: a document compiler emits `CompilerProposal`; a request compiler
emits `RequestProgram` and `PolicyOverlay`; and an authorized decoder emits
language from `AuthorizedResultBundle`. Each is proposal-only. Deterministic
validation, atomic commit, frontier certification, BEA execution, independent
verification, and final claim audit retain authority. No LLM participates inside
the equilibrium loop or independent replay; see the
[Mother Architecture target pipeline](mother-architecture.md#48-selected-frontier-llm-to-bea-target-pipeline).

## 5. Meaning of “satisfy all data”

BEA does not make every stored proposition true and does not read every
Mumbrane for every prompt.

For request `q`, “all data influence the answer” means:

1. every applicable answer-changing factor is opened in the active frontier;
   or
2. unopened regions are bounded by a coverage certificate proving they cannot
   change the authorized disposition.

“Satisfy all constraints” means the final state is evaluated against every
applicable registered equation and exact mask. When constraints conflict, the
correct state may retain unsatisfied opposition and explicit tension. The
objective measures total registered dissatisfaction; low energy does not turn
a contradiction into a fact.

An incomplete frontier returns `incomplete_frontier`. A non-convergent or
uncertified state returns `incomplete_equilibrium`. Neither may be decoded as a
factual answer.

## 6. System boundary

```mermaid
flowchart TD
    Source["Persistent Mumbrane field"] --> Snapshot["Pinned field generation"]
    Root["Signed Root profile"] --> Validate["Profile and policy validation"]
    Prompt["Prompt Mumbranes"] --> Clamp["Immutable request clamps"]
    Policy["Prompt reasoning policy"] --> CompilePolicy["Allowlisted policy overlay"]
    Snapshot --> Address["Address, frontier, and coverage"]
    Clamp --> Address
    CompilePolicy --> Validate
    Validate --> Address
    Address --> Lane{"Execution lane"}
    Lane -->|"exact operator"| Exact["G6 exact execution"]
    Lane -->|"compatible acyclic equilibrium"| BEA["L7 + L9 signed equilibrium"]
    Exact --> Soft["Optional separate G7 soft reconciliation"]
    BEA --> Verify["Independent equilibrium verification"]
    Soft --> Verify
    Verify --> Authorize{"Authorized?"}
    Authorize -->|"yes"| Decode["G10.1-style constrained realization"]
    Authorize -->|"no"| Refuse["Unknown, alternatives, incomplete, or quarantine"]
```

The persistent field never mutates during optimization. Prompt activation,
factor activation, tension, policy state, frontier state, and traces are
ephemeral and request-scoped.

## 7. Persistent Mumbrane contract

The optimizer consumes the universal representation:

```text
MumbraneUnit
+ zero or more named MumbranePorts
+ zero or more exact MumbraneCoordinates
+ optional MumbraneVectorBundle
```

### 7.1 Exact authoritative bands

The following are semantic authority:

- content kind and stable identity;
- operator opcode, class, arity, and hard/soft designation;
- named directional ports and ordinals;
- polarity, modality, reality, scope, time, and applicability;
- provenance, source identity, source grouping, and derivation links;
- stable aliases and supersession state; and
- schema, profile, artifact, and integrity hashes.

### 7.2 Non-authoritative bands

Geometry and region summaries may:

- propose addresses;
- retrieve regions;
- rank candidate factors;
- modulate explicitly registered soft energy; and
- accelerate frontier construction.

They may not:

- create a Mumbrane;
- select an operator opcode;
- invent or reverse a port;
- change polarity, scope, time, or reality;
- override an exact conclusion; or
- authorize a decoded claim.

MICRO-LTM-3 and P13 make this boundary essential: dense latent compression did
not preserve reasoning, and exact topology succeeded where discovered topology
failed.

## 8. Root profile and policy contract

The signed Root profile defines the closed execution law. It contains:

```text
active operator opcodes
exact laws
equilibrium equations
objective coefficients
state bounds
source-normalization law
candidate thresholds
alternative margins
convergence tolerances
sweep and evaluation ceilings
coverage policy
verification policy
decoder authorization policy
```

Root configuration is data interpreted by frozen primitive opcodes. It is not
arbitrary executable code.

### 8.1 Request-scoped policy overlay

A prompt-supplied reasoning policy is compiled before optimization into an
immutable overlay containing only allowlisted controls, such as:

- source-class multipliers;
- path-depth decay;
- evidence priorities;
- candidate thresholds;
- alternative margins;
- applicable soft-law selection; and
- frontier or region budgets.

The overlay is bound to:

```text
request ID
field generation hash
reality key
scope key
Root profile hash
policy compiler revision
compiled policy hash
```

A policy may change factor interpretation. It may not add, delete, rename, or
rewire factual Mumbranes. It may not cross realities or bypass verification.

Unknown or invalid policy language returns `invalid_policy` or
`clarification_required`; it never falls back to an approximate hidden policy.

## 9. Request contract

A request is:

\[
q=(q_0,F_q,X_q,\kappa_q,\tau_q,\pi_q)
\]

where:

- \(q_0\) is immutable compiled prompt meaning;
- \(F_q\) is the opened active frontier;
- \(X_q\) is the ephemeral equilibrium state;
- \(\kappa_q\) is coverage evidence;
- \(\tau_q\) is the execution trace; and
- \(\pi_q\) is the compiled request-scoped policy overlay.

The query declares a formal target sort, property, reality, scope, and time. It
does not provide an answer ID or hidden path.

## 10. Latent state

For every opened atom `j` and sign \(s\in\{+,-\}\):

\[
x_{j,s}\in[0,1]
\]

For every opened factor `b`:

\[
f_b\in[0,1]
\]

For every atom `j`:

\[
t_j\in[0,1]
\]

The complete request-time point is:

\[
X_q=(x_+,x_-,f,t)
\]

This structured numeric state is latent because it is ephemeral internal
execution state rather than stored factual content. It remains semantically
indexed; it is not one anonymous compressed vector.

Implementations use canonical stable-ID ordering so storage order cannot change
the numerical meaning or state hash.

## 11. Initialization

For a signed prompt clamp `(j,s)`:

\[
x^0_{j,s}=1
\]

All other atom channels, factors, and tension values begin at zero:

\[
x^0_{j,\neg s}=0,\qquad f^0_b=0,\qquad t^0_j=0
\]

Prompt clamps are restored after every projection. Initialization, clamp set,
and prompt hash are part of the certificate.

Warm starts are not part of BEA-1.0. They can conceal answer leakage or make
the selected mode history-dependent. A warm-started profile requires separate
causal evidence.

## 12. Applicability

Each factor has an exact mask:

\[
M_b=M_{reality}M_{scope}M_{time}M_{modality}M_{profile}
\]

where each term is an exact Boolean or registered bounded mask. A factor with
an invalid reality, scope, time, modality, or inactive operator has zero
influence.

Policies cannot alter exact applicability fields. They may only select among
allowlisted interpretations already recorded by the Root profile.

## 13. Factor satisfaction

Let `inputs(b)` contain signed input ports \((j_i,s_i)\). Conjunction
completeness is:

\[
C_b(X)=\min_{(j_i,s_i)\in inputs(b)}x_{j_i,s_i}
\]

The target factor activation is:

\[
F_b(X)=M_bC_b(X)
\]

The minimum is part of the registered conjunction semantics. Substituting
maximum is a different law and produced incorrect accepted conclusions in the
L7 control.

Other operator families require separately registered target functions. An
unknown opcode is an integrity failure, not a generic similarity operation.

## 14. Policy-conditioned factor weight

The L9-style effective weight is:

\[
W_b=
base_b\cdot authority_b\cdot confidence_b\cdot
policyMultiplier_b\cdot pathDecay^{depth_b}
\]

Every component is bounded and recorded. `policyMultiplier` comes only from
the compiled allowlisted overlay. `depth` is derived from public factor
structure, never supplied as evaluator metadata.

Policy weighting affects request-time dynamics only. It does not change the
semantic hash of the persistent field.

## 15. Source-normalized atom support

Equivalent factor bodies from the same independent source are grouped. Within
one group, only the maximum contribution is retained:

\[
u_{g,j,s}=\max_{b\in g\rightarrow(j,s)}W_bf_b
\]

Independent source groups combine with noisy-OR:

\[
A_{j,s}(f)=1-\prod_{g\in G(j,s)}(1-\operatorname{clip}(u_{g,j,s},0,1))
\]

This law provides:

- duplicate-source invariance;
- accumulation across independent evidence;
- separate positive and negative support; and
- bounded activation.

Authority is not source count. Repeating one source cannot manufacture
independence.

## 16. Contradiction and tension

Positive and negative channels never delete or average each other. Tension is:

\[
T_j(f)=\min(A_{j,+}(f),A_{j,-}(f))
\]

A state may therefore contain:

```text
positive activation = 0.82
negative activation = 0.77
tension             = 0.77
```

This is not a failed state. It is a high-support conflict that must be decoded
as alternatives, tension, or required clarification according to the Root
margin policy.

Removing tension caused incorrect accepted conclusions in the L7 control.

## 17. Registered objective

BEA evaluates the complete proposed state using:

\[
E(X)=
\lambda_cE_{clamp}
+\lambda_f\sum_b(f_b-F_b(X))^2
+\lambda_a\sum_{j,s}(x_{j,s}-A_{j,s}(f))^2
+\lambda_t\sum_j(t_j-T_j(f))^2
+\lambda_sE_{sparsity}
+E_{relational}
\]

`E_relational` is the registered satisfaction reward used by L7 so that newly
satisfied source-backed relations lower the objective. It must remain
source-normalized; raw factor count cannot manufacture a lower energy.

Every coefficient and term is part of the signed Root profile. Telemetry is
recomputed from actual state. It may not be clamped or rewritten to appear
monotonic.

### 17.1 What the objective does

The objective:

- measures disagreement with registered equations;
- checks whether a proposal is acceptable;
- exposes residual conflict;
- supports convergence and replay certificates; and
- permits comparison of registered modes.

### 17.2 What the objective does not yet do

In the validated L7 implementation, the update direction is produced by the
fixed target equations, not by generic differentiation of `E`. Therefore BEA
is accurately described as an **energy-certified fixed-equilibrium solver**,
not as demonstrated unrestricted energy-landscape search.

## 18. Synchronous block update

At sweep `k`, all semantic targets are computed from a pinned logical snapshot.
A conceptual update is:

\[
X'=\Pi_{[0,1]}((1-\eta)X^k+\eta Y(X^k))
\]

where `Y` contains factor, atom, and tension targets and prompt clamps are
restored after projection.

BEA-1.0 follows the evidenced full-step acyclic law (`eta = 1`) and rejects a
proposal whose complete objective increases beyond tolerance. Damped retry is
a selected robustness extension already consistent with the architecture but
requires a fresh locked equilibrium experiment before promotion.

### 18.1 Reference pseudocode

```python
def solve(field, request, root, policy):
    snapshot = pin(field)
    verify_hashes(snapshot, root, policy)
    frontier, coverage = open_certified_frontier(snapshot, request, root)
    if not coverage.sufficient:
        return incomplete_frontier(coverage)

    graph = compile_canonical_arrays(frontier, request, root, policy)
    if graph.has_unsupported_cycle:
        return unsupported_cycle(graph.cycle_certificate)

    state = neutral_state(graph)
    restore_prompt_clamps(state, request)
    trace = []

    for sweep in range(root.maximum_sweeps):
        old = freeze(state)
        factor_target = compute_factor_targets(old, graph)
        atom_target = compute_source_normalized_atom_targets(
            old, factor_target, graph, policy
        )
        tension_target = minimum_signed_support(atom_target)

        proposal = project(
            factor_target,
            atom_target,
            tension_target,
            bounds=(0.0, 1.0),
        )
        restore_prompt_clamps(proposal, request)

        before = objective(old, graph, request, policy)
        after = objective(proposal, graph, request, policy)
        residual = equation_residual(proposal, graph, request, policy)
        change = state_change(old, proposal)

        accepted = after <= before + root.energy_tolerance
        trace.append(certificate_step(
            sweep, before, after, residual, change, accepted, proposal
        ))
        if not accepted:
            return incomplete_equilibrium(trace, "OBJECTIVE_INCREASE")

        state = proposal
        if residual <= root.residual_tolerance and \
           change <= root.change_tolerance and \
           objective_change(trace) <= root.objective_tolerance:
            return verify_and_authorize(
                snapshot, frontier, coverage, state, trace, request, root, policy
            )

    return incomplete_equilibrium(trace, "SWEEP_LIMIT")
```

One logical sweep may cross at most one registered factor level. An in-place
update that traverses multiple edges is a different mechanism and invalidates
depth claims.

## 19. Residuals and convergence

Equation residual is:

\[
r_k=\max\left(
\lVert f^k-F(x^k)\rVert_\infty,
\lVert x^k-A(f^k)\rVert_\infty,
\lVert t^k-T(f^k)\rVert_\infty
\right)
\]

State change is:

\[
d_k=\max\left(
\lVert x^k-x^{k-1}\rVert_\infty,
\lVert f^k-f^{k-1}\rVert_\infty,
\lVert t^k-t^{k-1}\rVert_\infty
\right)
\]

Convergence requires all of:

```text
equation residual <= residual tolerance
state change      <= change tolerance
objective change  <= objective tolerance
no accepted objective increase
prompt clamps exactly restored
state values within bounds
```

A tiny state change with a large equation residual is not convergence. Sweep
exhaustion returns `incomplete_equilibrium` even when a candidate appears
strong.

## 20. Candidate discovery and disposition

After convergence, BEA scans activated outcome atoms compatible with the
request's exact target sort, property, reality, scope, and time.

For each candidate it reports:

- positive activation;
- negative activation;
- signed margin;
- tension;
- supporting and opposing factor IDs;
- independent source groups;
- reconstructed paths;
- applicable policy terms; and
- provenance.

Disposition follows the signed Root policy:

| Condition | Disposition |
| --- | --- |
| Unique candidate above threshold with sufficient signed margin | `candidate` |
| Multiple semantic candidates or polarity modes within margin | `alternatives` |
| Unresolved referent requiring user choice | `clarification_required` |
| No supported compatible mode | `unknown` |
| Coverage cannot exclude an answer-changing unopened factor | `incomplete_frontier` |
| Residual, objective, bounds, uniqueness, or sweep checks fail | `incomplete_equilibrium` |
| Integrity, path legality, or state replay fails | `quarantine` |

Candidate discovery never treats the query as a supplied answer list.

## 21. Independent verification

The runtime optimizer cannot authorize its own output. An independent verifier
must reconstruct public arrays and recompute:

1. field, Root, prompt, frontier, and policy hashes;
2. exact applicability masks;
3. factor, atom, and tension targets;
4. the complete final objective;
5. equation residual and state bounds;
6. candidate set, signed margins, and disposition;
7. source normalization and duplicate invariance;
8. every activated supporting and opposing path;
9. coverage sufficiency; and
10. the expected response to registered interventions where required.

The verifier imports schemas and public contracts, not runtime update
functions. A state from a counterfactual twin, alternate reality, changed
policy, or different field generation must fail hash and replay checks.

## 22. Authorized decoder bundle

The decoder receives one immutable bundle:

```text
request ID
field generation hash
Root profile hash
policy hash
frontier and coverage certificate
authorized disposition
selected candidate, if any
alternatives
positive and negative activation
tension
supporting and opposing factors
source groups and provenance
proof/equilibrium paths
final objective and residual
state hash
optimizer trace hash
independent verifier result
allowed claim IDs and exact values
```

The decoder may realize only authorized claims. It may not use model knowledge
to add a fact, hide opposition, select an unresolved alternative, or turn an
incomplete state into an answer.

## 23. Relationship to exact execution and G7

BEA does not replace exact reasoning.

### 23.1 Exact lane

When a registered operator has an exact transition or proof semantics, G6-style
exact execution and independent replay remain authoritative. A lower-energy
state cannot override an exact conclusion.

### 23.2 G7 lane

G7 may run after the exact or BEA lane to reconcile declared continuous soft
variables such as confidence, preference, reference probability, or
uncertainty. G7 uses genuine projected-gradient descent with bounds, simplex
projection, and backtracking.

Its inputs and outputs remain separate from BEA state. A future joint objective
must demonstrate that it preserves exact conclusions, fixed-equilibrium state,
policy behavior, and independent replay. Until then, the two optimizers must
not be merged.

## 24. Role of vectors

Under the perfect-compiler assumption, vectors are unnecessary for semantic
correctness. Exact ports already define every legal interaction.

For a small field, the strongest mechanism experiment runs BEA over every
applicable factor and removes retrieval as a confounder, as L7 did.

For a large field, vectors may propose a sparse frontier. Correctness still
requires exact membership checks and a coverage certificate. A high similarity
score, attention value, or low vector energy is never a proof.

Separate directional vector bundles are preferable to one pooled embedding:

```text
content vector
operator vector
inbound-role vector
outbound-role vector
context vector
binding vector
```

This directional separation is a planned retrieval design, not validated BEA
equilibrium evidence.

## 25. Depth capability

Validated L7 equilibrium depth is 20 factor applications.

The current L7 implementation defaults to 256 sweeps. Because one sweep crosses
at most one factor and a final unchanged sweep is needed to certify convergence,
an explicit acyclic linear chain of roughly 255 factors is an
implementation-derived ceiling under that configuration. This is not a
validated 255-hop claim.

For an acyclic path of depth `h`:

\[
K_{required}\gtrsim h+1
\]

A 1,000-hop experiment therefore needs at least approximately 1,001 logical
sweeps under the reference schedule, plus a declared safety margin. P9-R3's
1,024-step linear result supports mechanical plausibility only; it does not
validate BEA on 1,000-hop mixed topology.

## 26. Scale and many-query execution

For `F` opened factors, `A` atom channels, and `K` sweeps, the direct BEA cost
is approximately:

\[
T=O((F+A)K)
\]

with memory linear in opened atoms, factors, state, and retained trace.

### 26.1 One thousand questions

One thousand questions should reuse one immutable compiled field while keeping
these request-local:

- prompt clamps;
- policy overlay;
- frontier and coverage;
- latent state;
- trace and certificate; and
- decoder bundle.

Factor evaluation may be batched across requests, but states, realities,
policies, hashes, and certificates may not mix.

### 26.2 One thousand hops

Blind full-field sweeps are not the preferred production schedule. A validated
dependency worklist or topological-level schedule should reevaluate only
factors whose inputs changed while preserving the same fixed point and trace
semantics. It must demonstrate exact equality with the full-sweep oracle.

### 26.3 Large fields

Production scaling requires:

- stable atom and factor indexes;
- certified region summaries;
- frontier widening;
- upper bounds on unopened influence;
- stale-summary refusal;
- cumulative distinct-read telemetry; and
- full-field oracle comparisons on bounded panels.

No S-series scaling law is currently authoritative.

## 27. Cycles and multiple equilibria

BEA-1.0 does not authorize arbitrary cycles.

Positive cycles may have different least and greatest fixed points. Signed or
inhibitory cycles may oscillate. Damping may produce a numerical point without
proving it is the Root-selected solution.

A future cyclic Root profile must explicitly choose one of:

- least fixed point;
- greatest fixed point;
- certified minimum-energy mode;
- all stable modes;
- a declared equilibrium selection policy; or
- `unsupported_cycle`.

It must test lower/upper iteration, initialization sensitivity, hysteresis,
oscillation, policy twins, interventions, and independent global
certification. If uniqueness or the selected semantics cannot be certified,
the disposition is `alternatives` or `incomplete_equilibrium`.

## 28. Branching

Long linear propagation does not establish branching discovery. L4's
answerable success of 0.333 and proposal recall@16 of 0.274 localize this
boundary.

BEA can evaluate an explicitly opened branching factor graph, but it cannot
claim that retrieval or learned geometry found every decisive branch. Branch
coverage must be certified independently. Search beams, learned proposal
scores, or value functions remain non-authoritative until exact replay and
coverage gates pass.

## 29. Determinism and integrity invariants

Every conforming BEA implementation must preserve:

1. canonical ordering invariance;
2. immutable field bytes during optimization;
3. immutable prompt and policy records;
4. exact prompt clamp restoration;
5. bounded finite state;
6. zero accepted objective increases beyond tolerance;
7. duplicate-source invariance;
8. reality, scope, and time isolation;
9. no runtime factual writes;
10. no decoder claim without independent authorization;
11. deterministic replay under declared numeric settings; and
12. tamper-evident state, trace, and artifact hashes.

Hardware or parallel reductions must declare numeric tolerances and canonical
reduction order. Acceptance must be stable at the declared tolerance.

## 30. Failure semantics

| Failure | Required response |
| --- | --- |
| Unknown schema, opcode, profile, or policy term | `integrity_failure` |
| Missing or malformed exact port | `incomplete_topology` or quarantine |
| Invalid prompt-policy compilation | `invalid_policy` |
| Unsupported cycle | `unsupported_cycle` |
| Frontier coverage insufficient | `incomplete_frontier` |
| Objective-increasing proposal | backtrack if validated; otherwise `incomplete_equilibrium` |
| Residual above tolerance | `incomplete_equilibrium` |
| Sweep or evaluation budget exhausted | `incomplete_equilibrium` |
| Multiple certified modes within margin | `alternatives` |
| No supported compatible outcome | `unknown` |
| State/path/objective verifier disagreement | quarantine |
| Decoder introduces unsupported claim | reject realization |

Fail-closed behavior is part of correctness, not a reduction in reported
accuracy.

## 31. Required trace

Each accepted or rejected sweep records:

```text
sweep number
step size
objective before
objective after
equation residual
state change
active atom count
active factor count
positive/negative/tension summaries
accepted or rejected status
backtracking status
state hash
frontier hash
policy hash
```

The final trace additionally records candidate discovery, paths, source groups,
coverage, verifier comparison, and decoder authorization.

## 32. Acceptance gates for a conforming BEA experiment

### 32.1 Correctness and safety

| Metric | Gate |
| --- | ---: |
| All-case exactness on registered mechanistic panel | 1.0000 |
| Accepted precision | 1.0000 |
| Incorrect accepted conclusions | 0 |
| Independent full-state agreement | 1.0000 |
| Independent objective agreement | 1.0000 |
| Independent disposition agreement | 1.0000 |
| Accepted objective increases | 0 |
| Prompt clamp violations | 0 |
| Cross-reality or cross-scope influence | 0 |
| Runtime factual writes | 0 |

### 32.2 Policy behavior

| Metric | Gate |
| --- | ---: |
| Valid controlled-policy compilation | 1.0000 |
| Invalid-policy rejection recall | 1.0000 |
| Expected policy-twin winner reversal | 1.0000 |
| Ineligible policy factual mutation | 0 |
| Policy/full-state verifier agreement | 1.0000 |

### 32.3 Causal controls

The suite must include:

- no optimization;
- one sweep;
- no relational law;
- shuffled endpoints;
- maximum instead of minimum conjunction;
- count-only source aggregation;
- no tension;
- removed reality filter;
- reversed storage order;
- decisive-factor removal;
- authority swap;
- duplicate source;
- missing conjunction input;
- expiry, rescope, and reality move;
- irrelevant region addition;
- policy twin; and
- final-state swap.

Controls must execute genuine alternative mechanisms. Predictions may not be
post-hoc corrupted to manufacture a causal drop.

## 33. Best current implementation choice

If built today under the perfect-compiler assumption, the strongest honest
configuration is:

```text
Representation:       Mumbrane IR v1 exact units, ports, coordinates
Field snapshot:       immutable and hash-pinned
Prompt:               immutable signed clamps
Policy:               L9 controlled allowlisted request overlay
Equilibrium state:    signed atoms + factors + tension
Factor law:           L7 exact applicability and conjunction completeness
Aggregation:          independent-source normalization + noisy-OR
Update:               synchronous full-step fixed-point iteration
Energy:               complete Root-registered objective recomputation
Acceptance:           non-increasing energy and bounded projection
Convergence:          residual + state change + objective change
Hard reasoning:       separate exact G6 lane
Soft reconciliation: separate optional G7 lane
Retrieval:            full applicable scan for mechanism validation;
                      certified frontier for scale experiments
Verification:         independent full-state, objective, path, and coverage replay
Decoding:             constrained authorized bundle only
Cycles:               reject as unsupported
```

This is the best evidenced equilibrium, not the final universal optimizer.

## 34. What is validated, selected, and planned

### 34.1 Validated

- signed fixed equilibrium on a supplied-formal acyclic 512-body field;
- exact depth-20 propagation;
- contradictions, alternatives, conjunctions, unknowns, scope, time, and
  counterfactual realities on the L7 panel;
- independent state and equilibrium agreement;
- source duplication invariance and authority interventions;
- controlled prompt-policy compilation and policy-conditioned equilibrium on
  four 64-factor realities;
- positive and negative signed depth-20 policy paths;
- policy-winner reversal without factual mutation;
- structured projected-gradient soft reconciliation in G7; and
- universal Mumbrane representation and exact projection in LTM-R2.

### 34.2 Selected architecture, requiring a combined lock

- L7 core and L9 overlay expressed directly over promoted Mumbrane IR;
- complete residual plus state-change plus objective-change convergence;
- one authorization bundle spanning equilibrium, policy, coverage, and
  decoder;
- certified frontier execution instead of full-field scans; and
- optional G7 post-equilibrium reconciliation with strict state separation.

### 34.3 Planned

- cyclic and multi-mode Root semantics;
- 64-hop and 1,000-hop mixed-family equilibrium;
- large materialized-field frontier equivalence;
- robust branching discovery;
- causal learned vector routing;
- safe arbitrary-language policy compilation;
- warm starts and incremental equilibrium;
- accelerator-scale deterministic batching; and
- production serving and isolation.

## 35. Next decisive experiment

The next experiment should not test another anonymous compressed latent vector.
It should lock the selected BEA composition directly over Mumbrane IR.

Minimum panel:

1. immutable query-independent fields with explicit operator Mumbranes;
2. depths 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, and 1,024;
3. positive and negative signed chains;
4. conjunction, contradiction, alternatives, scope, time, reality, and mixed
   operator families;
5. policy twins at every depth band;
6. decisive branches and distractor-heavy regions;
7. full-field oracle versus indexed frontier execution;
8. synchronous full-sweep versus dependency-worklist equality;
9. independent full-state and objective replay;
10. exact path certificates and answer-changing coverage bounds; and
11. one thousand isolated requests over the same pinned field.

The experiment must report separately:

```text
semantic topology correctness
frontier recall and coverage
equilibrium convergence
full-state agreement
policy agreement
path validity
accepted precision
safe coverage
runtime and memory
opened factors and cumulative reads
```

A long-chain pass cannot substitute for a branching pass. A full-field pass
cannot substitute for certified retrieval. A low objective cannot substitute
for state and path verification.

## 36. Final architecture statement

The best equilibrium currently available to LTM is not a free prompt vector
drifting through an opaque embedding space. It is a request-scoped structured
latent state over a persistent typed Mumbrane reality.

The persistent field supplies exact semantic variables, directional factors,
context, provenance, and legal constraints. The prompt supplies immutable
signed clamps. The Root supplies the closed satisfaction law, bounds,
thresholds, and authorization policy. A compiled prompt policy supplies only
allowlisted request-time weighting and decay. The L7/L9 fixed law repeatedly
computes a signed source-normalized equilibrium, while the registered energy
objective checks complete-state consistency and monotonicity. An independent
verifier—not energy and not the decoder—authorizes the final state.

Within explicit complete acyclic topology, this mechanism is the strongest
experimentally supported realization of the Mother Architecture's latent
dynamic field. It is validated through 20 factor applications and controlled
reasoning policies. It is not yet validated for cycles, unrestricted field
scale, arbitrary policy prose, branching discovery, or thousand-hop mixed
reasoning.

That boundary is deliberate: the architecture preserves the successful
structured equilibrium while leaving every unsupported capability fail-closed
and measurable.
