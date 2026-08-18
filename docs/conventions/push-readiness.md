# Push Readiness

This repository deliberately separates tracked architecture/code from local
research assets. Before a push, run:

```bash
.venv/bin/python -m pytest -q runtime/tests
PYTHONPATH=runtime/src:experiments/packages/Parasite-SVF-BEA-0.1/src \
  .venv/bin/python -m pytest -q experiments/packages/Parasite-SVF-BEA-0.1/tests
.venv/bin/python -m ruff check runtime experiments/packages/Parasite-SVF-BEA-0.1
.venv/bin/python -m compileall -q runtime/src experiments/packages/Parasite-SVF-BEA-0.1/src
.venv/bin/python tools/repository_check.py
git diff --check
```

Then inspect the full `git diff` and `git status --ignored`. The repository
check must show a valid experiment registry, matching compact-evidence hashes,
no tracked generated artifacts, no runtime-to-experiment imports, and no
broken links in the active documentation surface. Known historical link
discrepancies are recorded in the [link audit](../audits/repository-link-audit-2026-08-18.md).

Never stage or push `.models`, `.venv*`, `workspaces`, checkpoints, raw suites,
evaluator gold, or vector sidecars. Historical reports and classifications are
evidence records and must not be rewritten to simplify the current narrative.

Large local research artifacts remain in ignored `workspaces/`, model, cache,
and experiment `var/` directories. The compact Semantic-LTM evidence manifests
under `experiments/reports/prototype/*/evidence/` are the pushable archive of
record; restore or rerun of a complete local run is an explicit research
operation and never happens during a push check.

This procedure does not stage, commit, or push anything. Those actions remain
an explicit user review step. For Semantic-LTM, start with the
[research index](../../experiments/semantic-ltm.md), which documents the
portable evidence and the ignored full-run boundary.
