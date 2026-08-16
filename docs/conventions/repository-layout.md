# Repository Layout Convention

The repository has three clear authority areas:

```text
runtime/                        active Parasite v19 package
architecture/                   current architecture and references
experiments/                    implementations and research evidence
docs/                           active roadmap, audits, and conventions
```

[LTM-ARCH-1.4](../../architecture/architecture-lock-v2.md) remains normative.
[Proposed LTM-ARCH-1.5](../../architecture/mother-architecture.md) is the
current prototype architecture and does not supersede 1.4. Experiment
classification and paths are indexed in the
[experiment registry](../../experiments/reports/registry.json).

## Active runtime

`runtime/` is the only active product runtime. It owns the `parasite_v1`
package, v19 configuration, examples, and tests. The stable root `Parasite`
launcher resolves `runtime/src` directly.

## Experiments

Tracked standalone packages live under `experiments/packages/`. The original
root research package, tests, and configurations remain together under
`experiments/ltm-series/`:

```text
experiments/ltm-series/src/topology_g8/
experiments/ltm-series/tests/topology_g8/
experiments/ltm-series/configs/topology-g8.json
experiments/reports/gaps/g08/
workspaces/topology-g8/
```

Historical architecture is kept in `experiments/architecture-history/`, and
local unregistered trees are preserved under the ignored
`experiments/unregistered/` directory. Old top-level path aliases are not
created.

## Evidence and generated state

Specifications and reports remain durable under `experiments/reports/`.
Relocation may update paths but must not change results, measurements,
classifications, or conclusions. The complete content-hash map is recorded in
`experiments/relocation-manifest.json`.

Raw suites, checkpoints, models, field blocks, failed runs, and generated
manifests remain ignored under `workspaces/`, `.models/`, experiment `var/`
directories, or local virtual environments. Frozen workspaces are immutable;
a new attempt uses a new workspace name.

## Running research suites

Run the LTM-series from the repository root. Absolute `PYTHONPATH` entries are
required because several isolation tests intentionally change subprocess
working directories:

```bash
PYTHONPATH="$PWD/experiments/ltm-series/src:$PWD/experiments/packages/Parasite-v0.5.1/src" \
  .venv/bin/python -m pytest -q experiments/ltm-series/tests
```

Standalone package names, Python modules, public commands, and frozen
configurations remain unchanged. Run a package from its relocated directory,
or use the repository-root command documented in `experiments/README.md`.

Repository consolidation never stages, commits, pushes, deletes evidence, or
creates compatibility symlinks automatically.
