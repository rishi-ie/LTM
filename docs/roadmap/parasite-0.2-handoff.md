# Parasite 0.2 Engineering Handoff

Updated: 2026-08-13

Branch: `codex/parasite-0.2-release`

Architecture: `LTM-ARCH-1.4`

## Current outcome

The session objective is complete at the bounded prototype level. Parasite can
run as a persistent terminal chatbot using the verified chain:

```text
terminal chat
→ F6.1 calibrated natural proposal bridge
→ F5 controlled conversational authority
→ F4 Root-driven reality compiler and signed field
→ grounded verified response
```

Root, Primary, Weight, and Secondary authority are implemented and exercised.
Natural-language disagreement clarifies without semantic mutation. The default
chat profile has no tool or planning authority.

## Start Parasite

```bash
cd /Users/rishi/work/ltm
git switch codex/parasite-0.2-release

PYTHONPATH=archive/parasite-0.2/src:src .venv/bin/python -m parasite \
  --workspace workspaces/my-parasite \
  chat --session main
```

Inside chat, `/help` lists the terminal commands. `/controlled` remains the
deterministic model-free fallback. The local Qwen3-4B snapshot is present, but
the current Torch environment reports MPS unavailable, so natural turns use
CPU and may take tens of seconds.

## Verified checkpoint

- Canonical interactive chat auto-initializes and persists.
- A real Qwen assertion compiled into session context and the complete state
  verified afterward.
- Focused canonical/F4/F5/F6/F6.1 checks pass.
- The release and experiment evidence are split into explicit commits.
- `.env.local`, models, environments, workspaces, results, and unrelated local
  prototype inventories are ignored. Recovered v0.5.1/v0.5.2 source is kept
  because the registered P9-R3/P13 evidence imports it.

Reproduce the focused check:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=archive/parasite-0.2/src:src \
  .venv/bin/python -m pytest \
  archive/parasite-0.2/tests \
  tests/ltm_four_level_f4 \
  tests/ltm_four_level_f5 \
  tests/ltm_four_level_f6 \
  tests/ltm_four_level_f61 -q

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=archive/parasite-0.2/src:src \
  .venv/bin/python -m compileall -q archive/parasite-0.2/src/parasite

git diff --check
```

## Known engineering debt

The terminal entrypoint is canonical, but its chat implementation currently
imports the qualified `ltm_four_level_f61` stack from the preserved experiment
packages. This is the intentional shortest path to a usable prototype, not the
final packaging boundary.

The next engineering milestone is to port F4/F5/F6.1 into canonical
`archive/parasite-0.2/src/parasite/` modules without changing behavior, then remove every
runtime import of `ltm_four_level_f*`. Preserve the existing tests as parity
oracles during that move.

Other known limits:

- CPU natural inference is slow until MPS is repaired or a qualified smaller
  model is introduced.
- The REPL is intentionally simple; it is not a full-screen TUI.
- Natural language is bounded by the F6.1 act/frame vocabulary.
- Exact Weight confirmation exists in F5, but the REPL still needs dedicated
  `/pending`, `/confirm`, and `/cancel` convenience commands.
- F7 tools and F8 plans remain experimental and are not wired into the default
  canonical chat profile.
- Large-field retrieval, cyclic optimization, unrestricted language, network
  actions, shell execution, autonomous goals, consciousness, and AGI are not
  established.

## Recommended next-session order

1. Canonicalize F4 reality compilation and generation persistence.
2. Canonicalize F5 controlled mutation, Weight confirmation, and explanation.
3. Canonicalize F6.1 model/gate/reference/realization modules and remove the
   experiment imports from `parasite.v02.chat`.
4. Add `/pending`, `/confirm`, and `/cancel`, plus a real persisted dialogue
   acceptance script.
5. Repair or replace the local MPS Torch environment and measure latency.
6. Only then integrate F7/F8 behind the explicit `local-agent` profile.

Do not start another architecture experiment before completing steps 1–4;
the immediate gap is product consolidation, not a missing conceptual layer.

## Evidence map

- Normative architecture: `architecture/architecture-lock-v2.md`
- Historical product usage: `archive/parasite-0.2/README.md`
- Session evidence: `experiments/packages/Parasite-v0.6/session.md`
- F-series registry: `experiments/reports/registry.json`
- F1–F9 specifications/reports: `experiments/reports/four-level/`
- Archived chat entrypoint: `archive/parasite-0.2/src/parasite/v02/chat.py`
