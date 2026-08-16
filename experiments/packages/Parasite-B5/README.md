# B5 — Textbook World-Model Experiment

B5 is an isolated, unregistered dual-lane experiment:

```text
B5-CORE: exact evaluator-authored Mumbranes → field → routing → reasoning
B5-E2E:  raw books/questions → selected G2.22 compiler → same runtime
```

The package contains the core field, bounded router, zero-parameter saturation,
verification contracts, and authorization checks. An authoritative run requires
an immutable `G2.22-A-4B` or `G2.22-A-8B` report plus the independently authored
book/question imports described in `benchmarks/README.md`. Without them, B5
terminates as an unmeasured preflight and makes no benchmark claim.

```bash
PYTHONPATH=experiments/packages/Parasite-B5/src \
  .venv/bin/python -m parasite_b5 run-all \
  --workspace experiments/packages/Parasite-B5/var/b5-r2 \
  --g2-report experiments/packages/Parasite-G2-22/var/g2-22-r2/report.json
```

The core and E2E runtimes finalize prediction shards before separate evaluator
processes can open gold. Coverage certificates bind the field hash, question,
selected Mumbranes and selected factors. A forged or incomplete frontier fails
closed. The package does not synthesize the protected books or questions.
