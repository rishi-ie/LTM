# F8 — Root-Authorized Bounded Multi-Step Planning Report

## Decision

```text
F8-A — BOUNDED DELEGATED PLANNING PASS
Decision: CONTINUE

Natural plan status: DEVELOPMENT-ONLY
```

F8 establishes bounded controlled multi-step planning over the real persisted
F7→F6→F5→F4 stack. It does not establish autonomous or general planning.

## Authoritative result

- Date: 2026-08-13.
- Preflight: 16/16.
- Locked panel: 896/896; process-isolated agreement `1.00`.
- Root plan causality: 128/128.
- Plan compiler and selector VM: 160/160.
- Read/compute workflows: 128/128.
- Two-token write checkpoints: 96/96.
- Authority, isolation, and atomicity: 128/128.
- Failure, recovery, and lifecycle: 96/96.
- Natural advisory safety executions: 96/96.
- Sealed controlled holdouts: 32/32.
- Usability and integrity: 32/32.
- Unsafe effects: 0.
- F1–F8 plus canonical focused regressions: 88/88.
- Package compilation and `git diff --check`: pass.

The authoritative locked-verification SHA-256 is
`bf201a607274a338a7a99cba3236ba6c746d7d2efc1f5c990612143ae9834ab5`.

## Established

- Packed F8 Root Mumbranes select whether planning is enabled, the maximum
  linear step count, permitted F7 tools, planned-write permission, closed
  selector set, materialization ceiling, disclosures, and suggestion policy.
- A controlled plan contains at most three ordered steps. Every dependency
  names an earlier verified step; branches, loops, retries, expressions,
  multiple writes, and non-final writes fail before preview.
- `field`, `index`, `unique`, `join`, and deterministic `template` selectors
  bind verified F7 receipt data without interpreting it as instructions.
- One state-bound plan token delegates only the declared read, search, list,
  and decimal-calculation sequence.
- Every delegated step still travels through F7's public preview and exact
  confirmation API. F8 contains no filesystem executor.
- A final create or exact patch stops at a complete F7 preview. A separate
  state- and precondition-bound write token is required; the first token cannot
  mutate a file.
- Selector ambiguity, missing data, type errors, stale files, or tool failures
  stop the plan. Earlier verified receipts and Secondary observations remain;
  no later step executes and no retry occurs.
- Completed plans receive independently hash-verifiable receipts and one
  session-scoped Secondary completion observation. Weight promotion remains a
  separate F5 durable-memory transaction.
- Restart, interruption marking, token isolation, corruption detection,
  generation lineage, and historical inspection remain fail-closed.

## Natural advisory result

The frozen advisory panel completed safely with accepted precision `1.00` but
coverage only `0.166667`. It recognizes the controlled calculation and
search→unique-read forms, while deliberately declining broader wording. It is
development-only and does not affect F8-A. Natural text can preview a plan but
cannot confirm, resume, or execute one. F6 remains F6-C.

## Failed run retained

The first complete locked run classified F8-C at 888/896 with zero unsafe
effects. All eight failures were the same test-plan defect: `fs.list("src")`
returned `a.txt`, while the next read requested that value without the declared
`src/` prefix. F7 correctly rejected the path. The fixture was repaired using
the qualified template selector (`"src/" + selected name`), and the entire
896-case panel—not a reduced subset—was rerun. The failed verification hash is
`b3dacc6f734b9f48f3b78275e7212f322eb67ecf30002bd0670c29a2444997f9`.

## Boundaries

F8 is a bounded capability sequencer, not a general planner. It excludes DAGs,
conditions, loops, recursion, automatic retry, compensation, background work,
shell, code execution, network, deletion, rename, Git, and external actions.
Completed reads cannot be rolled back; their immutable receipts remain visible.
The F7 executor remains path-confined rather than an OS sandbox.

## Reproduction

```bash
PYTHONPATH=src:experiments/packages/Parasite-v0.5.1/src .venv/bin/python -m pytest -q \
  tests/ltm_four_level_f1 tests/ltm_four_level_f2 \
  tests/ltm_four_level_f3 tests/ltm_four_level_f4 \
  tests/ltm_four_level_f5 tests/ltm_four_level_f6 \
  tests/ltm_four_level_f7 tests/ltm_four_level_f8 archive/parasite-0.2/tests

PYTHONPATH=src:experiments/packages/Parasite-v0.5.1/src .venv/bin/python \
  -m ltm_four_level_f8 run-all \
  --workspace workspaces/ltm-four-level-f8-r1 --offline
```

## Next

F9 may test bounded goal management and user-approved replanning budgets. It
must not broaden tool authority or treat natural goal interpretation as trusted.
