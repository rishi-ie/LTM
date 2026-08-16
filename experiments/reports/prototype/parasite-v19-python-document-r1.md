# Parasite v19 Python technical-document qualification r1

Status: **DEVELOPMENT_ONLY**. This report does not promote Proposed LTM-ARCH-1.5 or supersede
the normative LTM-ARCH-1.4 release lock.

## Frozen evidence history

- Initial monolithic extraction: `DEVELOPMENT_ONLY`; all three strict compilations rejected.
  The write-once scorecard SHA-256 is
  `d970533db1710bbd3acfe60d9f2cfdf62486742e53a5a1bfbd89585c88c6c745`.
- First paragraph-window remediation: `DEVELOPMENT_ONLY`; scorecard SHA-256
  `e6dcdf75261f6e9d44fc227f8b3277d5870b5ab81cfe3f8e729168160239379c`.
- A later paragraph-window cycle was interrupted when the sentence-semantic design replaced
  it. Its partial workspaces are preserved with an interruption manifest.
- Sentence-semantic compiler cycle (`post-fix-2`): `DEVELOPMENT_ONLY`; scorecard SHA-256
  `baf4162ccf6dba11fcae63cf63c7fdb35ed4bd8508e25e85a885a622396943b1`.

## Sentence-semantic primary result

| Gate | Result |
|---|---:|
| Final exact grounding | 1.000000 |
| Accepted atom precision | 0.970588 |
| Accepted atom recall | 0.821429 |
| Accepted factor precision | 0.958333 |
| Accepted factor recall | 0.821429 |
| Semantic repeat agreement | 0.000000 |
| Request-program accuracy | 0.681818 |
| End-to-end accuracy | 0.590909 |
| Optimizer/verifier agreement | 1.000000 |
| Provider-free replay agreement | 0.000000 |

The aggregate replay gate is zero because one of three fresh document compilations failed
with `BEA_LANGUAGE_TOOL_RESPONSE_INVALID`; both successfully compiled runs individually
replayed all stored results provider-free. All questions left their field generation
unchanged. No fenced-code claim was executable, no integrity failure was recorded, and the
artifact scan found no API key.

Because several frozen metrics were below 1.00, qualification stopped after the primary
document. The held-out context-manager document and live invariance variants were not run,
as required by the primary-first gate. No post-result prompt tuning was performed.

## Mechanical qualification

Before the sentence-semantic live call, the full provider-free Parasite suite passed:

- `165 passed`;
- Ruff: passed;
- `git diff --check`: passed.

The simplified bridge therefore has mechanically validated boundaries, but its live semantic
extraction and question interpretation are not qualified. The supported claim remains only a
development prototype; it is not complete arbitrary document understanding.
