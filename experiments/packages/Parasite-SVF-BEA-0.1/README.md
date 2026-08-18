# Parasite SVF-BEA 0.1

Isolated falsification experiment for the late-bound Semantic Vector Field architecture.
It imports the active v19 BEA package read-only and stops before projection/BEA integration
if the frozen prototype-vector kernel does not meet its strict gate.

Run the frozen qualification:

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf qualify \
  --panel all --repeats 3 \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/svf-r1 \
  --stop-on-failure
```

Runtime code, roots, and workspaces are never modified.

## SBQ-1 bounded integration

SBQ-1 adds canonical `H/G/A/v` artifacts, a trained-then-frozen request-time
relation head, exhaustive projection, v19 lowering, independent projection and
equilibrium verification, deterministic authorization, and provider-free replay.

Freeze before the blind panel is released:

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf sbq-freeze \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/sbq-1-freeze
```

Run the untouched panel against that freeze:

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf sbq-qualify \
  --sealed-dir experiments/packages/Parasite-SVF-BEA-0.1/var/sbq-1-freeze \
  --panel experiments/qualification-panels/sbq-1-blind.json \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/sbq-1-r1
```

The first run is classified as `SBQ-1-A`, `SBQ-1-B`, `SBQ-1-C`, or `SBQ-1-D`.
Existing `svf-r1/r2` artifacts remain untouched.

## ODQ-1 optimized dimensions

ODQ-1 replaces SBQ-1's request-time relation head with an optimization-trained semantic-coordinate
compiler. Runtime uses only fixed identity, subset, polarity, binding, and forward-chain laws.

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf odq-qualify \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-1-r1
```

## ODQ-BEA-1 unified qualification

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf odq-bea-freeze \
  --odq-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-1-r1 \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-bea-1-freeze

PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
.venv/bin/python -m parasite_svf odq-bea-qualify \
  --odq-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-1-r1 \
  --sealed-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-bea-1-freeze \
  --panel experiments/qualification-panels/odq-bea-1-blind.json \
  --artifact-dir experiments/packages/Parasite-SVF-BEA-0.1/var/odq-bea-1-r1
```

## Later qualification branches

The package also contains the RDFQ, JTRQ, ISLQ, and PRLQ qualification
branches. Their exact command sequence, frozen input paths, status, report,
and compact evidence location are indexed in
[`experiments/semantic-ltm.md`](../../semantic-ltm.md). Use the CLI command
names there with the repository-root `PYTHONPATH`; do not run against or write
to the active runtime's configuration or workspaces.

NLQ data and the initial SVF diagnostics are retained as development material
only. They have no authoritative blind result and are not evidence of a
Semantic-LTM pass.

## Tests and evidence

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
  .venv/bin/python -m pytest -q experiments/packages/Parasite-SVF-BEA-0.1/tests
.venv/bin/python tools/repository_check.py
```

Each completed qualification report has an `evidence/manifest.json` containing
the retained JSON outputs and SHA-256 hashes. Complete generated runs remain
under ignored `var/` directories and are never required for a Git push.
