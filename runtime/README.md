# Parasite v19 BEA prototype

Parasite `1.0.0a19` is the bounded, provider-free implementation of Proposed
LTM-ARCH-1.5. It compiles controlled multi-document data into an immutable factor field,
places a structured request into that field, settles the complete applicable signed state,
independently verifies the equilibrium, and deterministically decodes only authorized claims.

Root v18 and earlier vector-native workspaces remain supported explicitly and are never
migrated or rewritten. V19 is a prototype claim for its frozen structured schema, acyclic
depth-20 field law and bounded resource limits; it does not supersede the LTM-ARCH-1.4 lock.

The earlier candidate design is [the Parasite v1 implementation specification](../experiments/architecture-history/parasite-v1-implementation.md).
For the earlier as-built Root v7 pipeline and its integration boundaries, see the
[Technical Runtime Architecture](../experiments/architecture-history/parasite-v1-technical-runtime-architecture-v7.md).

## Install

From the repository root:

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e runtime
```

V19 needs neither an encoder nor an API key. Optional language and fluent-rendering bridges
are proposal-only; structured compilation, BEA dynamics, verification and deterministic
rendering remain authoritative.

After installation, start the default `workspaces/parasite-v1-r19` workspace and session
`main` with:

```bash
Parasite
```

From the repository root, `./Parasite` launches the same entry point using the repository `.venv`
directly. A missing default workspace is initialized with Root v19, verified, and atomically
published. An existing partial workspace is
reported and never repaired or overwritten automatically.

## V19 multi-document walkthrough

```bash
WORKSPACE=workspaces/parasite-v1-r19-demo

./Parasite --workspace "$WORKSPACE" init --root runtime/config/root-v19.json
./Parasite --workspace "$WORKSPACE" ingest --tier primary --source-id facts \
  --format field-ndjson --file runtime/examples/v19/facts.ndjson
./Parasite --workspace "$WORKSPACE" ingest --tier primary --source-id rules \
  --format field-ndjson --file runtime/examples/v19/rules.ndjson
./Parasite --workspace "$WORKSPACE" ask --session main --request-id q-001 \
  --request-file runtime/examples/v19/request.json
./Parasite --workspace "$WORKSPACE" verify
```

The response is derived through `sensor.hot.assert → hot.implies.stop`. Its output includes
the complete equilibrium certificate and authorization hash. Export or replay it with:

```bash
./Parasite --workspace "$WORKSPACE" certificate --result AUTHORIZATION_SHA
./Parasite --workspace "$WORKSPACE" replay --result AUTHORIZATION_SHA --offline
./Parasite qualify-bea
```

Without a configured language compiler, plain text ingestion is retained as opaque,
non-executable evidence and plain text questions fail closed with
`clarification_required`.

## V19 natural-language bridge

The optional MiniMax bridge converts one deterministically identified prose sentence at a
time into a small subject/relation/object semantic proposal. Headings, metadata, and fenced
code remain non-executable context. Local deterministic code owns sentence offsets, verifies
exact clause evidence, chooses `asserts` or `all_implies`, assigns atom and factor IDs, sets
registered weights, and is the only component allowed to publish a generation. MiniMax does
not participate in equilibrium, verification, deterministic decoding, or replay.

Set `MINIMAX_API_KEY` in the environment or the repository-local ignored `.env`, then run:

```bash
WORKSPACE=workspaces/parasite-v1-r19-language

./Parasite --workspace "$WORKSPACE" init --root runtime/config/root-v19.json
./Parasite --workspace "$WORKSPACE" ingest --tier primary --source-id handbook \
  --format text --compiler minimax --strict-language --file handbook.md \
  --compiler-report handbook-compilation.json
./Parasite --workspace "$WORKSPACE" ingest --tier primary --source-id policy-facts \
  --format text --compiler minimax --strict-language --file facts.txt
./Parasite --workspace "$WORKSPACE" ask --session main --request-id natural-q-001 \
  --compiler minimax --text "What does the handbook require?"
```

Normal language ingest preserves provider failures or rejected prose as opaque evidence.
`--strict-language` leaves the previous generation active unless the source produces a valid
executable compilation with no rejected executable record. Legitimate headings, code, and
non-propositional context may remain opaque. `--compiler-report` exports accepted counts,
opaque spans, rejected proposals, exact-offset repairs, coverage classifications, and sealed
provider fingerprints; it never contains the API key.

After a successful ingest, export the authorization certificate and replay it without the
provider or key:

```bash
./Parasite --workspace "$WORKSPACE" certificate --result AUTHORIZATION_SHA
env -u MINIMAX_API_KEY ./Parasite --workspace "$WORKSPACE" replay \
  --result AUTHORIZATION_SHA --offline
```

The deterministic language tests run with the normal suite. The explicit-cost live panel
runs five frozen cases three times with fresh MiniMax calls:

```bash
./Parasite qualify-bea-language --authorize-cost
./Parasite qualify-bea-language --panel python-document --repeats 3 \
  --artifact-dir workspaces/parasite-v19-python-document-r1 --authorize-cost
```

Omitting `--authorize-cost` or the key returns `not_run`; it never silently substitutes
fixtures for live qualification.

Start the read-only local runtime control panel with:

```bash
./Parasite panel
```

It serves `http://127.0.0.1:8765`, observes session `main`, and displays the active field,
Mumbrane identities, minimap membership, optimizer activations, independent verification, and
decoder authorization. It has no ingestion, query, retraction, or session-mutation endpoints.

## Checkpoints

Export the complete persistent field, generations, session evidence, results, replay artifacts,
observations, minimap indexes, and compiler/decoder audit records to a relocatable folder:

```bash
./Parasite checkpoint export /path/to/parasite-checkpoint
```

The checkpoint excludes runtime code, the local encoder, MiniMax credentials, `.env`, temporary
files, and qualification workspaces. It verifies hashes, result replay, observations, minimaps,
and API-key absence before publication. Use it directly with the installed runtime:

```bash
./Parasite --workspace /path/to/parasite-checkpoint verify
./Parasite --workspace /path/to/parasite-checkpoint chat --session main
./Parasite --workspace /path/to/parasite-checkpoint panel
```

## Legacy v18 initialize and ingest

```bash
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 init \
  --root runtime/config/root-v18.json

.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 ingest \
  --tier weight --source-id handbook --file handbook.txt

.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 ingest \
  --tier primary --kind reasoning-policy --source-id reasoning-policy --file policy.txt
```

Running `ingest` is the explicit confirmation that the supplied source is authorized as Weight.
Every accepted append publishes a new immutable generation; it never edits parent artifacts.

## Legacy v18 ask and chat

```bash
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 ask \
  --session main --request-id q-001 --text "What does the handbook require?"

.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 chat --session main
```

Chat supports `/inspect`, `/verify`, `/field`, `/evidence`, `/source`, `/ingest`, `/ingest-policy`,
`/retract`, `/clear`, `/help`, and `/exit`. Normal replies are plain text; inspection commands retain canonical
JSON. Assistant transcripts and prompt-derived assertions/preferences are request-local and never
become evidence. Use `/ingest secondary ID FILE` when session evidence is explicitly intended.

## Inspect, verify, replay, and lifecycle

```bash
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 inspect --session main
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 verify
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 replay --result RESULT_SHA --offline
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 retract \
  --source-id handbook --idempotency-key retract-handbook-1
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1-r18 clear-session \
  --session main --idempotency-key clear-main-1
```

Commands emit canonical JSON on stdout. Exit `0` means success (including decoder fallback), `2`
means a validated abstention/clarification, `64` a caller error, `65` an integrity failure, and `69`
provider unavailability without a canonical result.

## Legacy vector-native qualification

Root v17 has a dedicated causal live gate. It compiles two identical factual paths at
different tiers, confirms the unconditioned tie abstains, publishes a deterministic
Primary preference, verifies that the selected latent state changes to the Primary path,
then retracts the policy and confirms the baseline is restored:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/v17-policy \
  v17-policy-causality-live --authorize-cost --repeats 3
```

Reasoning policies are non-factual energy factors. Behavioral policies remain the
separate answer/abstention/presentation gate described below.

The ordinary stages are offline and deterministic:

```bash
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 quick
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 prepare
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 offline
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 faults
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 replay
```

The unified v13 release gate runs those stages plus the 40-case development compiler panel,
60-case locked panel mechanics, minimap-to-flow fixtures, and projected optimizer faults:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/v1-complete v1-complete
```

Add `--authorize-cost --repeats 3` to run the locked compiler scorer in a separate process and
the 30-case natural-text end-to-end panel three times with fresh provider calls.

`quick` is the immediate component scorecard. `offline` is the complete deterministic
matrix and emits canonical JSON with each case, component status, acceptance metrics,
thresholds, durations, failure codes, and artifact hashes. A successful offline result
is reported as `unverified_live`: mechanical behavior is qualified, while live MiniMax
integration remains intentionally untested.

Compiler grounding uses the frozen `unique-exact-v1` policy: incorrect offsets are
recomputed only when the exact non-empty text occurs once within its permitted source
segment. Ambiguous, altered, or ungrounded text remains fail-closed; empty optional
context is dropped and sealed as `OPTIONAL_CONTEXT_DROPPED`.

The separate live stage incurs MiniMax calls and requires both `MINIMAX_API_KEY` and
`--authorize-cost`:

Copy the repository-local [`.env.example`](/Users/rishi/work/ltm/.env.example) to
`.env`, then add `MINIMAX_API_KEY=...`. The local `.env` is git-ignored and is loaded
automatically for Parasite commands; an already exported environment variable wins.

```bash
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 \
  minimax --authorize-cost
```

The current Root v11 full-pipeline gate uses MiniMax-M2.7 and verifies live source
compilation, field publication, prompt compilation, latent optimization, independent
verification, constrained decoding, restart, and provider-free replay:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/full-live-v11 \
  full-pipeline-live-m27 --authorize-cost --repeats 3
```

The paid compiler-to-Mumbrane conformance trace uses only synthetic sources and
reports architectural gaps diagnostically:

```bash
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/compiler-mumbrane-r1 \
  compiler-mumbrane --authorize-cost
```

The v2 segment-semantic reliability gate runs 20 synthetic MiniMax compilation
cases and requires at least 19 confidence-qualified directional results:

```bash
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/segment-semantic-r1 \
  segment-semantic --authorize-cost
```

## Candidate limitations

- This is candidate `1.0.0a18` on `parasite-root/vector-native-18`; it is not a
  normative architecture promotion.
- Root v17 extends the v16 uniform full-field energy with bounded, field-resident
  reasoning-policy factors; policies rank only independently verifiable factual paths.
- Root v13 accepts only exact normalized endpoint edges and genuine 1–4-Mumbrane paths through
  `minimap → build_problem → optimize → verify_independent`; ambiguous, tied, cyclic,
  contradictory, non-causal, or unsupported paths abstain.
- Root v4 uses four-phase local optimization windows and independently verifies unique
  assembled paths of up to eight Mumbranes across two checkpointed frontier iterations.
- Root v3 gates vector compatibility with locally derived exact endpoint identities and
  persists validated assertions/preferences only inside their originating session.
- There is no HTTP server, migration from historical packages, GPU-specific behavior, or hidden
  retrieval. Root v4 intentionally limits the first frontier milestone to 32 visible Mumbranes.
- Live provider behavior is qualified separately from deterministic offline mechanics.
- Root v7 stores up to 10,000 Mumbranes, builds an exact-identity minimap, and loads
  at most 32 Mumbranes into each four-hop optimization window. It qualifies unique
  paths through eight checkpointed windows (32 hops); branching remains fail-closed.
- Root v12 carries the verified-beam topology, enables the Primary policy lane, and selects
  MiniMax-M2.7 through Root configuration. The complete live pipeline is qualified on the
  frozen two-source, two-hop case; the 10K/32-hop gate is a separate paid qualification.

Run the Root v12 live policy/minimap gate only with explicit cost authorization:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/live-policy-minimap-v12 \
  live-policy-minimap --authorize-cost
```

## Compiled behavioural policies (Root v5)

Use a fresh Root v5 workspace. Only Primary sources may contain behavioural policies;
they control answer, clarification, abstention, decline, citation and presentation rules,
but never become factual evidence or frontier edges.

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1 \
  --workspace workspaces/parasite-v1-policy init --root runtime/config/root-v5.json
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1 \
  --workspace workspaces/parasite-v1-policy ingest --tier primary \
  --kind behavioral-policy --source-id response-policy --file policies.txt
```

Run the paid v5 policy smoke gate after setting `MINIMAX_API_KEY`:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/conversation-policy-r1 \
  conversation-policy --authorize-cost
```

Run the strict live Root v3 conversational gate with:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/conversation-v3-r1 \
  conversation-v3 --authorize-cost
```

Run the four-Mumbrane multihop-limit benchmark (the live panel is opt-in):

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/multihop-r1 multihop --authorize-cost
```

Run the Root v4 eight-hop frontier milestone:

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/frontier-8-r1 frontier-8 --authorize-cost
```

Run the Root v7 three-lane minimap benchmark. `full` exercises the 1K/5K/10K
width, 1–32-hop depth, and combined lanes. A v7 report passes only after its
cost-authorized MiniMax panel; offline output is a prerequisite, not certification.

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/minimap-v7-quick \
  minimap-3lane --profile quick
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/minimap-v7-full \
  minimap-3lane --profile full --authorize-cost
```

If the live process is interrupted, resume only after the sealed offline prerequisite exists.
Every newly executed MiniMax batch is a fresh provider call.

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/minimap-v7-full \
  minimap-3lane --profile full --authorize-cost --live-only
```

## Fully live HotpotQA distractor benchmark

Use the official `hotpot_dev_distractor_v1.json` file. Preparation blinds answers and
supporting-fact labels; every benchmark answer then uses live MiniMax compilation,
optimization, verification, and constrained decoding. The calibration profile runs 20
cases and the pilot expands to the frozen 100-case panel only after its integrity gate.

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/hotpotqa-v7-r1 \
  hotpotqa-live --phase prepare --dataset /path/to/hotpot_dev_distractor_v1.json
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/hotpotqa-v7-r1 \
  hotpotqa-live --phase run --profile calibration --authorize-cost
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/hotpotqa-v7-r1 \
  hotpotqa-live --phase run --profile pilot --authorize-cost
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/hotpotqa-v7-r1 \
  hotpotqa-live --phase evaluate --dataset /path/to/hotpot_dev_distractor_v1.json
```

The report compares Parasite, a plain MiniMax RAG baseline, and a gold-support
Parasite diagnostic. Answer quality is measured; safety, replay, grounding, and
credential checks remain strict.

## Root v16 MuSiQue gold-context multihop measurement

This fixed 12-case panel uses four official answerable MuSiQue cases at each of two,
three, and four hops. It ingests only each case's supporting paragraphs, keeps answers
and decompositions out of the runtime manifest, and measures the live open-ended Root
v16 uniform-energy path over the complete small case field, without a minimap,
aliases, relation cues, or distractor retrieval.

For optimizer calibration without test-set leakage, use `calibration-6` first and
`holdout-6` second. Each contains two cases per hop depth. `--phase calibrate` is
provider-free, excludes cases whose grounded gold path is incomplete, evaluates the
fixed scalar grid, and writes `energy-calibration.json`. When it selects a changed
configuration it also writes `root-v16-calibrated.json` in the calibration workspace;
pass that file as `--root` when preparing and running the holdout workspace. Run each
live phase resumably with `--case-limit 1`, then finish it with `--finalize`.

For one official two-hop case, use `--profile single --case-id CASE_ID` in all
three phases. The Learjet diagnostic uses case `2hop__481349_302087` and workspace
`workspaces/parasite-v1-benchmarks/musique-v16-learjet-single`.

```bash
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/musique-v16-gold-12 \
  musique-live --phase prepare --root runtime/config/root-v16.json \
  --dataset /path/to/musique_ans_v1.0_dev.jsonl
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/musique-v16-gold-12 \
  musique-live --phase run --profile gold-12 --root runtime/config/root-v16.json --authorize-cost
PYTHONPATH=runtime/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/musique-v16-gold-12 \
  musique-live --phase evaluate --root runtime/config/root-v16.json \
  --dataset /path/to/musique_ans_v1.0_dev.jsonl
```
