# Migrating Sources to Moth 1.1

Moth 1.1 does not mutate or upgrade a Moth 1.0 workspace. Initialize a new workspace and explicitly re-import active persistent sources:

```bash
moth-1.1 --workspace workspaces/moth-next init \
  --model .models/bge-large-en-v1.5

moth-1.1 --workspace workspaces/moth-next import-sources \
  --from-workspace workspaces/moth-main
```

The import reads active source envelopes and original source text, recompiles them under the Moth 1.1 compiler root, and publishes new content-addressed artifacts.

It does not copy:

- Session overlays or forgotten turns.
- Previous answers or authorizations.
- BEA fields, requests, or certificates.
- Renderer audits.
- Active pointers or tombstones.

Keep the Moth 1.0 workspace until all required sources and workflows have been checked in 1.1. Rollback consists of continuing to use `moth` or `moth-1.0` with the untouched 1.0 workspace.
