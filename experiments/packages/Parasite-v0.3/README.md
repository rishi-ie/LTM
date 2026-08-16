# Parasite 0.3 — Root-Conditioned Attention Compiler

This is a separate Parasite instance. It does not replace or mutate the
canonical `Parasite/` 0.2 runtime.

Parasite 0.3 uses the reusable `ltm.compiler` package to construct G1 topology
and Mumbrane IR from natural language. The `root-attention/2` Root is compiled
into an immutable index of types, operators, roles, cardinalities, constraints,
thresholds, and deterministic search bounds. MiniLM is frozen; explicit learned
heads score spans, directed edges, roles, identity, and context. A structural
backend is also available for exact Root aliases.

Evidence is provisional. A bounded branch-and-bound decoder selects the highest
scoring Root-valid graph, then an independent validator certifies it. Only a
certified complete graph or certified closed subgraph can reach storage. Search
exhaustion, ambiguity, backend failure, and validation failure are fail-closed.

## Build the compiler checkpoint

Create the deterministic initial head bank, generate topology-first data, then
train it:

```bash
.venv/bin/python -m ltm compiler-bootstrap \
  --encoder-model .models/all-MiniLM-L6-v2 \
  --output .models/ltm-root-attention-bootstrap

.venv/bin/python -m ltm compiler-generate \
  --output workspaces/compiler-v1/synthetic.jsonl

.venv/bin/python -m ltm compiler-train \
  --dataset workspaces/compiler-v1/synthetic.jsonl \
  --root experiments/packages/Parasite-v0.3/config/root-v03.json \
  --encoder-model .models/all-MiniLM-L6-v2 \
  --checkpoint .models/ltm-root-attention-bootstrap \
  --output .models/ltm-root-attention-v1
```

The Root uses `checkpoint_sha256: from-manifest`; Root compilation replaces this
with the selected immutable checkpoint hash before creating Root Mumbranes.

## Run the separate instance

`config/root-v03.json` preserves the v2 strict-activation profile. Use
`config/root-v03-total.json` with a v3 checkpoint to enable total deterministic
compilation and the ephemeral provisional session field.

```bash
PYTHONPATH=experiments/packages/Parasite-v0.3/src:src .venv/bin/python -m parasite_v03 \
  --workspace workspaces/my-parasite-v03 \
  --checkpoint .models/ltm-root-attention-v1 \
  init --root experiments/packages/Parasite-v0.3/config/root-v03.json \
  --primary experiments/packages/Parasite-v0.3/config/primary-v03.json

PYTHONPATH=experiments/packages/Parasite-v0.3/src:src .venv/bin/python -m parasite_v03 \
  --workspace workspaces/my-parasite-v03 \
  --checkpoint .models/ltm-root-attention-v1 \
  chat --session main
```

Natural Weight ingestion always returns a preview token. Activate it with the
`confirm` command. Confirmation rechecks the Root, source, candidate, evidence,
certificate, and topology fingerprints. Root updates replay active immutable
sources into staged generations and atomically switch only after every source
produces an activation-eligible certified artifact.

Each active generation contains canonical Mumbrane and FieldIR projections plus
the compiler-artifact references that produced it. Full score ledgers and
validation certificates are content-addressed beside the immutable source.

No checkpoint, generated corpus, workspace, source archive, or compiled model
artifact is tracked by Git.

## Opt-in vector evidence compiler

`config/root-vector-v1.json` enables `root-vector/1`. This lane always creates
source-grounded, normalized MiniLM Mumbranes and stores their float32 rows in
hash-verified sidecars. M3 enrichment is best effort; transport or proposal
failure leaves the local vector compilation valid. Hard G1 topology remains an
optional, separately certified projection.

The shipped vector Root keeps `hard_projection` disabled because the frozen
26-case diagnostic showed that exact alias evidence is not sufficient semantic
authority. Enable it only in a new Root after the selected semantic head passes
its independent topology gate.

```bash
PYTHONPATH=experiments/packages/Parasite-v0.3/src:src .venv/bin/python -m parasite_v03 \
  --workspace workspaces/parasite-vector-v1 \
  --checkpoint .models/ltm-root-attention-v1 \
  --compiler vector --m3-enrichment best_effort \
  init --root experiments/packages/Parasite-v0.3/config/root-vector-v1.json \
  --primary experiments/packages/Parasite-v0.3/config/primary-v03.json
```
