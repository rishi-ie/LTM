# Parasite-L9

Isolated compositional reasoning-policy equilibrium experiment. L9 uses a
bounded controlled-English policy compiler, signed positive/negative literals,
zero-parameter synchronous satisfaction, and a process-separated full-state
oracle. It does not modify Parasite v0.1, L8, or historical experiments.

Run the reduced locked probe with:

```bash
PYTHONPATH=experiments/packages/Parasite-L9/src .venv/bin/python experiments/packages/Parasite-L9/benchmarks/run_l9.py \
  --workspace experiments/packages/Parasite-L9/var/l9-r1 --offline
```
