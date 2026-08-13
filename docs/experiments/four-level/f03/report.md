# F3 — Root-Driven Bootstrap Compiler Report

## Decision

**F3-A — ROOT-DRIVEN BOOTSTRAP PASS**  
**Decision: CONTINUE**

Packed Root Mumbranes successfully reconstructed a closed compiler contract and
optimizer profile. The same generic Primary source was then compiled into
Root-dependent Primary topology and produced the Root-specified field behavior
without compiler or optimizer code changes.

## Locked evidence

| Measure | Result | Gate |
| --- | ---: | ---: |
| Locked executions | 256/256 | 256/256 |
| Independent full-state agreement | `1.00` | `1.00` |
| Compiler-output exactness | `1.00` | `1.00` |
| Root-only causal pairs | 64/64 | 64/64 |
| Root-only causal accuracy | `1.00` | `1.00` |
| Invalid or hidden-default accepts | 0 | 0 |
| Incorrect authorized conclusions | 0 | 0 |

The locked panel contained 128 causal executions, 48 invalid Root cases, 32
invalid Primary cases, 16 determinism controls, 16 generation/restart/rollback
controls, and 16 hidden-default/isolation controls.

The causal interventions covered operator projection, port-role projection,
required coordinate schemas, source-field projection, default polarity,
Primary authority, decision thresholds, and propagation limits. Within every
pair, the generic Primary source and query remained semantically identical;
only the targeted Root declaration changed.

## Established boundary

F3 establishes this bounded bootstrap path:

```text
immutable closed kernel
→ packed Root Mumbranes
→ Root-derived BootstrapProfile
→ generic Primary compiler
→ packed Primary Mumbranes
→ Root-selected signed execution
```

The kernel contains the allowlisted primitive semantics but no mapping from
Primary `reasoning_policy` to an operator, role layout, coordinate schema, or
optimizer policy. Those mappings came from the active Root generation.

Root changes created new immutable Root/Primary generation pairs. Restart
reproduced the active pair, and rollback reproduced the original program and
complete state exactly. Missing declarations, arbitrary instructions,
executable modules, invalid ports, invalid Primary structures, mismatched
generations, and tenant/reality crossings all failed closed.

F3 does not establish arbitrary Root formulas, natural-language compilation,
Secondary or Weight compilation, learned operators, cyclic optimization, or
dynamic world-model construction. The next authorized experiment is **F4:
structured dynamic reality/world-model construction using the qualified
bootstrap compiler**.

## Reproduction

```bash
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f3 run-all \
  --workspace workspaces/ltm-four-level-f3-r1 --offline
```

- Configuration SHA-256: `1f8c3c3566e3c30230b8220d266ceb4a52616e2d6a9bd6a5cd0b8a75017f1c90`
- Report-data SHA-256: `589106333e0859b7f876d1878995a6a61305b02f91d9836e62898304f2c20c0b`
