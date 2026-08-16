# Parasite-L10

An isolated, zero-parameter probe of whether task-independent benchmark knowledge and bounded reasoning policies causally determine fixed-law equilibria for Boolean evaluation, shuffled-object tracking, and logical deduction.

Run the generated locked probe:

```bash
.venv/bin/python -m pip install -e ./Parasite-L10
.venv/bin/python -m parasite_l10 run-all --workspace experiments/packages/Parasite-L10/var/l10-r1 --offline
```

`run-all` measures the generated depth-1–20 suite. Official BBH ingestion is intentionally kept as a separate pinned-data stage; it is not silently represented as completed until the seven source files are present and hashed.
