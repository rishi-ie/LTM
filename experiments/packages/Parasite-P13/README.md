# P13 — Request-Local Topology and Policy Diagnostic

This isolated experiment tests whether minimally structured sentence records can
support request-local topology discovery and whether the four operational
prompt-policy controls change verified optimization over one immutable field.

It uses fresh generated worlds only. It does not alter Parasite, the 8,192-unit
Python field, or historical evidence. Track C is the topology-discovery lane;
Track D is the policy lane; Track F is an evaluator-supplied ceiling.

Run:

```bash
PYTHONPATH=experiments/packages/Parasite-v0.5.1/src:experiments/packages/Parasite-P13/src python3 -m parasite_p13 run-all --offline
```

The report records accuracy, strict coverage, accepted precision, relation
precision/recall, policy gains, depth-20 performance, replay, and isolation.
