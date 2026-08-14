"""Durable thesis-style VNM-0 result rendering."""

from __future__ import annotations

import json
from pathlib import Path


def write_report(workspace: Path, destination: Path) -> None:
    decision = json.loads((workspace / "decision.json").read_text())
    locked = json.loads((workspace / "locked-results.json").read_text())["metrics"]
    controls = json.loads((workspace / "development-controls.json").read_text())
    interventions = json.loads((workspace / "intervention-results.json").read_text())
    verification = json.loads((workspace / "verification.json").read_text())
    gates = "\n".join(f"| `{name}` | {'PASS' if passed else 'FAIL'} |" for name, passed in decision["gates"])
    text = f"""# VNM-0 — Oracle-to-Learned Interface Closure

## Decision

**{decision['decision']} / {decision['classification']}**

First failed gate: `{decision['first_failed_gate']}`

Next action: {decision['next_action']}

## Locked measurements

```json
{json.dumps(locked, indent=2, sort_keys=True)}
```

## Gate table

| Gate | Result |
| --- | --- |
{gates}

## Controls

```json
{json.dumps(controls, indent=2, sort_keys=True)}
```

## Causal interventions

```json
{json.dumps(interventions, indent=2, sort_keys=True)}
```

## Integrity

```json
{json.dumps(verification, indent=2, sort_keys=True)}
```

## Claim boundary

This experiment tests a bounded controlled-prose compiler-to-optimizer interface with exact full-field
compatibility. It does not establish unrestricted language reasoning, generative decoding, factual
truth, product migration, or a replacement for the normative architecture.
"""
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8")
