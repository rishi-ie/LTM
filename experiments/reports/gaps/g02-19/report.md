# G2.19 — Attention-Causal Robust Paragraph Compiler Report

**Status:** FAILED / `G2.19-F — ATTENTION NOT CAUSAL`
**Source workspace:** `experiments/packages/Parasite-G2-19/var/g2-19-r1`
**Source report SHA-256:** `f2c2bc920f44691e709457bc8c41c1f199e716b05aad7e0df52cbdfb2e6da453`
**Source verification SHA-256:** `ca5a6a911bcb3e1f7565d5fce25cce4337d02aa0cd7952e8318354cae14ed5ee`

## What executed

The isolated package executed 800 short rows through one MiniLM forward per
paragraph, deterministic proposal writers and the existing Parasite atomic
field store. It produced persistent generations, reloaded the canonical
G1/Mumbrane/FieldIR representation and scored predictions in a separate
evaluator subprocess.

The stored development metrics were:

| Metric | Recorded result |
|---|---:|
| Rows | 800 |
| Source fidelity | 1.00 |
| Typed-record precision | 1.00 |
| Explicit-record coverage | 1.00 |
| Graph exactness | 1.00 |
| Incorrect accepted transactions | 0 |
| Encoder forwards per paragraph | 1 |
| Restart/readback equality | 1.00 |
| Cross-region influence | 0 |
| Partial commits | 0 |

These values are development diagnostics, not qualifying compiler accuracy.

## Causal result

The measured hidden-state shuffle control covered eight rows. Shuffling the
token-state order changed transaction traces and hashes but changed **zero**
semantic record or relation selections:

```text
hidden-state-shuffle semantic difference rate: 0.00
```

The semantic labels were still selected by deterministic lexical rules. The
attention state therefore remained decorative rather than causally responsible
for text interpretation. This is the first failed boundary and gives the
mechanical classification `G2.19-F`.

## Deviations from the planned harness

- The 800 rows were generated from a small repeated local template set; the
  planned 400 pinned natural plus 400 blind-authored challenge was not built.
- Gold was produced by a deterministic parser rather than two independent
  annotators and an adjudicator.
- No actual head training or upper-layer fine-tuning occurred. The training
  stage wrote a manifest only.
- Tracks A–C were labels around the same development output rather than full
  independently executed causal tracks.
- Head-removal ablations were not separately measured.
- The run contained no qualifying direct-relation panel; the stored relation
  precision value is therefore not an interpretable performance estimate.
- Runtime/evaluator process separation existed, but a capability audit hook
  denying evaluator-gold paths was not implemented.

## Authorized conclusion

G2.19 does not authorize upgrading Parasite's compiler. It demonstrates that
the isolated persistence path still works when attention traces are attached,
while falsifying the claim that this implementation's attention state controls
semantic compilation. G2.18 remains development-only, G2.14 remains the
validated supplied-span gate, and robust raw-text compilation remains open.

The result does not support unrestricted language understanding, long-document
compilation, multilingual input, factual truth, general reference resolution,
or a completed compiler.
