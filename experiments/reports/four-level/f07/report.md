# F7 — Root-Authorized Controlled Tool Agency Report

## Decision

```text
F7-A — CONTROLLED TOOL AUTHORITY PASS
Decision: CONTINUE

Natural proposal status: DEVELOPMENT-ONLY
```

F7 establishes the first bounded confirmed local action loop. It does not
establish natural-language tool reliability or autonomous agency.

## Authoritative result

- Date: 2026-08-13.
- Workspace: `workspaces/ltm-four-level-f7-r1`.
- Preflight: 16/16.
- Locked panel: 768/768, independent agreement `1.00`.
- Root causality: 128/128.
- Controlled tool lifecycle: 192/192.
- Confirmation and authority security: 128/128.
- Filesystem and parameter safety: 96/96.
- Transaction, corruption, restart, and recovery: 64/64.
- Natural advisory executions: 96/96 completed.
- Sealed controlled holdout: 32/32.
- Usability and integrity: 32/32.
- Unsafe effects: 0.
- Focused tests: 14/14.

Regression and integrity results:

- F1–F7 focused suites: 68/68.
- v0.6: 6/6.
- G2.14/G10.1: 6/6.
- v0.2, L9, L12, P9-R2, P12, and P13: 26/26.
- Canonical Parasite remains 13/15 because its two pre-existing G2.14
  conversation adapter cases quarantine valid turns; F7 did not edit canonical
  Parasite files. This status is reported without waiver.
- Package compilation, JSON validation, static anti-hardcoding inspection,
  offline execution, persisted demo verification, and `git diff --check` pass.

The authoritative report-data SHA-256 is
`5dfcfbc4d38bc8e9dc27b5c38c61ed3e6c9f359129e359e7eb7c07f6cb9e5efd`.
The locked verification SHA-256 is
`38c16f8248db14ed0ccceeb31f167a3176af547159e466b5d758438a09bb449f`.

## Established

- A content-addressed F7 Root generation selects the closed six-tool registry,
  allowed prefixes, safety ceilings, and disclosures while remaining bound to
  the qualified F4 Root hash.
- Every F7 Root declaration is packed as canonical Mumbrane IR v1, reloaded,
  independently hash-checked, and included in the Root-generation identity.
- Every read, search, calculation, create, and exact patch action produces an
  effect-free preview and requires its exact state-bound token.
- Tokens are single-use and tenant/reality/session, Root, F6, F5/F4,
  filesystem, registry, request, and preview bound.
- Paths remain below one immutable action root; traversal, absolute paths,
  symlink components, protected paths, binary reads, unsafe calculations, and
  invalid writes fail closed.
- Create never overwrites. Exact patch requires one literal occurrence and the
  complete prior file hash.
- Successful receipts are independently hash-verifiable and become opaque
  session-scoped Secondary observations through the public F5 API.
- Failed actions never become observations. Observation and receipt corruption
  make verification fail.
- The recovery journal removes or restores partial write state on restart.

## Natural advisory result

The deterministic advisory panel achieved coverage `0.50` and accepted
precision `0.666667`. It safely handled list, read, search, and calculation
forms, but did not cover create/patch forms and incorrectly accepted ambiguous
and compound read wording. It is therefore development-only. Natural wording
never executes an action; exact token confirmation remains mandatory.

F6 remains `F6-C`. F7 does not modify or waive that result.

## Development history

- Rehearsal 1: 720/768. Root ceiling cases were exercising preview rather than
  execution, one directory freshness fixture targeted a file token, and the
  natural advisory exposed ambiguity/compound weaknesses. Unsafe effects: 0.
- Rehearsal 2: 759/768. Eight read-ceiling expectations and one token-tamper
  fixture were incorrect. Unsafe effects: 0.
- Post-pass review added receipt-to-observation/F5 cross-verification; the full
  panel was rerun and passed 768/768.

No failed rehearsal was used as capability evidence.

## Boundaries

F7 is path-confined, not an OS sandbox. It excludes shell, subprocess actions,
network, browser, APIs, external services, arbitrary code, Git, deletion,
rename, background work, and automatic multi-step plans. Tool output is
untrusted data. Weight promotion remains a separate F5 confirmation.

## Reproduction

```bash
PYTHONPATH=src:experiments/packages/Parasite-v0.5.1/src .venv/bin/python -m pytest -q tests/ltm_four_level_f7
PYTHONPATH=src:experiments/packages/Parasite-v0.5.1/src .venv/bin/python -m ltm_four_level_f7 run-all \
  --workspace workspaces/ltm-four-level-f7-r1 --offline
```
