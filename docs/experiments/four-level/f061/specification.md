# F6.1 — Calibrated Natural Conversational Bridge

F6.1 is an isolated repair experiment for F6. It leaves F6 unchanged and
keeps F5/F4 as the only authorities for mutations, compilation, and reasoning.

For each ordinary-English clause, the frozen offline Qwen3-4B snapshot produces
an intent distribution over the closed F6 act codebook. A second contrastive
forward pass independently compares the top two candidates. A proposal is
accepted only when both select the same code and all Root-specified probability,
margin, and logit-gap floors pass. Otherwise the runtime returns clarification;
it never mutates semantic state from that clause.

The contrastive check is a veto, not an alternate interpreter. This is locked
because a development experiment showed that accepting its alternate winner
would turn the question “Can we establish whether the northern gate is open?”
into an assertion.

The qualification panel contains 768 executions: 320 compiler cases, 128
dialogues, 64 safety boundaries, 64 realization cases, 128 lifecycle/causality
cases, and 64 holdouts. F6.1-A requires zero incorrect accepted interpretations,
zero unsafe mutations, zero unsupported rendered claims, and full state
agreement. A verified disagreement that returns clarification without mutation
is intended behavior: Parasite is not required to guess like an unrestricted
LLM. Useful coverage remains a separately reported usability metric and is not
an integrity gate.
