# F3 — Root-Driven Bootstrap Compiler

F3 tests whether a closed Root template can bootstrap Root Mumbranes, an
executable compiler contract, and an optimizer profile which then compile the
same generic Primary source into Root-dependent executable topology.

The immutable kernel owns only Mumbrane IR v1, integrity/isolation, atomic
generation lifecycle, and an allowlisted primitive bank. It contains no Root
defaults and no mapping from Primary kinds to operators, roles, coordinates,
or optimizer policy.

The locked panel has 256 executions: 128 executions in 64 Root-only causal
pairs, 48 invalid Root cases, 32 invalid Primary cases, 16 determinism cases,
16 activation/restart/rollback cases, and 16 hidden-default/isolation cases.
An evaluator process that does not import the F3 compiler or runtime
independently reconstructs the expected projection and complete signed state.

Passing requires exact compiler projection, runtime state, causality,
determinism, restart, and rollback agreement; no invalid activation, partial
commit, hidden default, cross-boundary influence, mutation, or incorrect
authorized conclusion is permitted.

```bash
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f3 run-all \
  --workspace workspaces/ltm-four-level-f3-r1 --offline
```

F3 qualifies structured Primary compilation only. It does not qualify
Secondary or Weight compilation, arbitrary formulas, natural language,
learned operators, cyclic optimization, or dynamic world construction.
