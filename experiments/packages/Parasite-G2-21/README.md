# G2.21 — Transactional Semantic Compiler

G2.21 is an isolated, offline, math-first compiler experiment. It preserves
exact source text, compiles a bounded mathematical language into Mumbrane IR
v1, and keeps fresh reasoning policies request-local. It does not modify the
mother architecture or claim an adopted compiler.

```bash
PYTHONPATH=experiments/packages/Parasite-G2-21/src:src python -m parasite_g2_21 run-all --offline
```

Evidence is written only to ignored `var/g2-21-r1/`.
