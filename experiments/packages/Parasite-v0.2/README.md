# Parasite v0.2 — Controlled Policy Runtime

Parasite v0.2 is an isolated LTM-ARCH-1.3 compatibility runtime. It retains
the structured v0.1 factual compiler and adds an explicit request-local
controlled L9 policy overlay. Runtime data is stored under `var/` and is ignored.

Its field, optimizer, exact execution, and verifier are transformer-independent.
Any transformer used for compilation or realization is a replaceable,
non-authoritative adapter.

The supported v0.2 boundary is structured G1 input, supplied-formal acyclic
mathematical realities, and supplied-span controlled conversation. Raw language,
cyclic equilibrium, HTTP serving, and production concurrency are deferred.

```text
Compiler → Latent Dynamic Field + Policy Overlay → Latent Optimizer → Decoder
                       ↑
              Integrity kernel
```

The compiler is replaceable and accepts only three explicit kinds:
`topology_document`, `mathematical_reality`, and `conversation_turn`. Conversation
turns run through the actual frozen G2.13 checkpoint and G2.14 thresholds; callers
cannot submit a trusted gate result. Mathematical input is formal atoms and factors,
never mathematical prose.

The field writes Mumbrane IR v1 and FieldIR v2 into a staging generation, reloads
and cross-checks both representations, atomically renames the content-addressed
generation, and only then changes the SQLite active pointer. Tenant and reality
partitions use hashed directory names. Conversation occurrences live in scoped
SQLite session overlays and assistant output is permanently non-evidential at
authority `0.25`.

The optimizer exposes two explicitly selected lanes. `exact` projects FieldIR into
G6 and G7 and authorizes through G9. `fixed_equilibrium` has zero parameters and
uses synchronous L7 satisfaction sweeps with source-normalized noisy-OR,
conjunction, positive/negative channels, and explicit tension. A separate module
recomputes the acyclic fixed point and derivation certificate.

The decoder is structured and deterministic. An optional renderer receives only
the authorized bundle; if its returned claim inventory differs, Parasite falls
back to deterministic text.

This is a candidate runtime, not the canonical Parasite v0.1 runtime. It
depends on the frozen L9 policy compiler through an explicit repository-local
path during development:

```bash
PYTHONPATH=experiments/packages/Parasite-v0.2/src:experiments/packages/Parasite-L9/src:src \
  .venv/bin/python -m pytest -q experiments/packages/Parasite-v0.2/tests
PYTHONPATH=experiments/packages/Parasite-v0.2/src:experiments/packages/Parasite-L9/src:src \
  .venv/bin/python -m parasite_v02 init
PYTHONPATH=experiments/packages/Parasite-v0.2/src:experiments/packages/Parasite-L9/src:src \
  .venv/bin/python -m parasite_v02 demo
```

Every accepted result is bound to tenant, reality, source, generation, and
verification hashes. A custom reality never changes another reality.

## State and refinement

Persistent state is ignored under `experiments/packages/Parasite-v0.2/var/`:

```text
catalog.sqlite
archive/<source-hash>/
fields/<tenant-hash>/<reality-hash>/<generation-hash>/
staging/
```

Refinement freezes inputs, changes one of the four components, runs its component
tests and both vertical slices, compares against `benchmarks/baseline-v0.1.json`,
and adopts only with no safety regression. v0.1 intentionally has no factory or
plugin framework; package boundaries and immutable contracts provide modularity.

## Verification

```bash
.venv/bin/python -m pytest -q Parasite/tests
.venv/bin/python -m ruff check Parasite
.venv/bin/python -m compileall -q Parasite/src Parasite/tests
.venv/bin/python -m parasite demo
```

The separate `PARASITE-P1` evidence remains owned by the canonical
[`Parasite/`](../Parasite/) runtime. v0.2 claims no separate acceptance result.
