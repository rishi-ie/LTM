# MOTH-Q1 status

`MOTH-Q1` is implemented as a sealed-panel runner but has not been classified. A fresh evaluator
panel has not been released, so neither a pass nor a semantic failure is claimed.

Implementation verification completed on 2026-08-18:

- Moth focused suite: 17/17 passed.
- Parasite runtime regression suite: 165/165 passed; the loopback panel test required normal
  loopback permission unavailable in the file/network sandbox and passed when run with that
  permission.
- Ruff: passed with no findings.
- Actual local BGE compile: passed offline.
- Registered 254-token windows, 64-token overlap, and deterministic ownership: passed on an
  828-WordPiece actual-BGE sentence (four windows, 1,024-dimensional rows).
- Fresh-process request execution: passed without loading BGE.
- Parasite v19 equilibrium and independent verification: passed.
- Generic `passes/fails` contradiction: selected `unknown` with exact opposing evidence.
- Provider-free replay: byte-identical stored response and certificate identity.

The runtime is therefore implemented and preflight-tested, but remains experimental until an
independently authored 240-case/240-control blind panel is frozen and run exactly once.
