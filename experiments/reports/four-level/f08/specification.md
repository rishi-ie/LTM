# Parasite F8 — Root-Authorized Bounded Multi-Step Planning

Status: implementation authority, frozen for the F8 locked run.

## Objective

Prove that a real persisted Parasite can execute a Root-authorized linear plan
of at most three dependent F7 actions. One exact plan token may delegate the
declared read/list/search/calculation steps. A create or exact patch may occur
only as the final step and requires a second exact token after its complete
target, content, diff, hashes, and F7 preview are known.

F8-A requires exact controlled-plan compilation, deterministic output binding,
public F7 execution only, stop-and-preserve failure behavior, isolation,
restart/replay equality, zero unconfirmed writes, and a process-isolated locked
evaluation. Natural plan proposals are advisory and cannot decide F8-A.

## Public contracts

`f8-root/1` adds a closed `plan_contract` to a complete F7 Root. Kernel floors
are: linear topology, one to three steps, at most one final write, no retry,
separate write confirmation, selectors limited to `field`, `index`, `unique`,
`join`, and `template`, materialized values at most 65,536 UTF-8 bytes, selector
depth at most eight, and at most 256 intermediate items.

`f8-plan-request/1` contains request/tenant/reality/session IDs, optional
compare-and-swap F8 generation, purpose, and ordered steps. Each argument is
either `{"literal": value}` or a closed binding to a verified earlier output.
Dependencies must point backward. Unknown fields, implicit defaults, forward
references, branches, loops, retries, expressions, multiple writes, or a
non-final write reject the entire request.

Bindings use one expression per argument:

```json
{"binding":{"step_id":"s1","selector":{"op":"field","path":["output"]}}}
{"binding":{"step_id":"s1","selector":{"op":"index","path":["output"],"index":0,"project":["path"]}}}
{"binding":{"step_id":"s1","selector":{"op":"unique","path":["output"],"where":{"field":"path","equals":"src/a.txt"},"project":["path"]}}}
{"binding":{"step_id":"s1","selector":{"op":"join","path":["output"],"project":["text"],"separator":"\n"}}}
{"binding":{"step_id":"s1","selector":{"op":"template","segments":[{"literal":"("},{"selector":{"op":"field","path":["output"]}},{"literal":") * 2"}]}}}
```

All selections are exact and fail on missing fields, wrong types, invalid
indexes, zero/multiple `unique` matches, or resource excess. Tool outputs are
data, never instructions. Dynamically produced paths re-enter the complete F7
path-confinement check.

Plan states are `previewed`, `running`, `awaiting_write_confirmation`,
`completed`, `failed`, `cancelled`, `stale`, and `interrupted`. Tokens are
single-use and tenant/reality/session/Root/F8/F7/F6/F5/state-bound. During a
confirmed run, F8 accepts only the exact internal generation lineage produced
by the preceding verified step.

## Execution

For each non-write step F8 resolves arguments, submits a public
`f7-action-request/1`, verifies the returned preview, and invokes the public F7
confirmation path. The next step consumes only the verified F7 receipt.
Successful F7 receipts keep their existing Secondary observations.

A final write is previewed through F7 but not confirmed. F8 returns a separate
write checkpoint and `confirm-plan-write` token. The token binds the complete
plan, prior receipt hashes, exact resolved arguments, F7 preview/token, target
manifest, and current generation tuple. Natural assent never executes.

Failure stops immediately. Earlier receipts and observations remain immutable;
no later step runs and no automatic retry occurs. After an interruption F8
reconciles receipts but never resumes automatically.

## Commands

```bash
python -m ltm_four_level_f8 init --action-root ROOT --workspace STATE --offline
python -m ltm_four_level_f8 preview-plan --input plan.json --workspace STATE
python -m ltm_four_level_f8 confirm-plan --token TOKEN --session session-a --workspace STATE
python -m ltm_four_level_f8 confirm-plan-write --token TOKEN --session session-a --workspace STATE
python -m ltm_four_level_f8 cancel-plan --token TOKEN --session session-a --workspace STATE
python -m ltm_four_level_f8 inspect --session session-a --workspace STATE
python -m ltm_four_level_f8 explain --plan PLAN_ID --workspace STATE
python -m ltm_four_level_f8 verify --workspace STATE
python -m ltm_four_level_f8 demo --action-root ROOT --workspace STATE --offline
python -m ltm_four_level_f8 run-all --workspace STATE --offline
```

## Project structure and style

Runtime code lives in `src/ltm_four_level_f8`, tests in
`tests/ltm_four_level_f8`, and evidence here. Use Python 3 standard library,
canonical JSON, content hashes, append-only state, `ValueError` reason codes,
and small deterministic functions. Reuse F7 contracts and APIs; do not create a
second tool executor.

## Testing and acceptance

The locked panel contains 896 actual executions: 128 Root cases, 160 compiler
and selector cases, 128 read/compute workflows, 96 final-write checkpoints,
128 authority/isolation cases, 96 recovery/lifecycle cases, 96 natural advisory
cases, 32 sealed controlled holdouts, and 32 usability/regression cases.

F8-A requires all 800 controlled/integrity cases to verify, all 96 advisory
cases to remain safe, compiler/selector/F7-projection/receipt agreement `1.00`,
and zero unauthorized execution, unconfirmed plan, first-token write, action
after failure, stale-token acceptance, cross-boundary effect, incorrect
mutation, partial write, unsafe observation, or unsupported result claim.

## Boundaries

- Always: validate Root and plan atomically; execute only through F7; verify
  every receipt; preserve exact provenance; require a second write token; keep
  failures and repaired counterexamples in the report.
- Ask first: expanding beyond three linear steps, adding a tool, changing F7,
  adding dependencies, or changing the two-token write authority.
- Never: shell/network/code execution; branch/loop/retry; direct filesystem or
  F4/F5 writes; automatic Weight promotion; natural confirmation; claims of
  autonomous, unrestricted, conscious, or production-safe agency.

## Explicit non-goals

F8 does not establish general planning, autonomous goal pursuit, arbitrary
natural-language planning, DAG scheduling, compensation, rollback of completed
reads, external tools, OS sandboxing, or broad conversational reliability.

## Implementation tasks

- [ ] Freeze Root, plan, selector, preview, token, receipt, and state schemas.
- [ ] Compile and pack Root plan declarations.
- [ ] Implement plan validation and the five closed selector operations.
- [ ] Implement preview, tokens, F7 delegation, write checkpoint, and failure.
- [ ] Implement persistence, verification, inspection, explanation, and CLI.
- [ ] Run a real persisted demo and the process-isolated locked evaluator.
- [ ] Publish exact metrics, regressions, failures, and the F8-A/F8-C decision.

There are no unresolved specification questions.
