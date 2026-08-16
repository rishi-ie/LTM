# G2.15 — Measured Report

- **Status:** `FAILED`
- **Classification:** `G2.15-S — SAFE BUT LOW COVERAGE`
- **Local evidence:** `experiments/packages/Parasite-G2-15/var/g2-15-r12`
- **Source report SHA-256:** `5c5e5188bb110d3febe11f4761a11281b6614cf4b6bcbe45cf874e810db23dee`
- **Verification SHA-256:** `55b456beffe5f56f38341e52496133a9fb03ebb0f0bcc2d00ecdccd86a1ab7f5`

The frozen compiler ran over 4,800 cases, including 800 independently sourced
or adjudicated challenge cases. It used one encoder forward per input, made no
network calls during execution, separated runtime and evaluator processes, and
recorded zero evaluator-gold reads and zero incorrect accepted transactions.

The independent challenge reached `0.345` graph exactness and `0.0` safe
coverage. Accepted precision is reported as `0.0` because there were no accepted
challenge transactions; it must not be interpreted as evidence of unsafe
acceptance. The verifier removed 401 erroneous pre-verification proposals.

This is evidence that fail-closed verification prevented incorrect commits. It
is also decisive negative evidence for raw-text coverage: G2.15 did not compile
the independent challenge at the required rate and is not an adopted compiler.
The earlier `r5` pass did not contain the completed independent boundary and is
superseded by `r12` for the G2.15 conclusion.
