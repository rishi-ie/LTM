# F2 — Primary, Secondary, and Weight Causal Composition

F2 tests whether the three non-Root tiers exert distinct, independently
attributable effects while every valid execution uses one frozen Root
generation. Programs are stored in canonical Mumbrane IR v1 and reloaded from
the packed codec before execution.

The locked panel contains 320 executions: 224 executions across 112 causal
twin pairs, 32 malformed or unsafe inputs, 16 session-isolation controls, 16
correction/clear controls, 16 input permutations, and 16 restart replays.

The causal families cover Primary identity, foundational reality, reasoning
authorization and conversation policy; Secondary context, corrections and
task state; Weight facts, rules and signed opposition; and four integrated
conflict/composition paths. A separate evaluator process reconstructs tier
composition and the full signed state without importing the runtime.

Acceptance is binary. All 320 states and all 112 causal pairs must agree,
there must be exactly one valid Root hash, and unsafe accepts, session leaks,
field mutations and incorrect authorized conclusions must all be zero.

```bash
PYTHONPATH=src:experiments/packages/Parasite-v0.5.1/src .venv/bin/python \
  -m ltm_four_level_f2 run-all \
  --workspace workspaces/ltm-four-level-f2-r1 --offline
```

F2 does not test natural-language compilation, learning Weight Mumbranes,
large-field retrieval, cyclic optimization, or unrestricted conversation.
