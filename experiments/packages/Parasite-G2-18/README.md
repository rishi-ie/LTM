# G2.18 — Source-faithful paragraph compilation

This is an isolated experiment. It reuses Parasite's G1, Mumbrane, FieldIR
and atomic `FieldStore` contracts, but does not modify Parasite or earlier G2
experiments. The experiment stores explicit paragraph records and preserves
uncertain text as opaque observations; it does not infer a complete world
model or derive consequences.

Run with the repository environment:

```bash
PYTHONPATH=experiments/packages/Parasite-G2-18/src:Parasite/src:src .venv/bin/python -m parasite_g2_18 run-all --offline
PYTHONPATH=experiments/packages/Parasite-G2-18/src:Parasite/src:src .venv/bin/python -m pytest -q experiments/packages/Parasite-G2-18/tests
```

The measured attempt is `var/g2-18-r7`; earlier attempts are retained locally
as mechanical-failure evidence and are not overwritten.
