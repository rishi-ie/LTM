# Parasite-A3 — Semantic-Index Architecture Audit

This is an isolated, offline architecture audit. It owns its package, configuration,
tests, benchmarks, and state under `var/a3-r1/`; historical Parasite instances and
their artifacts are read-only inputs.

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e ./Parasite-A3
.venv/bin/python -m parasite_a3 run-all --offline
```

The audit intentionally distinguishes source retrieval from verified reasoning.
Embeddings address source records; only an explicitly selected exact adapter can
create request-local factors.

## A3P policy compatibility

The isolated `policy-run-all` lane replays the frozen L9 80-case panel through
semantic policy-source retrieval and the exact L9 policy adapter:

```bash
PYTHONPATH=experiments/packages/Parasite-A3/src .venv/bin/python -m parasite_a3 policy-run-all \
  --workspace experiments/packages/Parasite-A3/var/a3p-r1 --offline
```

The measured `a3p-r1` result is `A3P-A`: retrieval recall@10, exact adapter
agreement, and full optimized-state agreement were each `1.00`. The boundary
is controlled policy text with embeddings used only for addressing.
