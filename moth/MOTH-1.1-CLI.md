# Moth 1.1 CLI

## Install

```bash
.venv/bin/python -m pip install --no-build-isolation --no-deps -e moth
```

## Initialize

```bash
moth-1.1 --workspace workspaces/research-main init \
  --model .models/bge-large-en-v1.5
```

## Compile persistent evidence

```bash
moth-1.1 --workspace workspaces/research-main compile \
  --source-id project-status \
  --text "Project Aurora is approved. If Project Aurora is approved, then Release Nova is ready." \
  --tier primary \
  --scope global
```

## Ask

```bash
moth-1.1 --workspace workspaces/research-main ask \
  --dimension general-reasoning-v1 \
  --request-id readiness-1 \
  --text "Is Release Nova ready?" \
  --no-minimax \
  --explain
```

Use `software-review-v1` to call the preserved Moth 1.0 review path.

## Chat

```bash
moth-1.1 --workspace workspaces/research-main chat --no-minimax
```

Important chat commands:

```text
/dimension use general-reasoning-v1
/dimension use software-review-v1
/state
/why
/evidence
/turns
/forget TURN_HASH
/verify
/exit
```

## Inspect and replay

```bash
moth-1.1 --workspace workspaces/research-main state --result RESULT_HASH
moth-1.1 --workspace workspaces/research-main trace --result RESULT_HASH
moth-1.1 --workspace workspaces/research-main evidence --result RESULT_HASH
moth-1.1 --workspace workspaces/research-main verify
moth-1.1 --workspace workspaces/research-main replay --result RESULT_HASH
```

## Regression panel

```bash
moth-1.1 --workspace workspaces/research-main qualify \
  --panel experiments/qualification-panels/moth-grq-3-blind.json
```

This command is a promotion regression against existing evidence. It is not a new blind qualification.
