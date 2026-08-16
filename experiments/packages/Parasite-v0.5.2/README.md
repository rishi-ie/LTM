# Parasite v0.5.2

Candidate runtime for source-faithful Python documentation ingestion. It is separate from canonical Parasite and does not make a reasoning claim.

The construction flow is:

```text
official Python 3.11 source → M3 proposal + independent critic
→ deterministic G1/Mumbrane/FieldIR writer → atomic persistent field
```

M3 has no persistence authority: it may provide only temporary source substrings and semantic proposals. The writer derives every offset, identifier, port, hash, provenance and region binding. Failed model output is retained only as exact opaque source content.

The fixed build target is one `parasite-lab/python-3.11-world` reality with exactly 8,192 packed Mumbrane units. It deliberately does not run questions, routing, optimization, policies or decoding.

```bash
PYTHONPATH=src:Parasite/src:experiments/packages/Parasite-v0.5.2/src \
  python -m parasite_v052 run-all \
  --workspace experiments/packages/Parasite-v0.5.2/var/python-reality-r1
```

`source-pin` and `source-compile` are the only networked stages. M3 responses are content-addressed under `m3-cache/`; later stages run from those cached responses only. The key is read from the ignored root `.env.local` and is never written to evidence.

The current build report must be read before treating the field as an executable world model. In particular, an exact source-filled field with zero accepted factors is storage-valid but not reasoning-qualified.
