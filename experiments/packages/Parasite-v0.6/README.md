# Parasite v0.6 — Root-Driven Vertical Slice

`Parasite-v0.6` is an isolated structured experiment. Its four tiers are:

```text
Root → Primary → Secondary → Weight
```

Root Mumbranes compile a closed configuration for the symbolic signed
optimizer. Primary units define identity/base behaviour, Secondary units are
session-scoped context, and Weight units are persistent reusable knowledge.
The immutable kernel still owns validation, provenance, isolation, atomic
persistence, verification, and fail-closed behaviour.

Run it locally:

```bash
PYTHONPATH=experiments/packages/Parasite-v0.6/src .venv/bin/python -m pytest -q experiments/packages/Parasite-v0.6/tests
PYTHONPATH=experiments/packages/Parasite-v0.6/src .venv/bin/python -m parasite_v06 --state /tmp/parasite-v06.json demo
```

See [session.md](session.md) for the exact session objective, evidence and
remaining engineering/research boundary.
