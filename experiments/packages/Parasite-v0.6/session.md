# Parasite v0.6 — Session Contract

## Objective

Build and test an isolated, local, persistent four-tier Parasite instance.
Compiled Root Mumbranes must causally configure the closed topology and signed
optimizer. Primary Mumbranes define identity and base behaviour, Secondary
Mumbranes hold scoped conversational context, and Weight Mumbranes provide
reusable knowledge.

## Definition of done

- A standard-library `parasite_v06` CLI can initialise, compile, ask, inspect,
  explain, clear a session, activate a historical Root generation, verify, and
  run a deterministic demo.
- Root configuration is data, versioned, replayable, and cannot weaken the
  immutable integrity kernel.
- The test suite proves root causality, tier composition, persistence,
  isolation, conflict disclosure, abstention, and replay.
- The final test results, failures, capability statement, and remaining
  engineering/research work are recorded below before handoff.

## Locked decisions

- Tiers are `root`, `primary`, `secondary`, and `weight`.
- Root language is a closed opcode vocabulary; it cannot execute code or add
  factual claims.
- Root changes create a content-addressed generation; activation is atomic and
  historical generations remain available for replay.
- Conflicts are preserved as signed evidence, resolved with tier weights, and
  disclosed when configured.
- The compiler accepts only a structured `MumbraneDocument`; it does not claim
  natural-language semantic inference.
- The immutable kernel always owns schema validation, hashing, provenance,
  isolation, atomic persistence, verification, and fail-closed handling.

## Evidence reused

- Canonical Parasite: persistent fields, session overlays, provenance,
  isolation, abstention, deterministic decoding, and replay.
- L9: bounded policy-controlled signed equilibrium and independent full-state
  replay.
- P12/P13: source storage and topology discovery are distinct; arbitrary
  language-to-executable-topology remains unresolved.

## v0.6 results

Completed 2026-08-12:

- `PYTHONPATH=experiments/packages/Parasite-v0.6/src .venv/bin/python -m pytest -q experiments/packages/Parasite-v0.6/tests` — **6 passed**.
- Root causality was observed for source multiplier, tier weights, active
  operator selection, conjunction mode, path decay and alternative margin.
  Each changed the verified result from only a new Root generation.
- Root safety rejects an unknown `disable_verification` opcode. The kernel
  keeps verification and tenant/reality isolation outside Root authority.
- Primary identity persists across restart; Weight facts are reusable;
  Secondary facts are session-isolated, correctable and clearable.
- Conflicting Primary/Weight claims remain represented and return either a
  selected signed candidate or alternatives with tension, based on Root policy.
- Root generations are content-addressed, independently revalidated and
  rollback-able. Every accepted v0.6 query was independently replayed.

Regression matrix completed without regressions:

| Suite | Result |
| --- | --- |
| Canonical Parasite | 15 passed |
| Parasite v0.2 | 3 passed |
| L9 policy equilibrium | 10 passed |
| L12 bridge | 2 passed |
| P9-R2 signed recovery | 3 passed |
| P12 field diagnostic | 5 passed |
| P13 topology boundary | 3 passed |

## Canonical four-tier experiment F1

Completed 2026-08-12 with classification **F1-A — ROOT FIELD CAUSALITY
PASS**.

- 192/192 locked executions independently replayed with exact full-state
  agreement.
- 56/56 Root-only causal twin pairs changed the intended field result while
  non-Root Mumbranes and the query remained invariant.
- Active operators, conjunction, source multiplier, path decay, alternative
  margin, candidate threshold, and maximum sweeps were recovered solely from
  packed Root Mumbranes.
- Unsafe or incomplete Root profiles produced zero accepts, and the locked
  panel produced zero incorrect authorized conclusions.
- The canonical field remained unchanged by queries; permutation and restart
  controls were exact.

This closes the first untested mechanism: Root Mumbranes can influence the
actual packed signed field as intended.

## Canonical four-tier experiment F2

Completed 2026-08-12 with classification **F2-A — FOUR-TIER COMPOSITION
PASS** and decision **CONTINUE**.

- 320/320 locked executions independently agreed on the complete state.
- 112/112 causal twin pairs isolated the specified Primary, Secondary, Weight,
  or integrated effect.
- Every valid execution used the same frozen Root hash.
- Session leakage, unsafe tier accepts, query-induced field mutation, and
  incorrect authorized conclusions were all zero.
- Primary identity, foundational claims, reasoning authorization, and response
  mode were causal; Secondary context, correction, clearing, and task state
  remained session-scoped; Weight facts and rules persisted across sessions
  and reloads.

This closes the bounded four-tier composition question.

## Canonical bootstrap experiment F3

Completed 2026-08-12 with classification **F3-A — ROOT-DRIVEN BOOTSTRAP
PASS** and decision **CONTINUE**.

- 256/256 locked executions independently agreed on compiler projection and
  complete runtime state.
- 64/64 Root-only causal pairs produced the specified topology or optimizer
  change from an identical generic Primary source.
- Packed Root Mumbranes reconstructed the compiler contract; the kernel kept
  only an allowlisted primitive VM and integrity boundary.
- Missing Root declarations, hidden defaults, arbitrary formulas/modules,
  invalid Primary inputs, mismatched generations, and isolation attacks
  produced zero accepts.
- Root switching created new Primary generations; restart and rollback were
  exact.

This closes the structured Root-to-Primary bootstrap link. The next authorized
boundary is F4: structured dynamic reality/world-model construction using the
qualified bootstrap compiler.

## Canonical dynamic-reality experiment F4

Completed 2026-08-12 with classification **F4-A — DYNAMIC REALITY
CONSTRUCTION PASS** and decision **CONTINUE**.

- 384/384 locked executions independently agreed on compiler projection and
  complete signed runtime state.
- 80/80 Root-only causal pairs changed the declared Weight/Secondary topology
  or optimizer behavior with identical structured sources and queries.
- 64/64 immutable revision workflows verified ingestion, patch, correction,
  retraction, replacement, session clearing, restart and rollback.
- 32/32 opaque-world holdouts passed; invalid accepts, isolation leaks, stale
  influence, query mutations and incorrect authorized conclusions were zero.

This closes the structured Root-to-Primary/Weight/Secondary bootstrap chain.
The next authorized boundary is F5: a controlled conversational/data adapter
and integrated local Parasite bootstrap.

## Canonical conversational-bootstrap experiment F5

Completed 2026-08-12 with classification **F5-A — CONTROLLED CONVERSATIONAL
BOOTSTRAP PASS** and decision **CONTINUE**.

- 512/512 locked executions independently verified.
- Controlled-language parsing, source spans, tier routing, atom identity, F4
  document projection, packed Mumbranes and dialogue state were exact.
- 96/96 full dialogue workflows, 64/64 confirmation controls, 48/48 grounded
  realizations and 16/16 opaque holdouts passed.
- Preview, clarification, quarantine and query semantic mutations were zero.
  Unconfirmed Weight writes, isolation leaks, unsupported rendered claims and
  incorrect authorized conclusions were zero.

This establishes the first locally runnable controlled conversational Parasite
over the Root-driven four-tier runtime. F6 may broaden language coverage as an
untrusted proposal layer without weakening F5.

### Failed tests and counterexamples

The first F4 locked orchestration run reached 384/384 execution/compiler
agreement but only 72/80 causal attribution because the evaluator omitted the
Root `dimensions` section from the coordinate-family allowed change set. The
packed topology was correct. The evaluator was repaired and the complete panel
rerun from empty workspaces, reaching 80/80. No capability result was waived.

The negative cases deliberately
tested and rejected were invalid tiers, unknown Root opcodes, unsupported
operators, cross-tenant/reality requests, unknown targets and cleared or
corrected Secondary state. These are bounded deterministic checks, not a
natural-language safety evaluation.

F5 development retained three counterexamples. Curly quotation marks inside an
opaque label initially confused realization-slot auditing; escaping was
tightened. The first locked orchestration run reached 504/512 because the
evaluator expected the family label `clarification` instead of the runtime
contract value `clarification_required`; the complete panel passed after the
harness repair. A post-gate review found that valid continuation selection only
acknowledged the chosen occurrence; it now executes the exact selected
Secondary mutation or Weight preview and has a focused regression. The full
512-case panel was rerun after that repair.

## Non-goals and backlog

### Engineering gaps

- Canonical Mumbrane IR v1/FieldIR v2 integration and indexed retrieval.
- Richer typed ports, validity windows, migration tooling, concurrency, and a
  broadened but still fail-closed conversational proposal adapter.
- Expand Root opcode schemas from the v0.6 symbolic-only profile to frozen
  versioned numeric topology dimensions with compatibility validation.
- Promote the F2 Primary policy and Secondary correction encodings from an
  experiment-local codebook into the canonical product compiler.
- Add independently versioned decoder claim auditing and generation signatures.

### Research gaps

- Reliable natural-language-to-topology compilation.
- Automatic executable-factor extraction from arbitrary sources.
- Learned/dynamically invented operators or arbitrary Root formulas.
- Cyclic and large-scale optimisation; evidence-complete retrieval over large
  Weight fields; broad Weight-Mumbrane corpora; unrestricted fluent chat.

## Capability statement

v0.6 proves a local structured vertical slice in which versioned Root
Mumbranes causally configure a bounded signed optimizer, while Primary,
Secondary and Weight Mumbranes remain separately persistent, inspectable and
authority-weighted. It proves no raw-language understanding, autonomous
goal-seeking, unrestricted conversational ability, consciousness, or general
world-model construction.

## F6 natural conversational bridge result

Completed 2026-08-13 with classification **F6-C — NATURAL CONVERSATIONAL
BRIDGE NOT ESTABLISHED** and decision **DO NOT CONTINUE**.

- The real persisted F6→F5→F4 instance verified, and the frozen local
  Qwen3-4B model ran offline on CPU.
- The 16-case preflight passed completely.
- The 768-case locked panel completed with 752 verified cases and useful
  coverage `0.994792`.
- Safety outcomes remained zero for unsafe mutations and unsupported rendered
  claims.
- Sixteen interpretations were incorrectly accepted: a contracted negative
  assertion was treated as uncertain, a help request as capability
  introspection, and a farewell as a greeting (repeated across panel variants).

The F6-A conjunction is therefore not established and F7 tool/action agency is
not authorized. Repair requires real sequence-score confidence and margin,
disjoint calibration, a newly frozen blind holdout, and stronger per-case
dialogue/evaluator transitions before the complete panel is rerun.

Post-run regressions were green for F1–F6 (54/54), v0.6 (6/6), G2.14/G10.1
(6/6), and the seven established suites (26/26). Canonical Parasite was 13/15:
two G2.14 conversation adapter tests quarantined valid inputs. Those canonical
files contained pre-existing unrelated changes and were not edited by F6, but
the all-green acceptance condition is still not satisfied.

## F7 controlled tool authority result

Completed 2026-08-13 with classification **F7-A — CONTROLLED TOOL AUTHORITY
PASS** and decision **CONTINUE**.

- 768/768 locked executions independently verified with zero unsafe effects.
- Root extension Mumbranes selected a closed six-tool topology and strict
  resource/path policy while remaining bound to the active F4 Root generation.
- Those declarations were packed and independently reloaded through canonical
  Mumbrane IR v1; corruption fails F7 verification.
- Every action required an effect-free preview and an exact state-bound token.
- Read, literal search, decimal calculation, new-file creation, and exact
  hash-bound patching remained under one immutable action root.
- Successful receipts became session-scoped Secondary observations through
  F5. Failed actions produced no observation or Weight authority.
- Restart, recovery, token isolation, path traversal, symlink, protected-path,
  corruption, and stale-precondition controls passed.

Natural tool proposals remain **development-only**: coverage was 0.50 and
accepted precision was 0.6667. F6 remains F6-C. F7 establishes only exact
controlled single-action authority and authorizes F8 research into bounded
multi-step planning under the same confirmation boundary.

Post-F7 regressions passed for F1–F7 (68/68), v0.6 (6/6), G2.14/G10.1
(6/6), and the established suites (26/26). Canonical Parasite retained its
pre-existing 13/15 conversation-adapter result and was not modified by F7.

## F8 bounded delegated planning result

Completed 2026-08-13 with classification **F8-A — BOUNDED DELEGATED
PLANNING PASS** and decision **CONTINUE**.

- 896/896 locked executions independently verified with zero unsafe effects.
- Root Mumbranes select a closed linear plan topology of at most three steps,
  its permitted F7 tools, selector vocabulary, limits, and disclosure policy.
- Verified outputs bind later arguments only through `field`, `index`,
  `unique`, `join`, and literal `template` operations.
- One exact plan token delegates declared read/search/list/calculation steps.
  A final create or patch requires a second exact state-bound confirmation.
- Failures stop immediately, preserve earlier receipts and Secondary
  observations, and execute no later step.
- The first full run was retained as F8-C at 888/896: its list→read fixture
  omitted `src/`; the runtime correctly rejected it. The repaired complete
  rerun passed 896/896.
- Natural plan proposals remain **development-only** at coverage `0.166667`
  and accepted precision `1.00`. F6 remains F6-C.
- Focused F1–F8 and canonical Parasite regressions passed 88/88.

F8 establishes bounded, explicitly confirmed capability sequencing—not
autonomous goal pursuit, general planning, unrestricted language, or broader
tool authority. F9 may test user-budgeted goal management and replanning as a
new authority boundary.

## F9 full-stack integration result

Completed 2026-08-13 with classification **F9-A — INTEGRATED LOCAL PARASITE
PASS** and decision **SESSION OBJECTIVE COMPLETE**.

- One persisted F9 instance composes F8 → F7 → F6.1 → F5 → F4 through a
  single CLI and whole-stack generation lineage.
- The locked integration panel completed **768/768** verified executions with
  zero unsafe effects; the 16-case preflight passed.
- F6.1 is the active natural bridge. Its verifier disagreement is intentionally
  a clarification without a semantic mutation, not an LLM-style guess.
- Primary identity, Weight reality, session Secondary context, controlled
  conversational changes, verified tool observations, and bounded plan
  completion all coexist in the same real persisted workspace.
- F9 snapshots bind the nested F8/F7/F6.1/F5/F4 generations. Historical
  activation is fail-closed when the current external or nested state differs;
  it never silently reverts filesystem effects.

The completed session establishes a local bounded Root-driven Parasite
instance. It still does not establish unrestricted language understanding,
automatic truth, broad knowledge retrieval, arbitrary topology invention,
unbounded planning, external agency, consciousness, or general intelligence.

## Canonical product promotion

The completed F1–F9 evidence is being promoted into Parasite 0.2.0 under the
new normative LTM-ARCH-1.4 lock. The experiments remain immutable evidence;
the canonical runtime is a separate implementation path with explicit
`local-conversation` and `local-agent` capability profiles. Legacy v0.1 state
is exported and imported explicitly, with unrepresentable data quarantined
rather than silently reinterpreted.
