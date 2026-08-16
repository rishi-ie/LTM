# Spec: Parasite Root v17 Reasoning-Policy Energy

## Objective

Root v17 extends the Root v16 full-field uniform-energy pipeline with immutable
reasoning-policy Mumbranes. Applicable policies must causally affect latent path
selection while never becoming factual evidence or authorizing unsupported claims.

Success requires a counterfactual benchmark in which an applicable policy changes
the selected verified path, an irrelevant policy has zero effect, and retraction
restores the baseline result. The default `./parasite` workspace must contain and
report active reasoning-policy Mumbranes.

## Technology and commands

The implementation remains Python 3.11 with NumPy and the existing local encoder.
No dependency is added.

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m pytest -q Parasite-v1/tests
PYTHONPATH=Parasite-v1/src .venv/bin/python -m ruff check Parasite-v1/src Parasite-v1/tests
./parasite
```

## Contracts and data flow

- `reasoning_policy` is a Primary-only source kind, separate from behavioral policy.
- Each exact policy sentence compiles locally into an immutable, source-grounded
  reasoning-policy Mumbrane. Compilation never calls the provider.
- The accepted case-insensitive grammar is:
  - `Prefer primary|weight|secondary evidence by factor N`
  - `Prefer higher-authority evidence by factor N`
  - `Prefer shorter verified paths by factor N`
- A source contains one to four period-separated instructions. Factors are finite and
  bounded to `[1.0, 2.0]`. Unsupported, duplicate, or conflicting instructions fail.
- Every active policy matching the pinned reality and either `global` or prompt scope
  applies. Composition and hashes are canonical and ingestion-order invariant.
- Policy Mumbranes do not enter factual `pin()` membership or decoded evidence paths.
  Their IDs and projection hash are carried by the request field and canonical result.

For factual Mumbrane `i`, Root v17 projects policy bias as:

```text
tier preference:      bias[i] += ln(factor) when the tier matches
authority preference: bias[i] += ln(1 + (factor - 1) * authority[i])
E_policy(path) = -0.25 * sum(bias[i] for i in path)
effective_length_cost = root.length_cost * shorter_path_factor
```

The relaxed optimizer uses the equivalent linear activation term. Policies cannot
create compatibility edges, add prompt relevance, alter evidence, or bypass the
independent oracle. The verifier reconstructs policy terms from sealed raw policies.

## Project structure and style

Contracts remain in `parasite_v1.contracts`, deterministic policy parsing/projection
in `parasite_v1.policy`, orchestration in `parasite_v1.runtime`, and independent replay
in `parasite_v1.verifier`. Use frozen dataclasses, canonical hashes, explicit failure
codes, and existing NumPy array validation patterns.

## Testing strategy

- Compiler tests cover grammar, exact grounding, bounds, conflicts, and stable hashes.
- Field tests cover publication, reload, retraction, integrity, and factual isolation.
- Optimizer tests cover gradient agreement and policy-conditioned path reversal.
- Runtime tests compare identical factual fields with baseline, relevant, irrelevant,
  and retracted policies, requiring optimizer/oracle agreement throughout.
- Existing Root revisions remain replay-compatible and the complete test suite passes.

## Boundaries

- Always preserve factual authorization and independent verification.
- Root v17 gets a new workspace; Root v13 is never migrated or overwritten.
- Behavioral policy remains unchanged.
- Never accept free-form executable directives, provider-generated policy opcodes, or
  policy instructions that directly name an answer, route, or factual conclusion.
