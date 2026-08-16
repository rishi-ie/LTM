# Parasite v1 Technical Runtime Architecture — Root v7

Status: **as-built candidate architecture; non-normative**  
Candidate: **parasite-vector-native-runtime 1.0.0a7**  
Root lineage: **parasite-root/vector-native-7**  
Date: **2026-08-15**

This is the operational description of Parasite v1 as implemented and qualified
in this repository. It does not replace the
[LTM-ARCH-1.4 architecture lock](architecture-lock-v2.md), the
[Mother Architecture](mother-architecture.md), or the earlier
[Parasite v1 implementation specification](parasite-v1-implementation.md).

## Status vocabulary and evidence

| Label | Meaning |
| --- | --- |
| implemented | Present in the candidate source tree. |
| verified_live | Exercised through the live MiniMax compiler and/or decoder in release qualification. |
| offline_verified | Exercised deterministically without a provider. |
| partially_integrated | Qualified in a separate execution path, but not yet wired through the ordinary conversational runtime at that scale. |
| deferred | Not claimed by Root v7. |

The Root v7 release qualification joined a 220-case deterministic minimap
matrix with a paid MiniMax panel. The deterministic width, depth, and combined
lanes passed. The live panel compiled a synthetic 32-link chain into 32
directional Mumbranes, answered 8-hop and 32-hop prompts, abstained on a
33-hop prompt, replayed results without provider calls, and found zero API-key
matches in artifacts. These are bounded candidate results, not evidence for
arbitrary language, topology, or production reliability.

## 1. Four-component pipeline

Parasite has four semantic components:

1. **Compiler** — MiniMax-M3 proposes compact source and prompt semantics.
2. **Latent dynamic field** — immutable source-grounded vector Mumbranes form
   the persistent field; requests construct ephemeral views.
3. **Latent optimization** — a Root-owned energy law proposes a grounded path.
4. **Decoder** — MiniMax-M3 selects only from independently authorized claims.

The deterministic kernel crosses all four components. It owns segmentation,
grounding, identities, vectors, hashes, persistence, isolation, verification,
replay, and fail-closed behavior. MiniMax cannot choose identifiers, offsets,
vectors, hashes, authority, persistence, activation, field state, optimizer
state, factual claims, or final disposition.

```mermaid
flowchart LR
    S["Immutable UTF-8 source"] --> SG["segment-v1"]
    SG --> MC["MiniMax-M3 semantic proposal"]
    MC --> DG["Local grounding, identities, vectors, hashes"]
    DG --> F["Immutable Mumbrane generations"]
    P["User prompt"] --> PC["MiniMax-M3 prompt proposal"]
    PC --> PB["Validated boundary + temporary prompt Mumbranes"]
    F --> RF["Pinned request field / minimap"]
    PB --> RF
    RF --> LO["Root-conditioned latent optimization"]
    LO --> OV["Independent oracle + canonical result"]
    OV --> MD["MiniMax-M3 constrained decoder"]
    MD --> OA["Local output audit"]
    OA --> R["Response or canonical fallback"]
```

## 2. Root law and the Mumbrane levels

RootProgram is immutable law for one field lineage. Its hash binds the model and
endpoint, encoder manifest, dimensions, thresholds, energy and optimizer
settings, compiler allowlists, frontier policy, behavior catalog, and minimap
policy. A workspace cannot mix incompatible Root/compiler fingerprints.
Earlier v1–v6 artifacts remain inspectable and replayable but cannot mutate as
Root v7 artifacts.

| Level | Scope | Purpose |
| --- | --- | --- |
| Root | field lineage | Topology, limits, energy, validation, and execution law; never factual evidence. |
| Primary | tenant and reality | Foundational persistent evidence; the only tier allowed to hold behavioral policies. |
| Weight | tenant and reality | Persistent reusable factual knowledge. |
| Secondary | tenant, reality, and session | Validated explicit user assertions and preferences. |
| Prompt Mumbrane | one request | Authority-zero start/goal boundary condition; never evidence or persistence. |
| Assistant transcript | one completed turn | Authority-zero record; never a source or generation member. |

| Root v7 limit | Value |
| --- | ---: |
| Persistent field capacity | 10,000 Mumbranes |
| Encoder dimension | 384 |
| Directional slots per band | 8 |
| Local optimization depth | 4 phases |
| Frontier iterations | 8 |
| Global unique-path limit | 32 Mumbranes / hops |
| Minimap active-window limit | 32 Mumbranes |
| Compiler batch size | 8 segments |
| Structural confidence threshold | 0.90 |
| Branching | unique continuation; otherwise abstain |

The 10,000-Mumbrane field limit is capacity, not a dense-attention or
activation budget. The 32-Mumbrane active-window limit is the maximum number
loaded into one optimization window.

## 3. Document compilation

### Source envelope and segmentation

SourceEnvelope binds immutable UTF-8 bytes, source hash, tenant, reality,
source ID, tier, authority, scope, optional validity interval, and Secondary
session ownership. A behavioral-policy source must be Primary; Secondary must
be session-bound.

Segment-v1 deterministically splits paragraph/newline and sentence-ending
boundaries while preserving exact character and UTF-8 byte offsets. Segments
are capped at 2,048 characters. Forced splits retain a 256-character overlap.
The source archive is written before a provider call.

### Compact MiniMax boundary: segment-semantic-v4

MiniMax receives batches of at most eight fixed segment texts. It receives no
segment IDs, offsets, neighbor spans, hashes, vectors, authority, persistence,
field state, optimizer state, or answers. It must return one positional result
per input segment. Position is the only association.

Each result is either an empty relation list or relations containing only:

- exact inbound and outbound text;
- exact inbound and outbound identity-candidate text;
- relation family, polarity, modality, quotation, structural confidence, and
  ambiguity.

The strict schema rejects unknown fields. Missing, extra, reordered,
malformed, or truncated positional results fail closed. One repair call per
batch receives the same immutable input plus compact validation codes; it may
not redefine segment boundaries or association.

### Local construction and opaque preservation

Local code determines segment and occurrence IDs; character and byte offsets;
exact occurrence enumeration; ambiguity; endpoint identity keys; vector
encoding/projection; masks; row placement; hashes; authority; scope; time;
tenant/reality/session; persistence; opaque coverage; and diagnostics.

Endpoint identity derives from exact grounded identity text, the Root hash, and
the frozen projection revision. A route requires exact equality between an
outbound and inbound identity key. Vector similarity is only a later score and
Root gate; it cannot create a factual edge by itself.

If semantics cannot be safely grounded, content remains as opaque coverage with
no directional authority. Partially compiled sources may publish, but only
grounded confidence-qualified directional slots can support an answer. Provider
transport failures are sealed and resumable, never treated as successful
ingestion transactions.

## 4. Mumbranes, immutable generations, and open-world topology

A VectorMumbrane carries a source-grounded segment, content row,
inbound/outbound/context slots, authority and confidence, compiler evidence and
sidecar hashes, Mumbrane hash, and aligned endpoint identity text/keys.
Occupied vector rows are finite normalized float32; unused rows are zero.
Direction is structural: reversal changes endpoint band placement and
request-time connectivity.

The field combines content-addressed filesystem artifacts with SQLite catalog
state. Artifacts include source bytes, compiler audits, manifests, vector
sidecars, generation manifests, results, and response caches. SQLite tracks
Root/generation, source lifecycle, memberships, transactions, turns, session
evidence, checkpoints, results, and transcripts.

Publication stages artifacts, reloads and validates hashes/shapes/spans/norms,
moves content-addressed files into place, and atomically switches the active
generation. Failed publication preserves the previous generation. An append
never rewrites a parent source, sidecar, manifest, or Mumbrane hash. Retraction
writes a tombstone generation; clearing a session removes only its Secondary
influence.

Compatibility edges are not persisted. An unmatched endpoint is valid. A later
append may create a request-time route through an exact matching identity while
the older source remains byte-identical. Posting indexes are navigation
metadata, not factual evidence or stored compatibility decisions.

## 5. Conversational execution

ParasiteRuntime.ask() reserves a persistent turn. Repeating the same request ID
and prompt returns the stored result; changed content under the same ID returns
IDEMPOTENCY_CONFLICT.

~~~
reserved
  -> prompt_compiled
  -> optional secondary_committed
  -> field_pinned
  -> frontier_N_checkpointed (zero or more)
  -> optimized
  -> verified
  -> rendered | fallback
  -> completed
~~~

1. MiniMax proposes prompt boundaries, intent, scope/time, and presentation;
   local validation creates a PromptBoundary.
2. Only independently validated explicit assertions/preferences are eligible
   as Secondary evidence. Questions, quotations, hypotheticals, ordinary prompt
   wording, prompt rows, and assistant text are not evidence.
3. Valid Secondary evidence is committed before generation pinning. A later
   answer abstention does not roll back a separately valid assertion.
4. Start/goal PromptMumbrane rows are authority zero and aligned against exact
   stored endpoint text. Zero matches return PROMPT_IDENTITY_UNRESOLVED;
   multiple matches return PROMPT_IDENTITY_AMBIGUOUS.
5. RequestField binds generation, evidence IDs, prompt rows, identity
   fingerprint, Secondary counts, and any policy-decision hash.
6. Optimization and independent verification precede any factual rendering.
7. The answer is archived and its assistant transcript is stored with authority
   zero.

## 6. Minimap navigation and frontier continuation

The Root v7 minimap stores generation-bound inbound/outbound identity posting
blocks. A RequestMinimap is built by exact forward traversal from prompt start
and backward traversal from goal. It contains active Mumbrane IDs, transitions,
inclusion reasons, an ExclusionCertificate, and InferenceWorkCounters.

The exclusion certificate records visited posting blocks, excluded count,
boundary keys, and unresolved exclusions. Inactive Mumbranes do not support an
answer, but must have a valid exclusion proof rather than being silently
ignored. The counters record posting visits, metadata/vector loads, transition,
optimizer, and oracle evaluations so scaling is measured as reachable topology
work rather than wall-clock time alone.

The continuation law is narrow:

~~~
prompt identity -> exact postings -> one unique Mumbrane per phase
-> four-phase local window -> verified checkpoint -> next identity
-> at most eight windows -> goal or safe abstention
~~~

If a goal is reachable locally, the window uses the original goal; otherwise
the terminal outbound identity becomes the next temporary boundary. A completed
window seals discrete IDs, identities, generation, problem/optimizer/oracle
hashes, energy, and margin. It never persists vectors, activations, or evidence.
A terminal checkpoint resumes global verification and decode rather than
attempting a ninth window.

| Condition | Outcome |
| --- | --- |
| Goal within 32 unique Mumbranes | candidate path |
| No next exact route | FRONTIER_EXHAUSTED |
| More than eight windows | PATH_LIMIT_EXCEEDED |
| Competing continuation | FRONTIER_BRANCHING_UNSUPPORTED |
| Repeated Mumbrane | UNSUPPORTED_CYCLE |
| Local optimizer/oracle mismatch | FRONTIER_WINDOW_DISAGREEMENT |

### Current integration boundary

The sparse MinimapFieldStore / execute_minimap path is **offline_verified** for
1K, 5K, and 10K synthetic fields and 1–32-hop paths. The ordinary
conversational ParasiteRuntime is **verified_live** on the synthetic
32-Mumbrane chain. A complete live conversation through a 10K sparse minimap
has not yet been demonstrated. These are separate claims.

## 7. Optimization and independent verification

Each materialized FlowProblem uses Root-owned prompt relevance, compatibility,
length, incompatibility, confidence/authority, and applicable
context/polarity/scope/time terms. The local optimizer initializes one simplex
activation per phase deterministically, follows its analytic gradient, projects
onto the simplex, uses deterministic backtracking, and makes four restarts.
Accepted steps cannot raise energy. It stops at tolerance or 48 accepted steps;
discrete ties use stable Mumbrane hashes. Optimizer state is never evidence.

The verifier does not receive optimizer activations as authority. It reloads
Root, generation, prompt, public vectors, identities, and request data;
rebuilds compatibility; and computes best/runner-up layered paths with dynamic
programming. It rejects paths where the best or runner-up repeats a Mumbrane;
it does not claim a general simple-path solver.

For every accepted frontier result, it requires local optimizer/oracle
agreement, assembled/global path agreement, the Root margin, terminal-goal
grounding, causal support under removal, valid source spans, and deterministic
CanonicalGroundedResult construction. This result is factual authority before
decoding.

## 8. Constrained decoding, policy, replay, and operations

The decoder receives only verified claim/realization IDs, exact evidence IDs,
supporting excerpts, tensions, disposition, and disclosure/presentation rules.
It cannot add arbitrary facts. Local audit requires exact disposition, known
claims, matching realizations/evidence, no duplicates, required claims, and
required tension disclosure. Transport, model, schema, cache, or audit failure
returns canonical-fallback/1 from the same verified result without rerunning
reasoning.

An abstention means the factual/policy pipeline did not authorize an answer. A
decoder fallback means the canonical result exists, but MiniMax rendering did
not pass audit.

Primary-only PolicyMumbrane records can govern answer, clarification,
abstention, decline, citation, uncertainty, and presentation. They never
create factual paths, compatibility, factual claims, or evidence. Root v7
carries the policy catalog, but the current runtime activates policy evaluation
specifically for Root v5. Root v7 policy execution is therefore inherited
contract/data, not verified_live active v7 behavior.

Sources, compiler batches, manifests, sidecars, generations, prompts,
checkpoints, results, and responses can be replayed locally without new
provider calls. .env supports MINIMAX_API_KEY and is ignored by git. Audits are
credential-free and qualification scans artifacts for the key.

ParasiteRuntime.open() exposes init, ingest, ask, retract, clear_session,
inspect, verify, replay, and close. The local CLI mirrors these operations plus
chat. Exit 0 is successful execution including decoder fallback; 2 is validated
abstention/clarification; 64 caller error; 65 integrity failure; 69 provider
failure without a canonical result.

## 9. Scaling position and deferred work

| Quantity | Root v7 role | Current evidence |
| --- | --- | --- |
| Persistent width | Stored field capacity | 10K offline minimap matrix |
| Active width | Local vector window | Maximum 32 Mumbranes |
| Local depth | Latent phases per window | 4 phases |
| Continuation | Checkpointed windows | 8 windows |
| Global path | Unique selected Mumbranes | 32-hop live synthetic chain |

The intended scaling law is that exact identity postings expose only
route-relevant Mumbranes, avoiding dense computation over the whole field. The
v7 synthetic matrix showed unchanged results under irrelevant growth from 32 to
10,000 with work tracked through posting/vector counters.

**Deferred:** live 10K conversations, 100K/1M fields, 128/5K-hop paths,
bounded branch search, distributed posting blocks, production serving, and
general unrestricted-document semantic reliability. Root v7 is a
live-qualified bounded candidate, not an unlimited reasoning engine.

## Related documents and command

- [Earlier Parasite v1 implementation specification](parasite-v1-implementation.md)
- [Scaling laws](scaling-laws.md)
- [Normative runtime pipeline](runtime-pipeline.md)
- [Parasite v1 README](../../Parasite-v1/README.md)

~~~
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1.benchmark \
  --workspace workspaces/parasite-v1-benchmarks/minimap-v7-full \
  minimap-3lane --profile full --authorize-cost
~~~

After the deterministic prerequisite is sealed, an interrupted live run resumes
in the same workspace with --live-only --authorize-cost.
