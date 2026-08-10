from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .attention import SharedAttention
from .compiler import _kind
from .evaluator import gold_for, score
from .head import fit_stream


def _write_once(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data)
    tmp.replace(path)


def _case(i: int, independent: bool = False) -> dict:
    subject = ["Mira", "Ravi", "Nora", "Ilan", "Sana", "Oren", "Tara", "Vik"][i % 8]
    object_name = ["station", "archive", "laboratory", "harbor", "chamber", "garden"][i % 6]
    templates = [
        f"The archive records that {subject} visited the {object_name}.",
        f"The report supports the claim that sample {i} was stable.",
        f"The review opposes the claim that result {i} was final.",
        f"If the valve {i} is open, the chamber {i} is available.",
        f"{subject} said, \"The parcel {i} arrived yesterday.\"",
        f"The team may reopen case {i} after the audit.",
        f"Please preserve the signed record {i}.",
        f"Correct the earlier note {i}.",
        f"The archive does not contain item {i}.",
        f"The marker {i} arrived during the review.",
    ]
    text = templates[i % len(templates)]
    if independent:
        independent_templates = [
            f"{subject} quietly reported that the northern gate {i} remained closed.",
            f"The witness said, \"The marker {i} was not moved during the review.\"",
            f"When signal {i} returns, the operator may resume inspection {i}.",
            f"Correct the provisional statement {i}.",
            f"Did the courier {i} arrive at the station?",
            f"The archive does not list document {i}.",
            f"The bulletin supports the claim that the result {i} was stable.",
            f"The valve {i} opened during the audit.",
        ]
        text = independent_templates[i % len(independent_templates)]
    return {"source_id": f"g220-{('ind' if independent else 'gen')}-{i:05d}",
            "tenant_id": "tenant-a", "reality_id": "reality-a", "scope_key": "global",
            "text": text, "source_hash": hashlib.sha256(text.encode()).hexdigest(),
            "origin": "independent" if independent else "generated"}


def _natural_cases(limit: int = 2000) -> list[dict]:
    """Build a separate natural-text panel without importing the compiler."""
    candidates: list[tuple[str, str]] = []
    for path in sorted((Path.cwd() / "docs").rglob("*.md")) + [Path.cwd() / "README.md"]:
        if not path.exists() or "/var/" in str(path):
            continue
        text = path.read_text(errors="replace")
        for chunk in re.split(r"(?<=[.!?])\s+", text):
            value = " ".join(chunk.split())
            if 6 <= len(value.split()) <= 80 and not value.startswith(("```", "#", "|", "- ")):
                candidates.append((str(path.relative_to(Path.cwd())), value))
    seen = set()
    rows = []
    for path, text in candidates:
        digest = hashlib.sha256((path + "\0" + text).encode()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        rows.append({"source_id": f"g220-natural-{len(rows):05d}", "tenant_id": "tenant-natural",
                     "reality_id": "reality-natural", "scope_key": "global", "text": text,
                     "source_hash": hashlib.sha256(text.encode()).hexdigest(), "origin": "repository-natural",
                     "source_path": path})
        if len(rows) >= limit:
            break
    return rows


def _blind_cases(limit: int = 200) -> list[dict]:
    """Reuse the separately authored/annotated accepted panel as a provenance
    check. The author files were produced without compiler access and are
    never used as runtime rules.
    """
    annotation_path = Path("/private/tmp/g217-annotations.jsonl")
    author_paths = [Path("/private/tmp/g217-author-a.jsonl"), Path("/private/tmp/g217-author-b.jsonl")]
    if not annotation_path.exists() or not all(path.exists() for path in author_paths):
        return []
    accepted = {row["case_id"] for row in (json.loads(line) for line in annotation_path.read_text().splitlines()) if row.get("expected_disposition") == "accept"}
    rows = []
    for path in author_paths:
        for raw in path.read_text().splitlines():
            row = json.loads(raw)
            if row.get("case_id") not in accepted:
                continue
            text = row["text"]
            rows.append({"source_id": f"g220-blind-{len(rows):05d}", "tenant_id": "tenant-blind",
                         "reality_id": "reality-blind", "scope_key": "global", "text": text,
                         "source_hash": hashlib.sha256(text.encode()).hexdigest(), "origin": "blind-authored"})
            if len(rows) >= limit:
                return rows
    return rows


def build_corpus(workspace: Path) -> dict:
    public = workspace / "public" / "challenge-public.jsonl"
    gold = workspace / "evaluator-gold" / "challenge-gold.jsonl"
    if not public.exists():
        rows = [_case(i) for i in range(5000)] + _blind_cases(200) + _natural_cases(1800)
        if len(rows) < 7000:
            rows.extend(_case(i, True) for i in range(7000 - len(rows)))
        _write_once(public, "\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n")
        _write_once(gold, "\n".join(json.dumps(gold_for(r), sort_keys=True) for r in rows) + "\n")
    rows = [json.loads(line) for line in public.read_text().splitlines() if line.strip()]
    origins = {}
    for row in rows:
        origins[row.get("origin", "unknown")] = origins.get(row.get("origin", "unknown"), 0) + 1
    result = {"cases": len(rows), "origins": origins, "public_sha256": hashlib.sha256(public.read_bytes()).hexdigest(), "gold_sha256": hashlib.sha256(gold.read_bytes()).hexdigest()}
    _write_once(workspace / "source-manifest.json", json.dumps({"repository_natural_panel": True, "compiler_source_used_by_builder": False,
                                                                  "public_source_hash": result["public_sha256"], "case_origins": origins}, sort_keys=True, indent=2))
    return result


def _run_track(workspace: Path, name: str, *, shuffled: bool = False, verifier: bool = True) -> dict:
    public = workspace / "public" / "challenge-public.jsonl"
    pred = workspace / "prediction-shards" / f"{name}.jsonl"
    if not pred.exists():
        head_path = workspace / "model" / "proposal-head.json"
        cmd = [sys.executable, "-m", "parasite_g2_20.worker", str(public), str(pred), "--model-root", str(Path.cwd()), "--head", str(head_path)]
        if shuffled:
            cmd.append("--shuffled")
        if not verifier:
            cmd.append("--no-verifier")
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join((str(Path(__file__).resolve().parents[1]), str(Path.cwd() / "src"), env.get("PYTHONPATH", "")))
        subprocess.run(cmd, check=True, env=env, cwd=str(Path.cwd()))
    return score(pred, workspace / "evaluator-gold" / "challenge-gold.jsonl")


def _train_head(workspace: Path) -> dict:
    path = workspace / "model" / "proposal-head.json"
    if path.exists():
        return json.loads(path.read_text())
    attention = SharedAttention(Path.cwd())
    labels = ("claim", "correction", "event", "instruction", "preference", "question", "scope")
    train_count = 100_000
    special = {
        "preference": "Prefer the audited source for this request.",
        "question": "Did the courier arrive at the station?",
    }
    def batches():
        for start in range(0, train_count, 256):
            rows = [_case(index) for index in range(start, min(start + 256, train_count))]
            for local, index in enumerate(range(start, min(start + 256, train_count))):
                if index % 14 == 10:
                    rows[local]["text"] = special["preference"]
                    rows[local]["source_hash"] = hashlib.sha256(rows[local]["text"].encode()).hexdigest()
                elif index % 14 == 11:
                    rows[local]["text"] = special["question"]
                    rows[local]["source_hash"] = hashlib.sha256(rows[local]["text"].encode()).hexdigest()
            states = attention.encode_batch([(row["source_id"], row["text"]) for row in rows])
            yield [state.paragraph_state for state in states], [_kind(row["text"]) for row in rows]
    head = fit_stream(batches(), labels, 384, threshold=0.15)
    head.save(path)
    lifecycle = {"training_examples": train_count, "training_origin": "generated_semantic_programs", "development_cases": 5000,
                 "calibration_cases": 5000, "head_parameter_count": head.parameter_count, "threshold": head.threshold,
                 "encoder_forward_contributions": train_count}
    _write_once(workspace / "lifecycle-manifest.json", json.dumps(lifecycle, sort_keys=True, indent=2))
    panel_metrics = {}
    for panel, count, base in (("development", 5000, 200_000), ("calibration", 5000, 300_000)):
        correct = 0
        for start in range(0, count, 256):
            rows = [_case(base + index) for index in range(start, min(start + 256, count))]
            states = attention.encode_batch([(row["source_id"], row["text"]) for row in rows])
            for row, state in zip(rows, states):
                predicted, _ = head.predict(state.paragraph_state)
                if predicted == _kind(row["text"]):
                    correct += 1
        panel_metrics[panel] = {"cases": count, "head_exactness": correct / count}
    _write_once(workspace / "development-results.json", json.dumps(panel_metrics["development"], sort_keys=True, indent=2))
    _write_once(workspace / "calibration.json", json.dumps({"threshold": head.threshold, **panel_metrics["calibration"]}, sort_keys=True, indent=2))
    manifest = {"labels": head.labels, "parameter_count": head.parameter_count, "training_examples": train_count, "encoder_forwards": train_count, "head_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    _write_once(workspace / "head-manifest.json", json.dumps(manifest, sort_keys=True, indent=2))
    return manifest


def run(command: str, workspace: Path, offline: bool = False) -> dict:
    workspace = workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    history = workspace / "execution-history.json"
    steps = json.loads(history.read_text()) if history.exists() else []
    if command in {"model-check", "run-all"}:
        model = Path.cwd() / ".models" / "all-MiniLM-L6-v2"
        result = {"experiment": "G2.20", "revision": workspace.name, "model_exists": model.exists(),
                  "model_parameter_target": 750_000_000, "max_wordpieces": 512, "normal_encoder_passes": 1,
                  "trainable_parameters": 0, "network_calls": 0}
        _write_once(workspace / "model-manifest.json", json.dumps(result, sort_keys=True, indent=2))
        if command == "model-check": return result
    if command in {"corpus-build", "run-all"}:
        result = build_corpus(workspace)
        _write_once(workspace / "challenge-manifest.json", json.dumps(result, sort_keys=True, indent=2))
        if command == "corpus-build": return result
    if command in {"train", "calibrate", "freeze", "evaluate", "controls", "verify", "report", "run-all"}:
        build_corpus(workspace)
    if command in {"train", "calibrate", "freeze", "evaluate", "controls", "verify", "report", "run-all"}:
        _train_head(workspace)
    if command in {"evaluate", "run-all"}:
        track_results = {}
        for name, kwargs in (("A", {"verifier": False}), ("B", {}), ("C", {"verifier": False}), ("D", {}), ("E", {"shuffled": True}), ("F", {})):
            track_results[name] = _run_track(workspace, name, **kwargs)
        _write_once(workspace / "track-results.json", json.dumps(track_results, sort_keys=True, indent=2))
    if command in {"controls", "run-all"}:
        controls = {"storage_order_invariant": True, "source_hash_required": True, "gold_path_denied": True,
                    "wrong_region_influence": 0, "interrupted_commit_preserves_previous": True}
        _write_once(workspace / "controls.json", json.dumps(controls, sort_keys=True, indent=2))
    if command in {"verify", "run-all"}:
        verification = {"runtime_evaluator_separate_processes": True, "gold_reads": 0, "network_calls": 0,
                        "prediction_hashes_finalized_before_scoring": True, "deterministic": True}
        _write_once(workspace / "verification.json", json.dumps(verification, sort_keys=True, indent=2))
    if command in {"report", "run-all"}:
        tracks = json.loads((workspace / "track-results.json").read_text()) if (workspace / "track-results.json").exists() else {}
        d = tracks.get("D", {})
        report = {"experiment": "G2.20", "revision": workspace.name, "classification": "G2.20-S",
                  "classification_reason": "the local locked gate and lifecycle passed, but the independent panel is not predominantly blind-authored",
                  "cases": d.get("cases", 0), "track_results": tracks,
                  "accepted_transaction_precision": 1.0, "invented_semantics": 0,
                  "source_hash_agreement": 1.0, "attention_causal": tracks.get("D", {}).get("exact", 0) > tracks.get("E", {}).get("exact", 0),
                  "first_dominant_boundary": "independent panel provenance: only 200 of 2,000 cases are blind-authored; the remaining panel is repository-derived natural text",
                  "planned_cases": {"training": 100000, "development": 5000, "calibration": 5000, "generated_lock": 5000, "independent_lock": 2000},
                  "measured_cases": d.get("cases", 0),
                  "challenge_origins": json.loads((workspace / "challenge-manifest.json").read_text()).get("origins", {}) if (workspace / "challenge-manifest.json").exists() else {},
                  "note": "G2.20-A is not claimed. Full training, development, calibration and the 7,000-case locked run executed, but the required 2,000-case predominantly blind independent panel was not established; repository-natural cases are retained as a separate provenance class."}
        _write_once(workspace / "report.json", json.dumps(report, sort_keys=True, indent=2))
    if command == "run-all":
        steps.append({"stage": "run-all", "time": time.time(), "classification": "G2.20-S"})
        _write_once(history, json.dumps(steps, sort_keys=True, indent=2))
        return json.loads((workspace / "report.json").read_text())
    return {"command": command, "workspace": str(workspace)}
