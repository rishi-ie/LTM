# Parasite v1 candidate

Parasite v1 is an isolated Python 3.11 candidate for the vector-native conversational
long-term-memory pipeline. MiniMax-M3 proposes grounded language structure; the local runtime
owns identity, vectors, authority, immutable generations, optimization, exact verification, and
canonical fallback.

The normative design is [the Parasite v1 implementation specification](../docs/architecture/parasite-v1-implementation.md).

## Install

From the repository root:

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e . -e ./Parasite-v1
```

The frozen encoder is `.models/all-MiniLM-L6-v2`. Set `MINIMAX_API_KEY` to enable live compiler
and decoder calls. Ingestion safely preserves text as opaque Mumbranes when MiniMax compilation is
unavailable. A prompt cannot be interpreted without the prompt compiler, so an offline question
returns a canonical clarification. Decoder failure always uses the deterministic canonical response.

## Initialize and ingest

```bash
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 init \
  --root Parasite-v1/config/root-v1.json \
  --primary Parasite-v1/config/primary-v1.json

.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 ingest \
  --tier weight --source-id handbook --file handbook.txt
```

Running `ingest` is the explicit confirmation that the supplied source is authorized as Weight.
Every accepted append publishes a new immutable generation; it never edits parent artifacts.

## Ask and chat

```bash
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 ask \
  --session main --request-id q-001 --text "What does the handbook require?"

.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 chat --session main
```

Chat supports `/inspect`, `/verify`, `/field`, `/evidence`, `/source`, `/ingest`, `/retract`,
`/clear`, and `/exit`. Assistant transcripts are never evidence.

## Inspect, verify, replay, and lifecycle

```bash
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 inspect --session main
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 verify
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 replay --result RESULT_SHA --offline
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 retract \
  --source-id handbook --idempotency-key retract-handbook-1
.venv/bin/python -m parasite_v1 --workspace workspaces/parasite-v1 clear-session \
  --session main --idempotency-key clear-main-1
```

Commands emit canonical JSON on stdout. Exit `0` means success (including decoder fallback), `2`
means a validated abstention/clarification, `64` a caller error, `65` an integrity failure, and `69`
provider unavailability without a canonical result.

## Qualification

The ordinary stages are offline and deterministic:

```bash
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 quick
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 prepare
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 offline
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 faults
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 replay
```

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

```bash
.venv/bin/python -m parasite_v1.qualify --workspace workspaces/parasite-v1-qualification/r1 \
  minimax --authorize-cost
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

- This is `1.0.0a5`; it is not a normative promotion.
- Root v4 uses four-phase local optimization windows and independently verifies unique
  assembled paths of up to eight Mumbranes across two checkpointed frontier iterations.
- Root v3 gates vector compatibility with locally derived exact endpoint identities and
  persists validated assertions/preferences only inside their originating session.
- There is no HTTP server, migration from historical packages, GPU-specific behavior, or hidden
  retrieval. Root v4 intentionally limits the first frontier milestone to 32 visible Mumbranes.
- Live provider behavior is qualified separately from deterministic offline mechanics.

## Compiled behavioural policies (Root v5)

Use a fresh Root v5 workspace. Only Primary sources may contain behavioural policies;
they control answer, clarification, abstention, decline, citation and presentation rules,
but never become factual evidence or frontier edges.

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1 \
  --workspace workspaces/parasite-v1-policy init --root Parasite-v1/config/root-v5.json
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1 \
  --workspace workspaces/parasite-v1-policy ingest --tier primary \
  --kind behavioral-policy --source-id response-policy --file policies.txt
```

Run the paid v5 policy smoke gate after setting `MINIMAX_API_KEY`:

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/conversation-policy-r1 \
  conversation-policy --authorize-cost
```

Run the strict live Root v3 conversational gate with:

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/conversation-v3-r1 \
  conversation-v3 --authorize-cost
```

Run the four-Mumbrane multihop-limit benchmark (the live panel is opt-in):

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/multihop-r1 multihop --authorize-cost
```

Run the Root v4 eight-hop frontier milestone:

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/frontier-8-r1 frontier-8 --authorize-cost
```
