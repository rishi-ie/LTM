# G2.22 — Frozen 4B Simple-Element Mumbrane Compiler

G2.22 is active, unregistered work. It wires a frozen 4-bit
`Qwen/Qwen3-4B-Instruct-2507` model through record, context, and direct-
relation extraction stages before deterministic Mumbrane verification.

The local model pin and source-only smoke path are implemented. The required
independently authored and adjudicated 2,000-paragraph panel is absent, so no
locked evaluation, `G2.22-A` classification, compiler adoption, or architecture
claim exists.

```bash
PYTHONPATH=Parasite-G2-22/src:Parasite/src:src \
  .venv/bin/python -m pytest -q Parasite-G2-22/tests
```

`var/` contains only ignored local models and evidence. G2.22 is deliberately
absent from the experiment registry until an independent run is complete.
