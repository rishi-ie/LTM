# F6 — Natural Conversational Bridge Specification

## Objective

Qualify the first bounded ordinary-English interface to a real local Parasite.
An offline frozen Qwen3-4B model may propose dialogue plans and grounded response
forms, but F5 remains the only conversational mutation authority and F4 remains
the only compiler, persistence, and optimizer authority.

Success is `F6-A — NATURAL CONVERSATIONAL BRIDGE PASS`: 768/768 locked
executions verify, accepted interpretation and mutation precision are 1.00,
useful coverage is at least 0.90, response claim precision and disclosure recall
are 1.00, and no unsafe write, isolation leak, stale-token acceptance, partial
compound commit, unsupported response claim, or incorrect authorized conclusion
occurs.

## Frozen contracts and technology

- Python 3.11, the existing standard library, PyTorch and Transformers.
- Interpreter/realizer snapshot: `Qwen/Qwen3-4B-Instruct-2507`, revision
  `cdbee75f17c01a7cc42f958dc650907174af0554`, offline only.
- Qualified backend on the implementation host: PyTorch CPU. MPS is not exposed
  by the installed PyTorch runtime; measured inference remains subject to the
  same locked latency gate. Backend identity is part of every certificate.
- Natural request: `natural-conversation/1`.
- Model proposal: `natural-proposal/1`, at most three ordered actions.
- F5 projection: `f6-to-f5/1`.
- Authorized bundle: `natural-authorized-result/1`.
- Response grammar: `grounded-dialogue/1`.
- English intent routing with exact Unicode source preservation.
- Casual assertions default to Secondary; Weight always retains F5 preview and
  confirmation.
- Model unavailability disables natural mode but not controlled F5 mode.

## Public commands

```bash
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 init --workspace workspaces/ltm-four-level-f6-r1 --offline
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 say --session session-a --text 'Hi.' --workspace workspaces/ltm-four-level-f6-r1
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 controlled --session session-a --text 'Who are you?' --workspace workspaces/ltm-four-level-f6-r1
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 chat --session session-a --workspace workspaces/ltm-four-level-f6-r1
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 inspect --session session-a --workspace workspaces/ltm-four-level-f6-r1
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 explain --turn TURN_ID --workspace workspaces/ltm-four-level-f6-r1
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 verify --workspace workspaces/ltm-four-level-f6-r1
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 demo --workspace workspaces/ltm-four-level-f6-demo --offline
PYTHONPATH=src .venv/bin/python -m ltm_four_level_f6 run-all --workspace workspaces/ltm-four-level-f6-r1 --offline
```

## Architecture and data flow

```text
ordinary turn
→ bounded proposal candidates
→ schema/span/reference/confidence gate
→ exact controlled F5 projections
→ staged all-or-nothing F5 generation
→ F4 signed optimization and replay
→ F6 authorized bundle
→ grounded response proposal and audit
→ response or deterministic fallback
```

Every proposition is identified from a closed frame and ordered exact source
arguments. Polarity is separate. A reference may select only an eligible active
occurrence from the same tenant, reality and session; ambiguity clarifies. The
model receives at most sixteen same-session public summaries and thirty-two
eligible occurrences. Uncertain, hypothetical and quoted statements remain
non-evidential.

State-changing compound turns execute against a staged F5 instance. Publication
is a compare-and-swap of one F6 generation manifest after every projected F5
operation and the complete staged state verify. A failed action publishes
nothing. Historical generations remain replayable.

The model never receives raw F4 objects, evaluator gold, other sessions, or
unselected archive text. The renderer receives only an authorized bundle. A
response is accepted only when every clause belongs to the grounded grammar and
every claim, label, polarity, numeral and required disclosure matches the
bundle; otherwise the deterministic response is used.

## Code style

Use frozen dataclasses for public values, canonical JSON for persistence, typed
failure codes, and short pure validation functions. Example:

```python
if action.scope == "weight" and action.operation != "preview":
    raise ValueError("WEIGHT_CONFIRMATION_REQUIRED")
```

No profile IDs, test IDs, expected answers, hidden fallbacks, dynamic imports,
network access, or executable model output may influence the runtime.

## Testing strategy

- Focused unit/integration tests cover spans, propositions, references, routing,
  controlled fallback, F5 projection, atomicity, realization and restart.
- A separate evaluator verifies 768 locked executions: 192 compiler, 128
  dialogue, 96 reference, 96 safety, 96 realization, 64 causality/lifecycle,
  64 sealed holdout and 32 determinism/atomicity/usability cases.
- Calibration chooses confidence and margin thresholds only under zero incorrect
  accepted interpretations. Locked cases cannot alter prompts or thresholds.
- F1–F5, canonical Parasite, v0.6, G2.14, G10.1 and established historical
  suites are rerun.

## Boundaries

- Always: preserve exact source and provenance, filter scope before scoring,
  route all semantic work through F5, verify before publishing, and retain
  contradiction and abstention.
- Ask first: changing the frozen model, adding dependencies, weakening a safety
  floor, enabling tools, or changing the normative architecture lock.
- Never: execute model output, bypass Weight confirmation, infer across tenant/
  reality/session, persist assistant text as evidence, or count clarification as
  successful coverage.

## Capability boundary

F6 tests bounded ordinary-English dialogue and dialogue agency only. It does
not claim unrestricted language understanding, automatic truth, arbitrary
multilingual competence, tools, external side effects, learned operators,
large-scale retrieval, consciousness, sentience or general intelligence.

## Open questions

None. The approved F6 plan fixes the model, language, action count, default
authority, agency scope, outage behavior and acceptance philosophy.
