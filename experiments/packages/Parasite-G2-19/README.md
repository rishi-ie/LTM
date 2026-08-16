# G2.19 — Attention-Causal Robust Paragraph Compiler

This is an isolated experiment. It leaves Parasite and G2.18 unchanged. The
authoritative compiler consumes one shared MiniLM state through record,
context, and relation heads; deterministic verification remains the only
authority for persistence.

```bash
PYTHONPATH=experiments/packages/Parasite-G2-19/src:Parasite/src:src .venv/bin/python -m parasite_g2_19 run-all --offline
PYTHONPATH=experiments/packages/Parasite-G2-19/src:Parasite/src:src .venv/bin/python -m pytest -q experiments/packages/Parasite-G2-19/tests
```
