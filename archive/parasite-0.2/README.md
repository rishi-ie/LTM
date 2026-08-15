# Parasite 0.2 — Root-Driven Local Runtime

Parasite 0.2 is the canonical local release implementing the Root-driven
four-tier contract: Root configures the closed runtime profile; Primary carries
base policy; Weight is persistent reality knowledge; Secondary is session
context. The default `local-conversation` profile deliberately has no tools or
plans. `local-agent` is explicit and retains confirmation boundaries.

```bash
python -m parasite init --root root.json --primary primary.json --workspace var/parasite-v02
python -m parasite inspect --session session-a --workspace var/parasite-v02
python -m parasite verify --workspace var/parasite-v02
```

## Terminal chat

From this repository, start a persistent local conversation with:

```bash
PYTHONPATH=archive/parasite-0.2/src:src .venv/bin/python -m parasite \
  --workspace workspaces/my-parasite chat --session main
```

The first run creates the bundled local Root and Primary configuration. Qwen
loads only when you send your first ordinary-language message; `/controlled`
remains available if the model is unavailable. Use `/help` in chat for the
safe terminal commands.

The prior interface is preserved only under `python -m parasite legacy ...`.
Use `legacy export-v01` followed by `import-v01` for an explicit v0.1 import;
unmapped legacy records remain quarantined rather than silently reinterpreted.

The F1–F9 experiment packages remain separate evidence. See
[`docs/architecture/architecture-lock-v2.md`](../docs/architecture/architecture-lock-v2.md).

## Historical v0.1 compatibility (LTM-ARCH-1.2)

The following section is retained only for migration and compatibility. It is
not the current Parasite architecture; Parasite 0.2 follows LTM-ARCH-1.4.

Historically, Parasite was the persistent, modular runtime companion to LTM-ARCH-1.2. It had
four replaceable components—compiler, field, optimizer, and decoder—around a
small integrity kernel. Runtime data is stored under `var/` and is ignored.

Its field, optimizer, exact execution, and verifier are transformer-independent.
Any transformer used for compilation or realization is a replaceable,
non-authoritative adapter.

The supported v0.1 boundary is structured G1 input, supplied-formal acyclic
mathematical realities, and supplied-span controlled conversation. Raw language,
cyclic equilibrium, HTTP serving, and production concurrency are deferred.

```text
Compiler → Latent Dynamic Field → Latent Optimizer → Decoder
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

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e ./archive/parasite-0.2
.venv/bin/python -m parasite init
.venv/bin/python -m parasite demo
```

Every accepted result is bound to tenant, reality, source, generation, and
verification hashes. A custom reality never changes another reality.

## State and refinement

Persistent historical state is archived under `workspaces/archive/parasite-0.2/`:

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
.venv/bin/python -m pytest -q archive/parasite-0.2/tests
.venv/bin/python -m ruff check archive/parasite-0.2
.venv/bin/python -m compileall -q archive/parasite-0.2/src archive/parasite-0.2/tests
.venv/bin/python -m parasite demo
```

## P1 acceptance check

The fresh bounded prototype check uses 72 opaque cases, a separate runtime
worker, an independent fixed-point oracle, and six causal controls. It does
not reuse the transparent baseline chain. Run it with:

```bash
.venv/bin/python archive/parasite-0.2/benchmarks/run_acceptance.py \
  --workspace workspaces/archive/parasite-0.2/checks/parasite-p10 --offline
```

The completed local `r10` evidence is classified `PARASITE-P1-A`: compiler and
exact execution agreement `1.00`, equilibrium agreement `1.00`, depth-20
success `1.00`, zero incorrect accepted conclusions, zero decoder additions,
and approximately `313 ms` p95 equilibrium query time. This is bounded evidence
for supplied formal realities and supplied-span conversation; it is not a raw
language, cyclic-equilibrium, or production-serving result.
