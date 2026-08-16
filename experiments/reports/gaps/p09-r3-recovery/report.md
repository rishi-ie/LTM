# P9-R3 Recovery — v0.5.1 Signed-Energy Optimizer

**Status:** `P9-R3-S — safe development result; canonical restoration blocked`

This report records the fresh reconstruction run. It does not rewrite the
historical P9-R2 result and does not authorize a complete Parasite promotion.

## Measured recovery run

The reconstructed package executed 324 generated cases (9 family labels × 12
depths × 3 variants) with an independent replay:

| Measure | Result |
| --- | ---: |
| Cases | 324 |
| Runtime/reference disposition agreement | 1.00 |
| Reconstructed source/oracle parity on current 324 cases | 324/324 |
| Atom-state agreement | 1.00 |
| Objective agreement | 1.00 |
| Family-labelled safe depth | 256 |
| Linear 512-hop result | pass |
| Linear 768-hop result | pass |
| Linear 1,024-hop result | pass |
| Accepted objective increases | 0 |

The run is a bounded implementation smoke/replay result. The current
reconstructed corpus builder does not yet reproduce the historical P9 family
constructors: its family-labelled cases share the same linear-chain topology.
Therefore the table cannot authorize the stronger claim that conjunction,
disjunction, exceptions, identity, convergence, competing evidence and mixed
topologies each independently reach 256 hops.

## Canonical decision

Canonical promotion is **not authorized** by this run. The existing canonical
optimizer remains the default profile. The recovered signed profile is retained
as an isolated candidate and compatibility adapter.

The missing decisive evidence is:

1. bytecode-to-source behavioral equivalence on the original constructors and
   all recovered operator semantics;
2. independently reconstructed, genuinely distinct P9 family generators;
3. exact historical controls and certificate comparisons;
4. canonical signed-factor serialization and replay against the real field
   store without changing the existing default profile.

## Scope

The result supports only that the reconstructed implementation can propagate a
simple acyclic signed chain to 1,024 hops under independent replay. It does not
establish real-document compilation, raw-text reasoning, unrestricted policy
control, cyclic reasoning, or full end-to-end Parasite capability.
