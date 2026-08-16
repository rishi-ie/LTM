# Spec: Parasite v1 Root v18 Open Semantic Latent Field

## Objective

Root v18 turns Parasite into a grounded, open-ended conversational system. Every exact factual
segment is usable semantic field content whether or not MiniMax extracts a relation. The complete
prompt is always an authority-zero query Mumbrane; model annotations are optional. The existing
bounded optimizer assembles one to four semantically relevant, coherent Mumbranes, reasoning
policies alter that energy, an independent oracle verifies the assembly, and a two-call decoder
generates and verifies natural prose using only selected evidence.

Success means arbitrary prose can be retrieved, multiple segments can be synthesized, low-support
questions abstain against a null state, policy energy can causally change selection, replay remains
provider-free, and no provider response is reused.

## Tech Stack and Structure

- Python 3.11, NumPy, SciPy, sentence-transformers, SQLite, pytest, Ruff; no new dependencies.
- `Parasite-v1/src/parasite_v1/`: compiler, contracts, optimizer, verifier, decoder, runtime.
- `Parasite-v1/config/root-v18.json`: immutable Root v18 program.
- `Parasite-v1/tests/`: deterministic contract, optimizer, decoder, runtime, and CLI tests.
- `Parasite-v1/src/parasite_v1/qualify.py`: paid nine-case live release gate.

## Commands

```bash
PYTHONPATH=Parasite-v1/src .venv/bin/python -m pytest -q Parasite-v1/tests
.venv/bin/python -m ruff check Parasite-v1/src Parasite-v1/tests
PYTHONPATH=Parasite-v1/src .venv/bin/python -m parasite_v1.qualify \
  --workspace workspaces/parasite-v1-qualification/v18-open-semantic-r1 \
  v18-open-semantic-live --authorize-cost --repeats 3
./Parasite
```

## Interfaces and Data Flow

- `PromptBoundary.semantic_spans` carries optional exact MiniMax annotations.
- `PromptMumbrane.kind` adds `query` and `annotation`; old Root kinds remain valid.
- Root v18 always creates one full-text query Mumbrane. Annotation failure is audited and ignored.
- All factual `LoadedMumbrane` rows passing scope/time isolation are eligible in v18. Exact content
  has unit semantic confidence; relation confidence affects only optional relation compatibility.
- Root v18 reuses `FlowProblem` and `OptimizationResult`. Start and goal relevance are the same
  semantic relevance vector; compatibility is the maximum of content cosine and verified relation
  compatibility. The zero-energy null state joins the runner-up acceptance comparison.
- Selected exact segments become canonical claims. The v18 draft tool returns evidence-linked
  sentences; a second verification tool approves or rejects every sentence without rewriting it.
  Only wholly approved drafts render. Failure returns exact selected excerpts.

Code follows the existing immutable dataclass, canonical hashing, atomic JSON, and revision-branch
style. Example:

```python
relevance = max_cosine(query_vectors, item.content[None, :])
compatibility = max(content_cosine(source, target), relation_compatibility(source, target))
```

## Testing Strategy

- Unit tests prove arbitrary and opaque content eligibility, mandatory query Mumbranes, optional
  annotations, semantic coherence, null abstention, policy reversal, exact oracle agreement, draft
  validation, verifier rejection fallback, replay, restart, and absence of response caches.
- Existing v1-v17 tests remain unchanged except version/default-workspace expectations.
- The live gate runs relational policy causality, relation-free prose retrieval, and two-Mumbrane
  synthesis three times each. All nine cases, grounding verification, replay, cache/leak checks,
  and policy attribution must pass.

## Boundaries

- Always: preserve exact source/provenance, isolation, immutable generations, no response reuse,
  independent optimizer verification, and evidence-linked generation.
- Ask first: dependencies, database migrations, in-place v17 workspace changes, pretrained-knowledge
  answers, or dense full-field activation.
- Never: treat annotations as evidence, exclude content because relation extraction failed, allow
  decoder evidence outside the selected assembly, store credentials, or mutate v17 artifacts.

## Implementation Tasks

1. Add the v18 Root/contracts/compiler query representation; verify contract/compiler tests.
2. Add semantic problem construction, null acceptance, independent rebuild, and exact claims; verify
   optimizer/verifier/runtime tests.
3. Add two-call grounded generation and immutable audits; verify decoder/runtime tests.
4. Add v18 bootstrap, documentation, live qualification, run the full suite/lint, then run the paid
   nine-case gate in a fresh workspace.

## Success Criteria

- Every deterministic factual segment is optimizable regardless of relation status.
- The full exact prompt always contributes a query vector.
- The optimizer and oracle select the same 1-4 Mumbrane assembly or both choose the null state.
- Policies contribute recorded nonzero energy and can reverse equal semantic candidates.
- Generated sentences use only selected evidence and all pass the separate verifier.
- Fresh `./Parasite` uses Root v18; Root v17 remains loadable and replayable.
- All offline tests and Ruff pass; the nine-case live gate passes with zero cache artifacts and leaks.

## Open Questions

None. The user approved grounded generation, bounded semantic assembly, full prompt plus optional
annotations, null-state abstention, a new default v18 workspace, and the three-behavior live gate.
