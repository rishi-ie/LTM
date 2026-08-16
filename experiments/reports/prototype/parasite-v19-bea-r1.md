# Parasite v19 BEA qualification r1

> **Status:** passed at the frozen bounded prototype boundary
>
> **Architecture:** Proposed LTM-ARCH-1.5; does not supersede LTM-ARCH-1.4
>
> **Recorded:** 2026-08-16

The provider-free `parasite-v19-bea-qualification/1` panel passed with:

| Metric | Result |
|---|---:|
| Cases | 4 |
| Exact disposition agreement | 1.00 |
| Accepted precision | 1.00 |
| Incorrect accepted results | 0 |
| Optimizer/verifier agreement | 1.00 |
| Provider-free replay agreement | 1.00 |
| Accepted objective increases | 0 |
| Persistent generation unchanged by requests | yes |
| Trainable reasoning parameters | 0 |

The frozen cases exercise compositional inference, explicit tension, competing alternatives
and an unsupported request. The complete automated v19 suite additionally covers direct
support, source normalization, missing conjunction premises, scope/time masks, cycles,
tamper rejection, atomic publication failure, retraction, opaque evidence, deterministic
decoder fallback and clarification without a language bridge.

This result validates only controlled NDJSON compilation, structured requests, literal
full-field execution, the two registered factor laws, acyclic depth-20 fields and the frozen
resource limits. It does not validate unrestricted language, retrieval completeness, cycles,
arbitrary scale or fluent model generation.
