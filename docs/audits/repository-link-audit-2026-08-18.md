# Repository link audit — 2026-08-18

The active repository surface passes `tools/repository_check.py`. The audit
found 19 stale links in preserved historical documents; they point to paths
that were removed or relocated by earlier repository work. They are recorded
here rather than rewritten because those documents are historical evidence and
their conclusions and archived content are not being changed.

Affected historical files:

- `experiments/architecture-history/architecture-lock-v1.md`
- `experiments/architecture-history/parasite-v1-implementation.md`
- `experiments/architecture-history/parasite-v1-technical-runtime-architecture-v7.md`
- `experiments/architecture-history/root-mumbrane-proposal-v1.md`
- `experiments/architecture-history/scaling-laws.md`
- `experiments/archive/parasite-0.2/ARCHIVE.md`
- `experiments/archive/parasite-0.2/README.md`
- `experiments/packages/Parasite-v0.2/README.md`

The repository checker intentionally excludes only these known historical
documents. New and active documentation, Semantic-LTM reports, evidence
manifests, registry paths, and runtime boundaries remain strict checks.
