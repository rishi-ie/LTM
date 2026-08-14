# Parasite v0.7 — Vector-Mumbrane Field Architecture

## Purpose

Parasite v0.7 is the isolated first prototype of field-grounded conversation.
It does not attempt unrestricted world knowledge. It compiles user and document
evidence into persistent vector Mumbranes, activates the relevant part of that
field for each prompt, minimizes a Root-defined energy, and renders only from
the resulting evidence packet.

```text
user turn
  → certified root-vector compilation
  → atomic Secondary persistence
  → exact vector retrieval
  → ephemeral address/mention bridges
  → Root-governed working topology
  → G7 activation optimization
  → latent equilibrium vector
  → authorized evidence packet
  → M3 response or extractive fallback
```

## Four levels

1. **Root** is the always-active law program. It defines the vocabulary,
   compiler contract, visibility, retrieval weights, field limits, optimization
   settings, abstention, and authority rules. Root output is law, not ordinary
   conversational evidence.
2. **Primary** is immutable, globally visible identity and behavior evidence.
   It is compiled during workspace initialization.
3. **Secondary** is session-scoped user evidence. Every non-empty user turn is
   compiled once and committed before response generation. It survives restart
   until the session is explicitly cleared.
4. **Weight** is confirmed global evidence, normally documents. Compilation
   creates a preview; only a valid confirmation makes it retrievable.

Assistant responses are transcript records only. Parasite never compiles or
promotes its own output automatically.

## Compiler and source evidence

The native compiler is `root-vector/1`. It deterministically segments each
source, encodes it with the frozen local MiniLM, and emits immutable
`latent-mumbrane/1` records containing exact grounding, normalized content and
address vectors, carrier and semantic slots, soft Root projections, controls,
relations, identities, and opaque coverage.

Vectors remain in hash-verified `LTMFV1` sidecars. JSON stores only references.
M3 enrichment is best effort and cannot prevent local vector compilation.
Hard symbolic projection remains optional and disabled in the prototype Root.

## Retrieval and working field

The visible catalog for a turn is:

```text
Primary + confirmed Weight + the current session's active Secondary
```

The current source is excluded from historical self-retrieval. Exact NumPy
search scans at most 100,000 Mumbranes and combines content cosine, slot late
interaction, tier authority, and Secondary recency. Canonical tie-breaking,
per-source limits, one-hop validated relation expansion, and a 256-Mumbrane
field limit keep construction deterministic.

Similarity links are derived working-field edges, never stored facts. Every
loaded manifest, sidecar, and vector row is revalidated before use.

Document ingestion may also preserve a bounded trusted address such as a title.
When one visible source explicitly mentions another source's canonical address,
the field deterministically creates an ephemeral `refers_to` bridge between
their Mumbranes. Parenthetical title qualifiers and HTML entities are normalized
for matching. These bridges participate in G7 but are excluded from persistence,
certificates, and source authority.

## Optimization and equilibrium

Each retrieved Mumbrane receives a bounded G7 activation variable. Root-derived
factors encode retrieval support, authority, relations, identity, conflict, and
uncertainty. Existing certified hard topology can enter G6, but soft vector
similarity never becomes hard authority.

G7 minimizes energy with projected gradient descent and deterministic
backtracking. Selected evidence must exceed the Root activation and response
thresholds. Otherwise the disposition is unsupported or conflict.

The optimized latent state is a normalized combination of the query vector and
the activation-weighted evidence centroid. It may be a new geometric point, but
it is derived turn state: it is hashed for replay and never persisted as source
evidence or used alone to authorize a claim.

## Response authority

The evidence packet contains exact excerpts, source IDs, activation values,
conflicts, energy, and all controlling hashes. M3 receives only this packet and
must cite selected Mumbrane IDs sentence by sentence. Local validation rejects
unknown evidence IDs, mismatched dispositions, and unsupported declarative
sentences.

If credentials, transport, tool output, validation, or repair fails, Parasite
returns a deterministic extractive response. Unsupported questions always
abstain or request more evidence; M3 general knowledge is not a fallback.

## Transaction and isolation guarantees

- A turn is compiled and committed before field construction or response.
- Repeating an identical turn ID is idempotent; changing its text is rejected.
- Primary and confirmed Weight are global only within tenant and reality.
- Secondary evidence is isolated by session and survives process restart.
- Session clear deactivates its sources and deletes its transcript.
- Weight confirmation, Root binding, source identity, certificates, manifests,
  sidecars, and row hashes remain fail-closed.
- Response caches contain no API keys or authorization headers.

This instance is a developmental prototype. It enables real terminal use and
benchmark creation, but it does not itself grant formal LTM-I2.3 qualification.
