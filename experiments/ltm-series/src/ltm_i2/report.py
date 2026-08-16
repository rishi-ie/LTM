from __future__ import annotations

import json
from pathlib import Path


def write_report(workspace: Path, destination: Path) -> None:
    summary = json.loads((workspace / "report-summary.json").read_text(encoding="utf-8"))
    lines = ["# LTM-I2.x — Root-Conditioned Compiler and Conversational Qualification", "",
             "Status: **DEVELOPMENT_ONLY until an independently replayed frozen run is classified.**", ""]
    for stage, value in summary.items():
        lines += [f"## {stage}", "", "| Metric | Value |", "| --- | ---: |"]
        lines += [f"| {name} | {metric} |" for name, metric in value["evaluation"]["metrics"].items()]
        lines.append("")
    lines += ["A result is not a normal-use qualification unless LTM-I2.1, LTM-I2.2 and LTM-I2.3 all meet their frozen gates with a common Root, encoder, checkpoint, runtime and corpus manifest."]
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
