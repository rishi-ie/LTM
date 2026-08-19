# Moth Runtime Versioning

Moth versions coexist in one Python package but use separate commands and workspaces.

```text
moth       → Moth 1.0
moth-1.0   → Moth 1.0
moth-1.1   → Moth 1.1
```

Moth 1.0 continues to use `WORKSPACE/moth/`. Moth 1.1 requires `WORKSPACE/moth-v1.1/runtime.json` and keeps the reusable Moth core beneath `WORKSPACE/moth-v1.1/core/`.

Runtime selection is explicit. A 1.1 process verifies its sealed runtime manifest and workspace descriptor before opening the core store. It rejects missing, corrupt, or mismatched descriptors. Moth 1.1 never writes into a legacy Moth 1.0 workspace.

Runtime manifests are available with:

```bash
moth-1.1 runtimes list
moth-1.1 runtimes show 1.0
moth-1.1 runtimes show 1.1
moth-1.1 version
```

The default `moth` alias remains on 1.0. Changing that alias requires a separate release decision after a fresh Moth 1.1 integration qualification.
