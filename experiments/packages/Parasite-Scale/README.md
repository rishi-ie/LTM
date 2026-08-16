# Parasite S-Series

Local, write-once scaling-law measurements for the frozen Parasite runtimes.

```bash
.venv/bin/python -m pip install -e ./Parasite-Scale
.venv/bin/python -m parasite_scale build --instance S6 --workspace experiments/packages/Parasite-Scale/var/s06-r1
.venv/bin/python -m parasite_scale run --instance S6 --workspace experiments/packages/Parasite-Scale/var/s06-r1 --offline
```

`S1` through `S15` measure one dimension each; `S16` records the compact
universal surface. Results are local observed laws, never unlimited-capacity
claims.
