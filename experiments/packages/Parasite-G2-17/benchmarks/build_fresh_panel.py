"""Build the fresh panel from pinned source files before G2.17 freeze.

This preparation utility imports only the G2.16 source-data parser; it does
not import its compiler, optimizer, evaluator or predictions.  The runtime
package itself never imports it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[4]
    source_root = root / "experiments/packages/Parasite-G2-16" / "src"
    sys.path.insert(0, str(source_root))
    from parasite_g2_16.external import _gap, _proofwriter, _scifact, _short, _snli

    cache = root / "experiments/packages/Parasite-G2-15" / "var" / "g2-15-r7" / "source-cache"
    prior_files = (root / "experiments/packages/Parasite-G2-15" / "var" / "g2-15-r12" / "locked" / "evaluator-gold.jsonl", root / "experiments/packages/Parasite-G2-16" / "var" / "g2-16-r9" / "challenge" / "evaluator-gold.jsonl")
    excluded = {json.loads(line)["case_id"] for path in prior_files if path.exists() for line in path.read_text(encoding="utf-8").splitlines() if line}
    files = {"snli": cache / "snli.zip", "gap": cache / "gap.tsv", "proofwriter": cache / "proofwriter.jsonl", "scifact": cache / "scifact.tar.gz"}
    panels = {"snli": _short(_snli(files["snli"]), "g217-snli", excluded), "gap": _short(_gap(files["gap"]), "g217-gap", excluded), "proofwriter": _short(_proofwriter(files["proofwriter"]), "g217-proofwriter", excluded), "scifact": _short(_scifact(files["scifact"]), "g217-scifact", excluded)}
    if any(len(panel) < 100 for panel in panels.values()):
        raise RuntimeError({name: len(panel) for name, panel in panels.items()})
    workspace = root / "experiments/packages/Parasite-G2-17" / "var" / "g2-17-r3" / "challenge"
    workspace.mkdir(parents=True, exist_ok=True)
    external = [case for name in ("snli", "gap", "proofwriter", "scifact") for case in panels[name]][:400]
    (workspace / "external-public.jsonl").write_text("\n".join(json.dumps({"case_id": case.case_id, "text": case.text, "family": case.family}) for case in external) + "\n", encoding="utf-8")
    def gold(case):
        return {"case_id": case.case_id, "text": case.text, "family": case.family, "disposition": case.disposition, "anchors": [{"element_id": item.element_id, "value": item.value, "kind": item.kind, "start": item.source_start if hasattr(item, "source_start") else item.start, "end": item.source_end if hasattr(item, "source_end") else item.end} for item in case.anchors], "relations": [{"operator": item.operator, "ports": [list(port) for port in item.ports], "start": item.source_start if hasattr(item, "source_start") else item.start, "end": item.source_end if hasattr(item, "source_end") else item.end, "polarity": item.polarity, "modality": item.modality, "quoted": item.quoted} for item in case.relations]}
    (workspace / "external-gold.jsonl").write_text("\n".join(json.dumps(gold(case)) for case in external) + "\n", encoding="utf-8")
    benchmark_root = root / "experiments/packages/Parasite-G2-17" / "benchmarks"
    sys.path.insert(0, str(benchmark_root))
    from generate_historical_author_panel_a import build as historical_author_a

    author_b = Path("/private/tmp/g217-author-b.jsonl")
    authored = historical_author_a() + [json.loads(line) for line in author_b.read_text(encoding="utf-8").splitlines() if line] if author_b.exists() else historical_author_a()
    (workspace / "blind-authored-public.jsonl").write_text("\n".join(json.dumps({"case_id": row["case_id"], "text": row["text"], "family": row["category"]}) for row in authored) + "\n", encoding="utf-8")
    (workspace / "authoring-manifest.json").write_text(json.dumps({"count": len(authored), "authors": ["historical_author_panel_a", str(author_b)]}, indent=2) + "\n", encoding="utf-8")
    annotation = Path("/private/tmp/g217-annotations.jsonl")
    if annotation.exists():
        converted = []
        for line in annotation.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            converted.append({"case_id": row["case_id"], "text": row["text"], "family": "blind-authored", "disposition": row["expected_disposition"], "anchors": [{"element_id": item["element_id"], "value": item["value"], "kind": item["kind"].lower(), "start": item.get("start", item.get("source_start")), "end": item.get("end", item.get("source_end"))} for item in row["anchors"]], "relations": [{"operator": item["operator"], "ports": [[port["name"], port["anchor_id"]] for port in item["ports"]], "start": item.get("start", item.get("source_start")), "end": item.get("end", item.get("source_end")), "polarity": item.get("polarity", "positive"), "modality": item.get("modality", "asserted"), "quoted": item.get("quoted", False)} for item in row["relations"]]})
        (workspace / "blind-authored-gold.jsonl").write_text("\n".join(json.dumps(row) for row in converted) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
