# RDFQ-1 — Runtime-Dimensional Natural-Language Field Qualification

## Result

**Classification:** `RDFQ-1-B — DIMENSIONAL ENERGY FAILURE`

**First failed gate:** `anchor and profile reconstruction`

RDFQ-1 stopped at its registered first semantic gate. The untouched local
`all-MiniLM-L6-v2` encoder did not give strict positive/negative/neutral separation for all twelve
requested natural-language dimensions. Two dimensions passed and ten failed. Under the fail-fast
protocol, calibration, preflight, implementation freeze, blind-panel release, BEA lowering and
qualification were not authorized.

This is a semantic failure, not an execution or integrity failure. The independent anchor verifier
reconstructed the same scores within the `1e-10` tolerance, the existing SVF A01–A12 mechanical
checks passed, the full package regression suite passed, model hashes matched, and no network or
request-time model call occurred.

## Registered arithmetic correction

The preregistered anchor counts contained an arithmetic error. The per-dimension requirements imply:

```text
12 semantic dimensions × 16 anchors × 3 classes = 576
6 operator dimensions × 32 anchors × 3 classes = 576
total                                              = 1,152
```

The implementation preserved the stated per-dimension counts and recorded 1,152 anchors before any
freeze or panel release. The original stated total of 832 was not used.

## Anchor-separation results

The registered separation law was:

```text
gap = min(lowest positive score, lowest correctly signed negative score)
      - highest absolute neutral score
pass iff gap >= 0.0001
```

| Dimension | Correct floor | Neutral ceiling | Gap | Result |
| --- | ---: | ---: | ---: | --- |
| amber | `0.069178` | `0.073214` | `-0.004036` | fail |
| archive-cleared | `0.091187` | `0.153744` | `-0.062557` | fail |
| baker | `0.085203` | `0.139195` | `-0.053993` | fail |
| cobalt | `0.085223` | `0.135883` | `-0.050660` | fail |
| greenhouse-cleared | `0.103562` | `0.210199` | `-0.106637` | fail |
| inspected | `0.231405` | `0.094725` | `0.136680` | pass |
| locked | `0.052128` | `0.150197` | `-0.098068` | fail |
| poet | `0.148160` | `0.159034` | `-0.010873` | fail |
| reviewed | `0.215104` | `0.195650` | `0.019454` | pass |
| steward | `0.083747` | `0.200268` | `-0.116521` | fail |
| violet | `0.091684` | `0.176427` | `-0.084743` | fail |
| warden | `0.127483` | `0.158205` | `-0.030722` | fail |

The worst overlap was `steward`, followed by `greenhouse-cleared` and `locked`. Neutral sentences
projected more strongly onto those signed axes than at least one registered positive or negative
anchor. Therefore no threshold could provide both complete coverage and perfect precision.

## Gate table

| Gate | Result |
| --- | ---: |
| Model artifact hashes | `1.00` |
| Anchor corpus count/identity | `1.00` |
| SVF A01–A12 mechanical checks | `1.00` |
| Independent anchor-score reconstruction | `1.00` |
| Anchor and profile reconstruction | `0.1667` (`2/12`) |
| Request-time model calls | `0` |
| Network calls | `0` |
| Blind panel opened | `0` |
| Calibration run | not authorized |
| Public preflight run | not authorized |
| Runtime dimensional topology | not reached |
| BEA integration | not reached |
| Encoder-free replay | not reached |

The full local package suite passed `17/17` tests and lint passed without rewrites. A direct freeze
attempt was rejected with `RDFQ_PROFILE_NOT_QUALIFIED_BLIND_PANEL_MUST_REMAIN_UNOPENED`.

## Frozen identities and resources

- Result identity: `da703bcfe8eea7b1b9f52fb8cb3c9ebc7673fcfad6db3d7b93e21d297de35fcf`
- Result-file SHA-256: `9dcf6d9500f87e017d01d3a8a5f342766ce5556df0c609bd2e6b21ba8406a419`
- Anchor manifest SHA-256: `6a8c96cc95052980eba501d6095ba56ce7e0a0ef79a4999b522491816df1defc`
- Anchor-vector SHA-256: `6e162fabed02c46e2994a4693c428b53d1e553e5bac5a7eba554c610e035537f`
- Separation-score SHA-256: `e30b017200ad17aee1aff2331dbb03316afc30e7dbf9563d5987fcbb633b9955`
- Independent-verification SHA-256: `7b4615f80304769fe9b3a3799038daefec5826ded5d67cba48d753f24f8742ae`
- A01–A12 three-run SHA-256: `35d70a0572d59d1c479d42a165c6e759929412b2c49755fef037309daba675ff`
- Architecture 1.1 SHA-256: `9b79c332fbbccf481f177650d949091485e47a096001a28b6aa8789ebf646348`
- Encoder weight SHA-256: `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`
- Tokenizer SHA-256: `be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037`
- Config SHA-256: `953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41`
- Semantic execution time: approximately `1.56 s` after model loading.
- Result artifacts: approximately `1.74 MiB`.

The first attempted artifact publication stopped on a mechanical dataclass-serialization error. It
was preserved as `rdfq-1-profile-incomplete-serialization`; the serializer was repaired before any
freeze, semantic threshold change or panel release. The permanent semantic run shown above was the
first successfully published scorable result.

## Conclusion

RDFQ-1 does not validate the final natural-language bridge. A single signed centroid-difference axis
over an untouched general-purpose MiniLM embedding is not sufficient to define ten of the twelve
registered runtime dimensions with the required zero-error boundary.

This does not invalidate ODQ-1 or ODQ-BEA-1. They remain direct evidence that optimization-defined
coordinates and the downstream BEA/verification path work inside the controlled coordinate domain.
It also does not test whether later token-to-token attention, relation energy or BEA equilibrium
could work, because the supplied semantic axes were already ambiguous and the registered protocol
correctly prevented ambiguous topology from reaching those stages.

Architecture 1.1 remains the active research lock. Architecture 1.2 is not published, and the
bounded natural-language core thesis is not complete. Any repair must use a new registered
experiment ID and address dimension construction without reintroducing a trained relation head or a
compiler-side semantic parser.
