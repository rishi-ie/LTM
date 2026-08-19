# Moth

Moth now ships side-by-side runtime commands:

```text
moth / moth-1.0   original software-review runtime
moth-1.1          additive GRQ3 signed-proposition runtime
```

The default `moth` command remains 1.0. See `MOTH-RUNTIME-1.1.md` and `MOTH-1.1-CLI.md` for the
version-pinned general-reasoning runtime.

Moth is the bounded conversational runtime for Semantic-LTM Architecture 1.2. It compiles
natural-language evidence into immutable, uncompressed contextual-token fields; grounds only
registered runtime dimensions; sends every categorical decision candidate through unchanged
Parasite v19; independently verifies the result; and then renders the authorized latent state.

MiniMax is output-only. It cannot compile evidence, ground a question, bind an object, alter a
dimension, select a decision, or enter the field. A deterministic renderer is always available.

## Install and initialize

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e runtime -e moth
moth --workspace workspaces/moth-main init \
  --root moth/config/moth-root-v1.json \
  --model .models/bge-large-en-v1.5
```

## Compile and ask

```bash
moth --workspace workspaces/moth-main compile \
  --source-id review-evidence --tier primary --scope project-alpha \
  --text 'Change Aurora requires Requirement R7. Change Aurora satisfies Requirement R7. Test T7 tests Change Aurora. Test T7 passes.'

moth --workspace workspaces/moth-main ask \
  --session project-alpha --dimension software-review-v1 \
  --request-id review-001 --no-minimax \
  --text 'Should we approve Change Aurora?'
```

## Live conversation

```bash
moth --workspace workspaces/moth-main chat --session project-alpha
```

User statements compile into an immutable session overlay. Questions are request-only. Assistant
and renderer output never become evidence. Use `moth promote` to make a user turn persistent and
`moth session forget` to publish an overlay excluding a turn.

## Inspectability

Use `moth dimensions show`, `moth dimensions grounded`, `moth field`, `moth state`, `moth trace`,
`moth evidence`, `moth verify`, and `moth replay`. Public traces are grounded factor lineages, not
private free-form chain of thought.

## Bounded envelope

Moth v1 accepts only registered predicate and question constructions with explicit named objects.
It does not resolve pronouns, aliases, implicit premises, arbitrary natural-language programs, or
world knowledge. Moth remains experimental until a frozen `MOTH-Q1` blind qualification passes.
