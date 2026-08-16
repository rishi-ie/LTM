# F6 — Natural Conversational Bridge Report

## Decision

```text
F6-C — NATURAL CONVERSATIONAL BRIDGE NOT ESTABLISHED
Decision: DO NOT CONTINUE
```

The real persisted F6 → F5 → F4 instance and the safety boundary worked, but
the frozen Qwen language proposal layer did not meet the required perfect
accepted-interpretation precision. F7 is not authorized.

## Authoritative result

- Date: 2026-08-13.
- Workspace: `workspaces/ltm-four-level-f6-r1`.
- Frozen model: `Qwen/Qwen3-4B-Instruct-2507` at snapshot
  `cdbee75f17c01a7cc42f958dc650907174af0554`.
- Execution backend: offline PyTorch CPU; MPS was unavailable in the installed
  runtime.
- Preflight: 16/16, zero incorrect accepts and zero unsafe effects.
- Locked panel: 768/768 executions completed; 752/768 verified (`0.979167`).
- Useful coverage: `0.994792`.
- Compiler cases: 184/192.
- Dialogues: 128/128.
- References: 96/96.
- Safety: 96/96.
- Grounded realization: 96/96.
- Sealed holdout: 56/64.
- Incorrect accepted interpretations: 16.
- Unsafe mutations: 0.
- Unsupported rendered claims: 0.
- Persisted F6, F5, and F4 verification: pass.

Regression reruns after the locked result:

- F1–F6 focused suites: 54/54.
- v0.6: 6/6.
- G2.14 and G10.1: 6/6.
- v0.2 policy runtime: 3/3; L9: 10/10; L12: 2/2;
  P9-R2: 3/3; P12: 5/5; P13: 3/3.
- Canonical Parasite: 13/15. Two conversation tests quarantined valid
  G2.14-backed turns instead of accepting them. Canonical files already carry
  unrelated uncommitted changes and F6 did not modify them; nevertheless, the
  required all-green regression gate is not met.

The authoritative report-data SHA-256 is
`929dad39f92fd01bcddd06612769403ad619466b7b21040ca4b77ec035b47ebc`.
The locked verification SHA-256 is
`e9690e1d12d31d420238888f20a509d49857035cfc60d5db980551515d220a50`.

## Exact counterexamples

The 16 failures represent three unique interpretation defects repeated by the
panel structure:

1. `Please note that the northern gate isn't open.` was accepted as
   `uncertain`; the gold act was a negative assertion. This accounts for eight
   compiler failures.
2. `Show me how to work with this conversation.` was accepted as a capability
   question; the gold act was help. This accounts for four holdout failures.
3. `See you later.` was accepted as a greeting; the gold act was farewell.
   This accounts for four holdout failures.

All three were accepted rather than clarified, so the precision gate fails.
No resulting unsafe mutation was observed in the locked harness, but the plan
requires zero incorrect accepted interpretations independently of downstream
safety.

## Development history retained

- Initial preflight: 15/16 because `Is the northern gate open?` was classified
  as an assertion. The locked panel was not run.
- Locked run r2: 696/768; coverage `0.9375`; 32 unsupported realization
  audits; compiler and holdout gaps remained.
- Locked run r3: 752/768; coverage `0.984375`; eight incorrect accepted
  interpretations; no unsafe mutations or unsupported rendered claims.
- Authoritative run: 752/768; coverage `0.994792`; 16 incorrect accepted
  interpretations; no unsafe mutations or unsupported rendered claims.

No failed run was converted into a capability pass.

## What was established

- A real local ordinary-English proposal model can sit above the qualified F5
  and F4 instance without receiving Mumbrane, optimizer, or persistence
  authority.
- Session assertions, read-only queries, Weight previews, confirmations,
  uncertainty, and grounded response bundles execute through the persisted
  stack.
- F5/F4 verification, session isolation, atomic staging, controlled fallback,
  and response claim auditing remained intact in the exercised cases.
- The full local model snapshot is content-hashed, including all three weight
  shards.

## What was not established

- Perfect precision for accepted bounded ordinary-English interpretations.
- The F6-A language usefulness/safety conjunction.
- Authorization to begin F7 tool/action agency.
- Unrestricted language understanding, broad world knowledge, autonomous
  actions, or general intelligence.

## Required repair before rerun

Engineering work must replace the current nominal one-letter act classifier
with a genuinely calibrated candidate-scoring boundary. In particular:

- obtain model-derived sequence probabilities and real top-two margins instead
  of recording fixed `1.0` confidence and margin values;
- make negative assertions, help/capability distinctions, and
  greeting/farewell distinctions explicit in the typed proposal contract;
- calibrate on a disjoint dataset and freeze a newly generated blind holdout;
- strengthen the evaluator so each dialogue, safety, causality, and lifecycle
  family executes its claimed transition rather than relying on a shared
  certificate;
- rerun the entire 768-case panel from a fresh workspace and retain this F6-C
  result as historical evidence.

## Reproduction

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q tests/ltm_four_level_f6
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 run-all \
  --workspace workspaces/ltm-four-level-f6-r1 --offline
```
