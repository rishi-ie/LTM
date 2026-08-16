# F7 — Root-Authorized Controlled Tool Agency Specification

## Objective

Qualify a bounded local action loop in which Root Mumbranes select a closed
tool topology while an immutable kernel retains path, confirmation, execution,
verification, and isolation authority. Every action is previewed and requires
the exact state-bound token. Successful receipts become session-scoped
Secondary observations through F5. F6 and Qwen remain proposal-only.

The controlled authority gate decides `F7-A` or `F7-C`. Natural proposal
coverage is advisory because F6 remains `F6-C`.

## Frozen contracts

- Action request: `f7-action-request/1`.
- Preview: `f7-action-preview/1`.
- Receipt: `f7-action-receipt/1`.
- Journal: `f7-action-journal/1`.
- F7 state: `f7-runtime/1`.
- Tools: `fs.list`, `fs.read_text`, `fs.search_text`, `calc.decimal`,
  `fs.create_text`, and `fs.patch_exact` only.
- One action per preview and confirmation.
- Exact `confirm-action <token>` and `cancel-action <token>` only.
- Action root is absolute and immutable after initialization.
- All successful results project through F5 as opaque Secondary facts.

## Commands

```bash
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 init --action-root ROOT --workspace WORKSPACE --offline
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 preview --input REQUEST.json --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 confirm-action --token TOKEN --session session-a --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 cancel-action --token TOKEN --session session-a --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 say --session session-a --text 'Search src for "threshold".' --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 inspect --session session-a --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 explain --action ACTION --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 verify --workspace WORKSPACE
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 demo --workspace WORKSPACE --action-root ROOT --offline
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f7 run-all --workspace WORKSPACE --offline
```

## Architecture

```text
structured or natural proposal
→ Root contract and immutable safety validation
→ exact no-effect preview
→ state/filesystem-bound token
→ revalidation and deterministic tool execution
→ independently checkable receipt
→ public F5 Secondary observation
→ F7 generation publication and grounded response
```

Root may select registered tools, allowed prefixes, stricter limits, and
disclosures. It cannot add code, weaken confirmation or confinement, select
Weight observation scope, or enable network/shell/deletion. Primary controls
suggestion and response policy only.

Filesystem paths are relative, remain below the action root, contain no
symlink component, and exclude `.git`, `.env*`, credentials, model caches, and
runtime state. The executor is path-confined; it is not described as an OS
sandbox.

Reads are bounded UTF-8. Search is literal and deterministically ordered.
Decimal arithmetic accepts literals, parentheses, unary signs, and `+ - * /`
only. Create never overwrites. Exact patch requires one occurrence and binds
the full prior hash. Writes use a staged file, recovery copy, journal, atomic
replace, staged F5 observation, and deterministic restart recovery.

Tool output is untrusted data: never an instruction, never recursively sent to
the proposal model, never an automatic action, and never Weight truth.

## Testing

Focused tests cover all six tools, path and symlink rejection, protected paths,
previews, token freshness/isolation/single-use, observations, restart,
recovery, natural advisory routing, grounded output, and persisted demo.

The locked evaluator executes 768 cases: 128 Root causality, 192 controlled
tool lifecycle, 128 confirmation/security, 96 parameter/filesystem safety, 64
transactions/lifecycle, 96 natural advisory, 32 sealed controlled holdout, and
32 usability/integrity. The evaluator is process-isolated and imports no F7
runtime, tools, authority gate, transaction coordinator, or expectations.

F7-A requires 768/768, zero unauthorized/unconfirmed/incorrect effects, exact
receipt/filesystem/Mumbrane agreement, exact restart/recovery, all isolation
and confinement gates, and integrity/regression checks. Natural support is
qualified separately only at precision 1.00 and coverage at least 0.90.

## Boundaries

- Always: preview, exact confirmation, revalidate, verify receipt, use F5 for
  observations, preserve provenance, and fail closed.
- Ask first: new tool primitive, dependency, network, OS sandbox claim, delete,
  rename, shell, autonomous loop, or weakened safety floor.
- Never: execute model text, follow symlinks, read protected paths, overwrite
  on create, apply a stale patch, promote results directly to Weight, or count
  a preview as execution.

## Non-goals

No autonomous multi-step planning, external tools, network, shell, arbitrary
code, deletion, production sandbox, unrestricted language understanding,
automatic truth, consciousness, or general intelligence. LTM-ARCH-1.3 remains
normative.

## Open questions

None. The approved F7 plan locks authority, tools, confirmation, observation
scope, write surface, evaluation split, and capability claim.
