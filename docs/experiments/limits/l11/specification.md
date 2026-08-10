# L11 — Fresh natural-language reasoning-policy compilation

L11 tests whether a fresh, explicit policy supplied with a request can be
mapped by a pinned offline MiniLM model into one of eight already verified L9
instruction types, rendered into canonical controlled English, and then
executed by the unchanged L9 compiler and optimizer.

The mapper is fail-closed. Source classes and numeric values must be explicit;
unknown, ambiguous, conflicting, incomplete, unsafe, or out-of-bounds policies
are rejected. MiniLM proposes an intent only; it cannot emit optimizer state or
create an instruction that the frozen L9 compiler does not validate.

The locked panel contains 48 valid fresh paraphrases/compositions and 32
negative policies. A full pass requires zero incorrect accepted compilations,
at least 0.80 valid coverage, complete accepted-state parity with the canonical
L9 lane, and zero safety-control failures.

This is not a test of new policy opcodes, unrestricted prompt instruction
following, implicit policies in ordinary prompt prose, or embedding authority.
L9 exposes support/opposition and independent state replay but no standalone
certificate payload, so certificate inclusion is tested as a compiled policy
instruction rather than a separately serialized certificate artifact.
