# Spec: Parasite 0.2 Root-Driven Local Runtime

## Objective

Promote the qualified F1–F9 experimental boundaries into one local, runnable
Parasite 0.2 release without altering the preserved experiment packages. The
release exposes a four-tier Root-driven reality runtime, controlled
conversation, bounded natural-language mediation, and explicitly confirmed
local planning/tool actions. It is a bounded local system, not a claim of
unrestricted language understanding, autonomous action, consciousness, or
general intelligence.

The release has two explicit capability profiles:

- `local-conversation` is the default. It enables Root/Primary/Weight/
  Secondary composition and conversational state, but no plans or tools.
- `local-agent` enables the separately confirmed planning and closed-tool
  boundaries in addition to `local-conversation`.

## Commands

```bash
python -m parasite init --root root.json --primary primary.json --workspace var/v02
python -m parasite turn --input turn.json --workspace var/v02
python -m parasite controlled --input turn.json --workspace var/v02
python -m parasite inspect --session session-a --workspace var/v02
python -m parasite verify --workspace var/v02
python -m parasite legacy init --state workspaces/archive/parasite-0.2 --config archive/parasite-0.2/config/runtime-v1.json
python -m parasite legacy export-v01 --state workspaces/archive/parasite-0.2 --output backup.json
python -m parasite import-v01 --input backup.json --workspace var/v02
```

All action and planning commands are unavailable unless the active profile is
`local-agent`; they retain their separate explicit confirmation boundaries.

## Project Structure

```text
archive/parasite-0.2/src/parasite/
  v02/          Root-driven canonical release modules
  legacy.py     v0.1 command compatibility and export
  migration.py  explicit v0.1-to-v0.2 import boundary
  __main__.py   public command routing
docs/architecture/
  architecture-lock-v2.md  normative LTM-ARCH-1.4 lock
docs/experiments/          immutable F1–F9 evidence index and ledger
```

The `src/ltm_four_level_f*` packages remain historical evidence. The
canonical runtime must not import them at runtime.

## Code Style

Use deterministic, JSON-serializable state and explicit fail-closed checks.

```python
if profile not in CAPABILITY_PROFILES:
    raise ValueError("PROFILE_UNKNOWN")
if operation == "tool" and not capabilities["tools"]:
    raise ValueError("PROFILE_TOOLS_DISABLED")
```

Public state changes are content-addressed, atomic, and attributable. Opaque
claim text is never interpreted as executable code.

## Validation Strategy

No new release-specific test suite is introduced by this promotion. Existing
F1–F9 and canonical validations remain the validation authority. During the
release update, run the existing focused canonical and F9 validation commands,
package compilation, JSON validation, and `git diff --check`; do not modify
historical evidence to manufacture a green result.

## Boundaries

- Always: preserve F1–F9, verify explicit scopes and confirmation tokens,
  keep default profile tool-free, and record release provenance.
- Ask first: add dependencies, change external interfaces incompatibly, delete
  user data, or alter the historical experimental evidence.
- Never: execute arbitrary code or shell commands through the product,
  auto-promote observations to Weight, auto-confirm actions, or claim F6
  reliability beyond its recorded qualification.

## Success Criteria

- `parasite` reports version `0.2.0` and defaults to `local-conversation`.
- The canonical code has no runtime imports of `ltm_four_level_f*`.
- Root, Primary, Weight, Secondary, and profile state persist in one canonical
  workspace and are inspectable and verifiable.
- The legacy v0.1 commands are only reachable through `parasite legacy`.
- v0.1 import requires an explicit export artifact and is atomic.
- LTM-ARCH-1.4 is the normative release lock; 1.3 remains historical.

## Open Questions

None for this promotion. Broader language coverage, tool expansion, and
unbounded planning remain future work rather than release blockers.
