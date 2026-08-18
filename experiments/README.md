# Experiments

This directory contains all non-active implementations and research evidence.
Relocation changes paths only; it does not change measurements,
classifications, conclusions, or release authority.

The current Semantic-LTM family has its own [research index](semantic-ltm.md).
It is an isolated experiment package over the unchanged Parasite v19 runtime;
its architecture locks and results do not promote or modify the product.

## Layout

- `packages/` — tracked standalone Parasite experiment packages;
- `ltm-series/` — the former root research `src/`, `tests/`, `configs/`, and
  package metadata, kept together and runnable;
- `reports/` — the registry, durable experiment reports, and compact evidence;
- `architecture-history/` — older locks and non-current architecture designs;
- `archive/` — preserved external historical implementations;
- `unregistered/` — ignored local experiment trees, preserved but not evidence.

The complete file-level move map and hashes are in
[relocation-manifest.json](relocation-manifest.json). The historical
LTM-ARCH-1.3 manifest is preserved unchanged and is explicitly non-active.

## Commands

Run the relocated LTM-series suite:

```bash
PYTHONPATH="$PWD/experiments/ltm-series/src:$PWD/experiments/packages/Parasite-v0.5.1/src" \
  .venv/bin/python -m pytest -q experiments/ltm-series/tests
```

Run the frozen L7/L9/R2/FieldIR panel:

```bash
PYTHONPATH=experiments/packages/Parasite-L9/src:experiments/packages/Parasite-P9-R2/src:experiments/packages/Parasite-v0.5.1/src \
  .venv/bin/python -m pytest -q \
  experiments/ltm-series/tests/ltm_limit_l7 \
  experiments/packages/Parasite-L9/tests \
  experiments/packages/Parasite-P9-R2/tests \
  experiments/ltm-series/tests/topology_field_ir
```

Standalone package commands remain documented in each package. Prefix their
former top-level path with `experiments/packages/`.

## Relocation validation

All 29 tracked standalone packages with source-backed test suites passed from
their relocated paths. Three preserved packages have no runnable source suite:
`Parasite-v0.3` and `Parasite-v0.5.1` contain ignored bytecode caches only, and
`Parasite-v0.5.2` has no tests directory. These are unchanged pre-existing test
availability limitations, not relocation failures. The detailed local run
record is kept in the ignored cleanup workspace.
