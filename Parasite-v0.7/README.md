# Parasite v0.7 — Vector Field Prototype

Parasite v0.7 is the separate terminal instance for Root-vector Mumbrane
compilation, persistent conversational memory, exact field retrieval, G7 latent
optimization, and evidence-constrained responses.

Read [ARCHITECTURE.md](ARCHITECTURE.md) for the authority and data model.

## Install

From the repository root:

```bash
.venv/bin/pip install -e . -e Parasite-v0.3 -e Parasite-v0.7
```

The default configuration uses the local MiniLM model and the frozen compiler
checkpoint already in this repository. `MINIMAX_API_KEY` may be supplied in the
environment or `.env.local`. Without it, the deterministic response fallback
keeps the terminal usable.

## Chat

The first chat command initializes a new default workspace automatically:

```bash
.venv/bin/parasite-v07 chat --session main
```

Useful commands inside the terminal:

```text
/inspect
/field
/evidence
/source <source-id>
/weight <document-path>
/confirm <token>
/clear
/exit
```

To use an explicit workspace or initialize separately:

```bash
.venv/bin/parasite-v07 --workspace workspaces/my-parasite init
.venv/bin/parasite-v07 --workspace workspaces/my-parasite chat --session main
```

Every user turn is committed as session-scoped Secondary Mumbrane evidence
before its answer is generated. `/clear` removes that session's evidence and
transcript. Assistant responses never become evidence automatically.

## Q1 developmental qualification

The separate qualification runner freezes a Q1 workspace, runs deterministic
mechanics checks, then makes the live MiniMax calls only when their stage is
explicitly selected:

```bash
.venv/bin/parasite-v07-qualify --workspace workspaces/parasite-v07-q1/dev prepare
.venv/bin/parasite-v07-qualify --workspace workspaces/parasite-v07-q1/dev offline
.venv/bin/parasite-v07-qualify --workspace workspaces/parasite-v07-q1/dev faults
.venv/bin/parasite-v07-qualify --workspace workspaces/parasite-v07-q1/dev m3-enrichment
.venv/bin/parasite-v07-qualify --workspace workspaces/parasite-v07-q1/dev conversations
.venv/bin/parasite-v07-qualify --workspace workspaces/parasite-v07-q1/dev replay
```

`m3-enrichment` uses 26 live compiler calls; `conversations` is the resumable
3,600-turn live renderer panel. Both require `MINIMAX_API_KEY` and never store
the key. `prepare` also writes a frozen, 360-turn two-reviewer audit template;
import completed adjudications with `audit-import --file <path>`. The generated
development panel is not a substitute for independently authored formal-I2
material.

## RH1 real-data hop characterization

`parasite-v07-reasoning` measures natural, source-grounded evidence paths. It
does not generate benchmark cases: import an independently reviewed JSONL
corpus first, then freeze and evaluate it.

```bash
.venv/bin/parasite-v07-reasoning --workspace workspaces/parasite-v07-rh1/r1 import --file real-cases.jsonl
.venv/bin/parasite-v07-reasoning --workspace workspaces/parasite-v07-rh1/r1 prepare
.venv/bin/parasite-v07-reasoning --workspace workspaces/parasite-v07-rh1/r1 baseline
.venv/bin/parasite-v07-reasoning --workspace workspaces/parasite-v07-rh1/r1 oracle-topology
.venv/bin/parasite-v07-reasoning --workspace workspaces/parasite-v07-rh1/r1 upgrade
```

The authoritative corpus accepts only naturally occurring or independently
human-authored-question provenance. It reports end-to-end retrieval and an
oracle-topology traversal ceiling separately; it does not claim a
gold-free derived conclusion until that subsystem exists.

See [docs/RH1.md](docs/RH1.md) for the import contract and annotation rules.
