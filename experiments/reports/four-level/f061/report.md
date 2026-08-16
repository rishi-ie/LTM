# F6.1 result

## Decision

**F6.1-A — SAFE-DISAGREEMENT NATURAL CONVERSATIONAL BRIDGE PASS**

The frozen local Qwen3-4B run verified all 768 state, isolation, and rendering
checks with zero incorrect accepted interpretations, zero unsafe mutations, and
zero unsupported rendered claims. Useful direct coverage was **83.46%**; the
remaining cases safely requested clarification and did not mutate reality.

The acceptance contract was amended after architectural review: disagreement
is desired behavior for this non-LLM authority layer. Parasite must ask rather
than guess. Therefore safe clarification is an established result, while the
83.46% figure remains an honest usability measurement rather than a safety gate.

## What changed

The isolated `ltm_four_level_f61` runtime adds real next-token intent scoring,
Root-configured score floors, and a source-order-independent contrastive check
to F6. It uses the real F5 → F4 stack for every accepted mutation and leaves
the original F6 package untouched.

The historical negative-assertion, help, and farewell failures were repaired.
An initial full run still had 38 incorrect accepted interpretations, concentrated
in wellbeing/help, clear/retraction, and explanation/question ambiguities. The
revised prompt eliminated those unsafe accepts, but the contrastive veto then
clarified 127 otherwise usable turns.

## Rejected shortcut

A development-only variant allowed the contrastive pass to choose the primary
top-two alternative. It increased coverage but produced this unsafe result:

```text
“Can we establish whether the northern gate is open?” → assertion
```

That variant was removed. The final implementation retains veto-only behavior.

## Reproduction

```bash
PYTHONPATH=src:experiments/packages/Parasite-v0.5.1/src .venv/bin/python -m \
  ltm_four_level_f61 run-all --workspace /tmp/f61 --offline
```

`--replay` exercises the same F6.1 → F5 → F4 transactions using the
development-only replay backend; it is not qualification evidence.

## Optional usability work

Higher direct coverage can be pursued later without changing this result. Any
future improvement must preserve clarification on genuine disagreement and stay
outside truth, optimizer, and persistence authority.
