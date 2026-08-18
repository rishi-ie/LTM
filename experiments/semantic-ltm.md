# Semantic-LTM research index

Semantic-LTM is a research surface, not the product runtime. The active
Parasite v19 implementation lives under [`runtime/`](../runtime/); this family
may import it read-only, but the runtime must not import `parasite_svf` or any
experiment path. The research architecture does not supersede
[`LTM-ARCH-1.4`](../architecture/architecture-lock-v2.md).

## Source map

| Concern | Location |
| --- | --- |
| Research architecture lock | [`architecture/semantic-ltm.md`](../architecture/semantic-ltm.md) |
| Earlier SVF design | [`architecture/semantic-relational-field-prototype.md`](../architecture/semantic-relational-field-prototype.md) |
| Isolated implementation | [`packages/Parasite-SVF-BEA-0.1/`](packages/Parasite-SVF-BEA-0.1/) |
| Datasets and calibration inputs | [`datasets/`](datasets/) |
| Blind qualification panels | [`qualification-panels/`](qualification-panels/) |
| Reports and compact evidence | [`reports/prototype/`](reports/prototype/) |
| Machine-readable catalog | [`reports/registry.json`](reports/registry.json) |

Each report's `evidence/manifest.json` is the portable archive record. It
retains small JSON results, scorecards, and integrity manifests with hashes;
the complete local run remains under the package's ignored `var/` directory.

## Qualification sequence

| Experiment | Classification | Record | Reproduction status |
| --- | --- | --- | --- |
| SBQ-1 | `SBQ-1-B` failed semantic bridge | [report](reports/prototype/sbq-1/report.md) | `sbq-freeze`, then `sbq-qualify` with `qualification-panels/sbq-1-blind.json` |
| ODQ-1 | `ODQ-1-A` controlled-coordinate pass | [report](reports/prototype/odq-1/report.md) | `odq-qualify` |
| ODQ-BEA-1 | `ODQ-BEA-1-A` bounded integrated pass | [report](reports/prototype/odq-bea-1/report.md) | `odq-bea-freeze`, then `odq-bea-qualify` with `qualification-panels/odq-bea-1-blind.json` |
| RDFQ-1 | `RDFQ-1-B` dimensional-energy failure | [report](reports/prototype/rdfq-1/report.md) | `rdfq-data`, `rdfq-build-profile`, `rdfq-freeze`, `rdfq-qualify`; frozen result retained |
| RDFQ-2 | `RDFQ-2-B` optimized-dimensional failure | [report](reports/prototype/rdfq-2/report.md) | `rdfq2-acquire-model`, `rdfq2-data`, `rdfq2-optimize`, `rdfq2-freeze`, `rdfq2-qualify`; frozen result retained |
| JTRQ-1 | `JTRQ-1-B` joint-role failure | [report](reports/prototype/jtrq-1/report.md) | `jtrq-data`, `jtrq-build-profile`, `jtrq-freeze`, `jtrq-qualify`; frozen result retained |
| JTRQ-2 | `JTRQ-2-B` entity-binding failure | [report](reports/prototype/jtrq-2/report.md) | `jtrq2-data`, `jtrq2-qualify`; frozen result retained |
| ISLQ-1 | `ISLQ-1-B` identity-serial failure | [report](reports/prototype/islq-1/report.md) | `islq-qualify` |
| ISLQ-2 | `ISLQ-2-B` witness-lowering failure | [report](reports/prototype/islq-2/report.md) | `islq2-qualify` |
| ISLQ-3 | `ISLQ-3-A` regression-qualified repair | [report](reports/prototype/islq-3/report.md) | `islq3-qualify` |
| PRLQ-1 | `PRLQ-1-B` parameterized reasoning failure | [report](reports/prototype/prlq-1/report.md) | `prlq-data`, `prlq-preflight`, `prlq-freeze`, `prlq-qualify` |

Run commands from the repository root with:

```bash
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
  .venv/bin/python -m parasite_svf <command> ...
```

The exact frozen inputs, artifact directories, and result identities are
documented in each report and its evidence manifest. No result is promoted to
the runtime by this index.

## Development-only material

The initial `qualify`/SVF diagnostics and the NLQ training/calibration assets
are preserved as development work. NLQ has no authoritative report or blind
qualification result in this repository; its data must not be read as a
Semantic-LTM pass. These artifacts remain useful for provenance and future
work, but they are not registry-backed product evidence.

## Reproducibility boundary

Install the active runtime and run its tests first, then run the isolated
package tests:

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e runtime
.venv/bin/python -m pytest -q runtime/tests
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
  .venv/bin/python -m pytest -q experiments/packages/Parasite-SVF-BEA-0.1/tests
```

Models, vectors, checkpoints, caches, and complete `var/` runs are local
inputs and are intentionally not part of the pushable repository surface.
