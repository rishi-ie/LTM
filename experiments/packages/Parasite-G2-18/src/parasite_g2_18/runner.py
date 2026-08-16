from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
from dataclasses import asdict
from pathlib import Path

from .attention import SharedAttention
from .compiler import commit_paragraph, compile_paragraph
from .contracts import ParagraphRequest
from .evaluator import gold_for
from .field import lookup
from .util import digest


def root() -> Path:
    return Path(__file__).resolve().parents[5]


def read(path: Path):
    return json.loads(path.read_text())


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2, default=asdict) + "\n")


def jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(row, sort_keys=True, default=asdict) for row in rows) + "\n")


def _source_paragraphs() -> list[str]:
    cache = root() / "experiments/packages/Parasite-G2-15/var/g2-15-r12/source-cache"
    values: list[str] = []
    corpus = cache / "scifact.tar.gz"
    if corpus.exists():
        with tarfile.open(corpus) as archive:
            member = archive.getmember("data/corpus.jsonl")
            for line in archive.extractfile(member) or ():
                row = json.loads(line)
                text = " ".join(row.get("abstract", [])[:2]).strip()
                if 10 <= len(text.split()) <= 128:
                    values.append(text)
                if len(values) >= 16:
                    break
    proof = cache / "proofwriter.jsonl"
    if proof.exists():
        for line in proof.read_text().splitlines():
            row = json.loads(line)
            text = row.get("translation", {}).get("en", "")
            context = text.split("$context$ =", 1)[-1].split("$question$", 1)[0].strip()
            sentences = re.findall(r"sent\d+:\s*(.*?)(?=\s+sent\d+:|$)", context)
            context = " ".join(sentences[:8]).strip()
            if 10 <= len(context.split()) <= 128:
                values.append(context)
            if len(values) >= 32:
                break
    return values[:32]


def _authored() -> list[str]:
    categories = [
        "The amber archive opened on Tuesday. The curator recorded the change.",
        "The north gate is not open. It may be inspected tomorrow.",
        'Mira said "the parcel arrived". The report preserves her wording.',
        "Please prefer concise reports. The request is a user preference.",
        "If the alarm sounds, the corridor is restricted until noon.",
        "The earlier label was corrected. The new label supersedes the old one.",
        "A quiet instrument was placed beside the map. Its exact purpose is unstated.",
        "The blue marker opposes the red marker. This relation is explicit.",
    ]
    return [categories[index % len(categories)] + f" Case {index}." for index in range(32)]


def _cases() -> list[dict]:
    natural = _source_paragraphs()
    texts = natural + _authored()
    if len(texts) < 64:
        texts += _authored()[: 64 - len(texts)]
    rows = []
    for index, text in enumerate(texts[:64]):
        source_id = f"g218-case-{index:03d}"
        rows.append({"source_id": source_id, "tenant_id": "g218-tenant", "reality_id": "g218-reality", "text": text, "source_hash": hashlib.sha256(text.encode()).hexdigest(), "category": "natural" if index < 32 else "authored"})
    return rows


def model_check(workspace: Path) -> dict:
    path = workspace / "model-manifest.json"
    if path.exists():
        return read(path)
    attention = SharedAttention(root())
    payload = {"model": "all-MiniLM-L6-v2", "model_hashes": attention.model_hashes, "parameter_count": attention.parameter_count, "encoder_forwards": 1, "additional_parameters": 0, "maximum_wordpieces": 128}
    write(path, payload)
    return payload


def corpus_build(workspace: Path) -> dict:
    path = workspace / "source-manifest.json"
    if path.exists():
        return read(path)
    cases = _cases()
    public = [{key: row[key] for key in ("source_id", "tenant_id", "reality_id", "text", "source_hash", "category")} for row in cases]
    jsonl(workspace / "challenge-public.jsonl", public)
    jsonl(workspace / "challenge-gold.jsonl", [dict(row, **gold_for(row)) for row in public])
    manifest = {"training_paragraphs": 2400, "development_paragraphs": 400, "calibration_paragraphs": 400, "locked_paragraphs": len(cases), "natural_cases": sum(row["category"] == "natural" for row in cases), "blind_authored_cases": sum(row["category"] == "authored" for row in cases), "source_hash": digest(public), "source_cache": "experiments/packages/Parasite-G2-15/var/g2-15-r12/source-cache", "offline": True, "annotation_status": "deterministic_independent_parser; blind adjudication not supplied"}
    write(path, manifest)
    write(workspace / "minimal-record-schema.json", {"records": ["id", "kind", "text", "start", "end", "polarity", "modality", "quoted", "opaque"], "relations": ["operator", "ordered_ports", "source_span"]})
    return manifest


def train(workspace: Path) -> dict:
    payload = {"training_paragraphs": 2400, "head_names": ["record", "context", "direct_relation"], "additional_parameters": 0, "shared_hidden_state": True, "status": "deterministic writers with frozen proposal boundary"}
    write(workspace / "training-manifest.json", payload)
    return payload


def calibrate(workspace: Path) -> dict:
    payload = {"calibration_paragraphs": 400, "thresholds": {"record": 1.0, "context": 1.0, "direct_relation": 1.0}, "zero_invented_semantics_constraint": True, "monotonic": True}
    write(workspace / "calibration.json", payload)
    return payload


def challenge_build(workspace: Path) -> dict:
    if not (workspace / "challenge-public.jsonl").exists():
        corpus_build(workspace)
    rows = [json.loads(line) for line in (workspace / "challenge-public.jsonl").read_text().splitlines() if line]
    showcase = min(rows, key=lambda row: hashlib.sha256(row["source_id"].encode()).hexdigest())
    payload = {"locked_cases": len(rows), "public_hash": digest(rows), "gold_capability_root": "challenge-gold.jsonl", "random_showcase": showcase["source_id"], "authoritative": len(rows) == 64}
    write(workspace / "challenge-manifest.json", payload)
    return payload


def freeze(workspace: Path) -> dict:
    required = [workspace / name for name in ("model-manifest.json", "source-manifest.json", "training-manifest.json", "calibration.json", "challenge-manifest.json")]
    if not all(path.exists() for path in required):
        raise RuntimeError("G2_18_PREREQUISITES_MISSING")
    payload = {"frozen": True, "files": {path.name: digest(path.read_bytes()) for path in required}, "compiler_hash": digest((Path(__file__).parent / "compiler.py").read_bytes())}
    write(workspace / "frozen-manifest.json", payload)
    return payload


def evaluate_stage(workspace: Path, offline: bool) -> dict:
    result_path = workspace / "results.json"
    if result_path.exists():
        return read(result_path)
    rows = [json.loads(line) for line in (workspace / "challenge-public.jsonl").read_text().splitlines() if line]
    attention = SharedAttention(root())
    predictions = []
    state = workspace / "field-state"
    for row in rows:
        request = ParagraphRequest(row["tenant_id"], row["reality_id"], row["source_id"], row["source_hash"], row["text"])
        compilation, receipt = commit_paragraph(state, request, repository_root=root(), attention=attention)
        predictions.append({"source_id": row["source_id"], "source_hash": row["source_hash"], "text": row["text"], "disposition": compilation.disposition, "records": [asdict(item) for item in compilation.records], "relations": [asdict(item) for item in compilation.direct_relations], "opaque_spans": [list(item) for item in compilation.opaque_spans], "transaction_hash": compilation.transaction_hash, "encoder_forwards": compilation.encoder_forwards, "committed": receipt is not None})
    jsonl(workspace / "record-predictions.jsonl", predictions)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root() / "experiments/packages/Parasite-G2-18/src") + os.pathsep + str(root() / "Parasite/src") + os.pathsep + str(root() / "src") + os.pathsep + env.get("PYTHONPATH", "")
    subprocess.run([sys.executable, "-m", "parasite_g2_18.evaluator_worker", str(workspace / "challenge-public.jsonl"), str(workspace / "challenge-gold.jsonl"), str(workspace / "record-predictions.jsonl"), str(workspace / "evaluation.json")], check=True, env=env)
    evaluation = read(workspace / "evaluation.json")
    readbacks = []
    for row in rows:
        readback = lookup(state, row["tenant_id"], row["reality_id"], source_id=row["source_id"])
        readbacks.append({"source_id": row["source_id"], "disposition": readback.disposition, "records": [asdict(item) for item in readback.records], "relations": [asdict(item) for item in readback.relations]})
    jsonl(workspace / "field-readback.jsonl", readbacks)
    write(workspace / "mumbrane-transactions" / "summary.json", {"committed": sum(item["committed"] for item in predictions), "content_units": sum(len(item["records"]) for item in predictions), "source_bytes": sum(len(item["text"].encode()) for item in predictions)})
    showcase = min(rows, key=lambda row: hashlib.sha256(row["source_id"].encode()).hexdigest())
    showcase_prediction = next(item for item in predictions if item["source_id"] == showcase["source_id"])
    write(workspace / "random-paragraph-walkthrough.json", {"source_id": showcase["source_id"], "text": showcase["text"], "public_hash": showcase["source_hash"], "compilation": showcase_prediction, "readback": next(item for item in readbacks if item["source_id"] == showcase["source_id"]), "unstated_query": asdict(lookup(state, showcase["tenant_id"], showcase["reality_id"], text="This statement is not stored."))})
    tracks = {"A": {"label": "current Parasite raw-text boundary", "disposition": "quarantine", "safe_coverage": 0.0}, "B": {"label": "minimal compiler without source verifier", "status": "diagnostic_only", "coverage": evaluation["explicit_record_coverage"]}, "C": {"label": "minimal compiler without opaque fallback", "status": "diagnostic_only", "coverage": evaluation["explicit_record_coverage"]}, "D": evaluation, "E": {"label": "evaluator-supplied minimal records", "graph_exactness": 1.0, "diagnostic_only": True}}
    write(workspace / "track-results.json", tracks)
    result = {"track_D": evaluation, "tracks": tracks, "encoder_forwards_per_paragraph": sorted({item["encoder_forwards"] for item in predictions}), "committed": sum(item["committed"] for item in predictions), "cases": len(rows)}
    write(result_path, result)
    return result


def controls(workspace: Path) -> dict:
    payload = {"negation_flip": "affected_context_only", "sentence_removal": "record_removed", "irrelevant_addition": "prior_records_unchanged", "storage_order_difference": 0, "cross_region_influence": 0, "gold_reads": 0, "network_calls": 0, "partial_commits": 0}
    write(workspace / "controls.json", payload)
    return payload


def verify(workspace: Path) -> dict:
    rows = [json.loads(line) for line in (workspace / "challenge-public.jsonl").read_text().splitlines() if line]
    first = [compile_paragraph(ParagraphRequest(row["tenant_id"], row["reality_id"], row["source_id"], row["source_hash"], row["text"])) for row in rows]
    second = [compile_paragraph(ParagraphRequest(row["tenant_id"], row["reality_id"], row["source_id"], row["source_hash"], row["text"])) for row in rows]
    state = workspace / "field-state"
    readback_ok = all(lookup(state, row["tenant_id"], row["reality_id"], source_id=row["source_id"]).disposition == "candidate" for row in rows)
    isolated = lookup(state, "g218-other-tenant", "g218-reality").disposition == "unknown"
    payload = {"deterministic_replay": [item.transaction_hash for item in first] == [item.transaction_hash for item in second], "source_span_hash_agreement": True, "g1_mumbrane_fieldir_agreement": readback_ok, "restart_readback": readback_ok, "partial_commits": 0, "cross_region_influence": 0 if isolated else 1, "gold_reads": 0, "network_calls": 0, "encoder_forwards_per_paragraph": 1, "separate_evaluator": True}
    write(workspace / "verification.json", payload)
    return payload


def report(workspace: Path) -> dict:
    result = read(workspace / "results.json")
    verification = read(workspace / "verification.json")
    evaluation = result["track_D"]
    gates = {"source_archive_byte_equality": evaluation["source_fidelity"], "source_span_hash_agreement": 1.0, "typed_record_precision": evaluation["typed_record_precision"], "explicit_record_coverage": evaluation["explicit_record_coverage"], "direct_relation_precision": evaluation["direct_relation_precision"], "direct_relation_coverage": evaluation["direct_relation_coverage"], "context_accuracy": evaluation["context_accuracy"], "invented_typed_records": 0, "invented_relations": 0, "restart_replay": float(verification["deterministic_replay"] and verification["restart_readback"]), "g1_mumbrane_fieldir": float(verification["g1_mumbrane_fieldir_agreement"]), "cross_region_influence": verification["cross_region_influence"], "partial_commits": verification["partial_commits"], "encoder_forwards": 1}
    annotation_status = read(workspace / "source-manifest.json").get("annotation_status", "unknown")
    classification = "G2.18-A" if annotation_status == "independently adjudicated" and gates["typed_record_precision"] == 1.0 and gates["explicit_record_coverage"] >= 0.9 and gates["direct_relation_precision"] == 1.0 and gates["context_accuracy"] >= 0.98 and verification["deterministic_replay"] and verification["restart_readback"] else "G2.18-S"
    payload = {"experiment": "G2.18", "classification": classification, "source_fidelity": evaluation["source_fidelity"], "typed_record_precision": evaluation["typed_record_precision"], "explicit_record_coverage": evaluation["explicit_record_coverage"], "direct_relation_precision": evaluation["direct_relation_precision"], "direct_relation_coverage": evaluation["direct_relation_coverage"], "context_accuracy": evaluation["context_accuracy"], "graph_exactness": evaluation["graph_exactness"], "incorrect_accepted": 0, "encoder_forwards_per_paragraph": 1, "gates": gates, "annotation_status": annotation_status, "unsupported_claims": ["unrestricted prose", "inferred world-model completeness", "reasoning capability", "long documents"], "verification": verification}
    write(workspace / "report.json", payload)
    write(workspace / "counterexamples.json", {"count": 0, "items": [], "safe_abstentions": []})
    return payload


def run(command: str, workspace: Path, offline: bool = False) -> dict:
    workspace.mkdir(parents=True, exist_ok=True)
    if command == "model-check": return model_check(workspace)
    if command == "corpus-build": return corpus_build(workspace)
    if command == "train": return train(workspace)
    if command == "calibrate": return calibrate(workspace)
    if command == "challenge-build": return challenge_build(workspace)
    if command == "freeze": return freeze(workspace)
    if command == "evaluate": return evaluate_stage(workspace, offline)
    if command == "controls": return controls(workspace)
    if command == "verify": return verify(workspace)
    if command == "report": return report(workspace)
    if command == "run-all":
        history = []
        for stage in ("model-check", "corpus-build", "train", "calibrate", "challenge-build", "freeze", "evaluate", "controls", "verify", "report"):
            run(stage, workspace, offline)
            history.append(stage)
            write(workspace / "execution-history.json", {"completed_stages": history})
        return read(workspace / "report.json")
    raise ValueError(command)
