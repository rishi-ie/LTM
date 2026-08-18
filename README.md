# Latent Topology Models

This repository contains the active Parasite v19 BEA prototype, its current
architecture, and the historical research that supports it. The active path is
deliberately separated from experimental implementations and evidence.

## Start here

1. [Vision](vision.md)
2. [Active Parasite runtime](runtime/README.md)
3. [Architecture index](architecture/README.md)
4. [Normative LTM-ARCH-1.4 lock](architecture/architecture-lock-v2.md)
5. [Proposed LTM-ARCH-1.5 Mother Architecture](architecture/mother-architecture.md)
6. [Semantic-LTM research index](experiments/semantic-ltm.md)
7. [Experiment index](experiments/README.md)
8. [Documentation index](docs/README.md)

LTM-ARCH-1.4 remains normative. Proposed LTM-ARCH-1.5 describes the current
prototype direction and does not supersede that lock.

## Repository layout

- `runtime/` — active Parasite v19 package, configuration, examples, and tests;
- `architecture/` — current architecture and supporting references;
- `experiments/` — runnable historical packages, reports, architecture history,
  the LTM-series research tree, and ignored unregistered work;
- `docs/` — active roadmap, audits, and repository conventions;
- `Parasite` — stable launcher for the active runtime;
- `workspaces/`, `.models/`, `.venv/` — ignored local state retained in place.

No compatibility aliases are provided for the removed top-level experiment
paths. See the [relocation manifest](experiments/relocation-manifest.json) for
the complete old-to-new path map.

## Active runtime

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e runtime
./Parasite --help
.venv/bin/python -m pytest -q runtime/tests
.venv/bin/python -m ruff check runtime
```

Structured v19 compilation, equilibrium, verification, decoding, certificate
export, and offline replay remain provider-free. The optional MiniMax bridge is
proposal-only.

## Historical research

The root research package moved intact to `experiments/ltm-series/`. Run it
with its required Parasite v0.5.1 dependency:

```bash
PYTHONPATH="$PWD/experiments/ltm-series/src:$PWD/experiments/packages/Parasite-v0.5.1/src" \
  .venv/bin/python -m pytest -q experiments/ltm-series/tests
```

Experiment outcomes, frozen reports, and historical classifications are
unchanged by this repository-only reorganization.
