# G2.15 — Routed-Attention Raw-Text Mumbrane Compiler

This is an isolated compiler experiment.  It uses the pinned MiniLM model once
per routed input, a small trainable route head, sparse typed relation proposals,
and a deterministic source verifier before G1/Mumbrane/FieldIR agreement.

Run the lifecycle offline:

```bash
python -m parasite_g2_15 run-all --workspace experiments/packages/Parasite-G2-15/var/g2-15-r1 --offline
```

The current generated-corpus run is development evidence only.  An independent
800-case challenge corpus is required before any G2.15 raw-text compiler claim
or registry entry is authorized.
