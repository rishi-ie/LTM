"""Resumable, construction-only CLI for the 8,192 Mumbrane Python reality."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from pathlib import Path

from .catalog import entries
from .compiler import SOURCE_SCHEMA, HybridCompiler
from .contracts import Evidence, ProposalElement, SemanticCompilationGroup, SourceOccurrence
from .store import group_rows, materialize, verify
from .writer import digest, sentence_occurrences, write_group

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY_ROOT = PACKAGE_ROOT.parent
DEFAULT_WORKSPACE = PACKAGE_ROOT / "var" / "python-reality-r1"


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, sort_keys=True, separators=(",", ":"), default=str), encoding="utf-8")
    temporary.replace(path)


def _read(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _event(workspace: Path, stage: str, **detail: object) -> None:
    path = workspace / "execution-history.json"
    rows = _read(path) if path.exists() else []
    rows.append({"stage": stage, **detail})
    _write(path, rows)


def _view(raw: bytes, url: str) -> str:
    text = raw.decode("utf-8", errors="strict")
    if url.endswith("/"):
        text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = html.unescape(text)
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _chunk(text: str, maximum: int = 7200) -> tuple[str, ...]:
    paragraphs = [item.strip() for item in re.split(r"\n\s*\n", text) if item.strip()]
    output: list[str] = []; current = ""
    for paragraph in paragraphs:
        if len(paragraph) > maximum:
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            for sentence in sentences:
                if len(sentence) > maximum:
                    raise ValueError("SENTENCE_EXCEEDS_M3_BOUNDARY")
                if len(current) + len(sentence) + 1 > maximum and current:
                    output.append(current); current = sentence
                else:
                    current = f"{current} {sentence}".strip()
        elif len(current) + len(paragraph) + 2 > maximum and current:
            output.append(current); current = paragraph
        else:
            current = f"{current}\n\n{paragraph}".strip()
    if current:
        output.append(current)
    return tuple(output)


def model_check(workspace: Path) -> None:
    from .m3 import _load_key
    key = _load_key(REPOSITORY_ROOT)
    if not key:
        raise RuntimeError("MINIMAX_API_KEY_MISSING")
    _write(workspace / "model-manifest.json", {"model": "MiniMax-M3", "secret_configured": True, "network_during_build_only": True})
    _event(workspace, "model-check", result="ok")


def source_pin(workspace: Path) -> None:
    manifest: list[dict] = []
    for entry in entries():
        target = workspace / "sources" / f"{entry['source_id']}.source"
        if not target.exists():
            request = urllib.request.Request(entry["url"], headers={"User-Agent": "Parasite-v0.5.2 research build"})
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = response.read()
            target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(payload)
        payload = target.read_bytes()
        text = _view(payload, entry["url"])
        view_path = workspace / "canonical-text" / f"{entry['source_id']}.txt"
        view_path.parent.mkdir(parents=True, exist_ok=True); view_path.write_text(text, encoding="utf-8")
        manifest.append({**entry, "bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(),
                         "canonical_text_sha256": hashlib.sha256(text.encode()).hexdigest()})
    _write(workspace / "source-manifest.json", manifest)
    _write(workspace / "source-license-manifest.json", [{key: item[key] for key in ("source_id", "url", "license", "source_class")} for item in manifest])
    _event(workspace, "source-pin", sources=len(manifest))


def source_audit(workspace: Path) -> None:
    manifest = _read(workspace / "source-manifest.json")
    for row in manifest:
        payload = (workspace / "sources" / f"{row['source_id']}.source").read_bytes()
        if hashlib.sha256(payload).hexdigest() != row["sha256"]:
            raise RuntimeError("SOURCE_HASH_MISMATCH")
    _event(workspace, "source-audit", result="ok", sources=len(manifest))


def chunk_build(workspace: Path) -> None:
    manifest = _read(workspace / "source-manifest.json")
    rows: list[dict] = []
    for source in manifest:
        text = (workspace / "canonical-text" / f"{source['source_id']}.txt").read_text(encoding="utf-8")
        for ordinal, content in enumerate(_chunk(text)):
            chunk_id = f"{source['source_id']}::chunk-{ordinal:04d}"
            rows.append({"chunk_id": chunk_id, "source_id": source["source_id"], "source_class": source["source_class"],
                         "source_hash": hashlib.sha256(content.encode()).hexdigest(), "text": content,
                         "characters": len(content)})
    _write(workspace / "chunk-manifest.json", rows)
    _event(workspace, "chunk-build", chunks=len(rows))


def compiler_freeze(workspace: Path) -> None:
    _write(workspace / "compiler-prompt-manifest.json", {"source_schema_hash": hashlib.sha256(SOURCE_SCHEMA.encode()).hexdigest(),
            "model": "MiniMax-M3", "proposal_calls_per_chunk": 1, "critic_calls_per_chunk": 1, "syntax_retries": 1})
    _event(workspace, "compiler-freeze", result="ok")


def _element(raw: dict) -> ProposalElement:
    return ProposalElement(str(raw["kind"]), str(raw["text"]), int(raw["occurrence"]), str(raw.get("key", "")),
        str(raw.get("predicate", "")), tuple(raw.get("arguments", ())), int(raw.get("polarity", 1)), str(raw.get("modality", "asserted")),
        str(raw.get("context", "")), str(raw.get("operator", "")), tuple(raw.get("inputs", ())), str(raw.get("outcome", "")),
        tuple(Evidence(str(item["text"]), int(item["occurrence"])) for item in raw.get("evidence", ())))


def _occurrence(raw: dict) -> SourceOccurrence:
    return SourceOccurrence(**raw)


def _group(raw: dict) -> SemanticCompilationGroup:
    return SemanticCompilationGroup(raw["group_id"], raw["source_id"], raw["source_hash"],
        tuple(_occurrence(item) for item in raw["source_occurrences"]), tuple(_element(item) for item in raw["entities"]),
        tuple(_element(item) for item in raw["atoms"]), tuple(_element(item) for item in raw["factors"]),
        tuple(_occurrence(item) for item in raw["opaque_occurrences"]), raw["transaction_hash"])


def source_compile(workspace: Path, max_chunks: int | None = None, workers: int = 4) -> None:
    chunks = _read(workspace / "chunk-manifest.json")
    destination = workspace / "compiled-groups"
    compiler = HybridCompiler(REPOSITORY_ROOT, workspace / "m3-cache")
    response_rows: list[dict] = _read(workspace / "m3-response-manifest.json") if (workspace / "m3-response-manifest.json").exists() else []
    critics: list[dict] = _read(workspace / "critic-decisions.jsonl") if (workspace / "critic-decisions.jsonl").exists() else []
    pending = [(index, chunk) for index, chunk in enumerate(chunks[:max_chunks]) if not (destination / f"{index:05d}.json").exists()]
    def compile_one(item: tuple[int, dict]):
        index, chunk = item
        try:
            transaction, manifests, proposal, critic = compiler.compile_source(chunk["chunk_id"], chunk["text"], chunk["source_hash"])
            return index, chunk, transaction, manifests, proposal, critic, None
        except RuntimeError as exc:
            # A transport or JSON failure receives no semantic authority.  The
            # chunk remains an exact opaque source group and the failure is durable.
            group = write_group(chunk["chunk_id"], chunk["text"], chunk["source_hash"], {"elements": []}, {"elements": []})
            from .contracts import SemanticTransaction
            transaction = SemanticTransaction(chunk["chunk_id"], chunk["source_hash"], (group,), digest((chunk["chunk_id"], group.transaction_hash)))
            return index, chunk, transaction, (), {}, {}, str(exc)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = [pool.submit(compile_one, item) for item in pending]
        for future in as_completed(futures):
            index, chunk, transaction, manifests, proposal, critic, failure = future.result()
            output = destination / f"{index:05d}.json"; output.parent.mkdir(parents=True, exist_ok=True)
            _write(output, {"chunk": chunk, "group": asdict(transaction.groups[0])})
            response_rows.extend(manifests)
            critics.append({"chunk_id": chunk["chunk_id"], "proposal_count": len(proposal.get("elements", ())),
                            "critic_count": len((critic or {}).get("elements", ())), "accepted_count": len(transaction.groups[0].atoms) + len(transaction.groups[0].factors) + len(transaction.groups[0].entities), "failure": failure})
            _write(workspace / "m3-response-manifest.json", response_rows)
            _write(workspace / "critic-decisions.jsonl", critics)
            _event(workspace, "source-compile-chunk", index=index, total=len(chunks))
    _event(workspace, "source-compile", chunks=min(len(chunks), max_chunks or len(chunks)))


def transaction_build(workspace: Path, target: int) -> None:
    selected: list[tuple[SemanticCompilationGroup, str]] = []
    deferred: list[tuple[SemanticCompilationGroup, str]] = []
    total = 0
    files = sorted((workspace / "compiled-groups").glob("*.json"))
    for path in files:
        row = _read(path); group = _group(row["group"]); source = row["chunk"]["text"]
        node_rows, relation_rows, _sidecar = group_rows(group, source)
        size = len(node_rows) + len(relation_rows)
        if total + size <= target:
            selected.append((group, source)); total += size
        else:
            deferred.append((group, source))
    fillers: list[tuple[SourceOccurrence, str]] = []
    represented: set[str] = set()
    for group, _source in selected:
        represented.update(item.occurrence_id for item in group.source_occurrences)
    for group, source in deferred:
        for occurrence in group.source_occurrences:
            if total >= target:
                break
            if occurrence.occurrence_id in represented:
                continue
            fillers.append((occurrence, source)); represented.add(occurrence.occurrence_id); total += 1
        if total >= target:
            break
    # Uncompiled source is allowed only as opaque preservation.  It carries no
    # semantic authority, but it is a genuine, exact source occurrence and lets
    # the fixed-size checkpoint be filled without synthetic or duplicate units.
    if total < target:
        for chunk in _read(workspace / "chunk-manifest.json"):
            for occurrence in sentence_occurrences(chunk["chunk_id"], chunk["text"], chunk["source_hash"]):
                if occurrence.occurrence_id in represented:
                    continue
                fillers.append((occurrence, chunk["text"])); represented.add(occurrence.occurrence_id); total += 1
                if total == target:
                    break
            if total == target:
                break
    if total != target:
        raise RuntimeError(f"INSUFFICIENT_SOURCE_UNITS:{total}:{target}")
    _write(workspace / "transaction-manifest.json", {"target_units": target, "selected_groups": [item.group_id for item, _ in selected],
        "filler_occurrences": [item.occurrence_id for item, _ in fillers], "selected_count": len(selected), "filler_count": len(fillers)})
    # Persist only identifiers; rebuild deterministically from compiled group artifacts at commit.
    _event(workspace, "transaction-build", target_units=target, selected=len(selected), fillers=len(fillers))


def field_commit(workspace: Path) -> None:
    plan = _read(workspace / "transaction-manifest.json")
    selected_ids = set(plan["selected_groups"]); filler_ids = set(plan["filler_occurrences"])
    selected: list[tuple[SemanticCompilationGroup, str]] = []; fillers: list[tuple[SourceOccurrence, str]] = []
    for path in sorted((workspace / "compiled-groups").glob("*.json")):
        row = _read(path); group = _group(row["group"]); source = row["chunk"]["text"]
        if group.group_id in selected_ids:
            selected.append((group, source))
        for occurrence in group.source_occurrences:
            if occurrence.occurrence_id in filler_ids:
                fillers.append((occurrence, source))
    seen_fillers = {item.occurrence_id for item, _source in fillers}
    for chunk in _read(workspace / "chunk-manifest.json"):
        for occurrence in sentence_occurrences(chunk["chunk_id"], chunk["text"], chunk["source_hash"]):
            if occurrence.occurrence_id in filler_ids and occurrence.occurrence_id not in seen_fillers:
                fillers.append((occurrence, chunk["text"])); seen_fillers.add(occurrence.occurrence_id)
    build = materialize(workspace, selected, fillers, int(plan["target_units"]))
    _write(workspace / "field-manifest.json", build)
    _event(workspace, "field-commit", generation_hash=build["generation_hash"])


def field_verify(workspace: Path) -> None:
    result = verify(workspace)
    _write(workspace / "restart-verification.json", result)
    _event(workspace, "field-verify", **result)


def report(workspace: Path) -> None:
    field = _read(workspace / "field-manifest.json")
    responses = _read(workspace / "m3-response-manifest.json") if (workspace / "m3-response-manifest.json").exists() else []
    chunks = _read(workspace / "chunk-manifest.json")
    selected = _read(workspace / "transaction-manifest.json")
    source_class = {row["chunk_id"]: row["source_class"] for row in chunks}
    selected_groups = set(selected["selected_groups"])
    docs = sum(1 for path in (workspace / "compiled-groups").glob("*.json") if _group(_read(path)["group"]).group_id in selected_groups and source_class[_read(path)["chunk"]["chunk_id"]] == "python_docs")
    peps = len(selected_groups) - docs
    selected_rows = [_read(path) for path in (workspace / "compiled-groups").glob("*.json") if _group(_read(path)["group"]).group_id in selected_groups]
    groups = [_group(row["group"]) for row in selected_rows]
    source_units = sum(len(group.source_occurrences) for group in groups) + selected["filler_count"]
    entity_ids = {item.key.casefold() for group in groups for item in group.entities}
    atom_keys = {item.key or f"{item.predicate}({','.join(item.arguments)})#{item.polarity}" for group in groups for item in group.atoms}
    usage = [item.get("usage", {}) for item in responses if not item.get("skipped")]
    input_tokens = sum(int(item.get("prompt_tokens", item.get("input_tokens", 0)) or 0) for item in usage)
    output_tokens = sum(int(item.get("completion_tokens", item.get("output_tokens", 0)) or 0) for item in usage)
    packed_bytes = sum(int(value) for value in field["mumbrane"]["byte_lengths"].values())
    fieldir_bytes = (workspace / "runtime-state" / "generation" / "fieldir.json").stat().st_size
    source_bytes = sum(int(item["bytes"]) for item in _read(workspace / "source-manifest.json"))
    inventory = {"canonical_units": field["units"], "source_units": source_units, "entity_concept_units": len(entity_ids),
                 "proposition_units": len(atom_keys), "operator_units": field["sidecar_factors"], "opaque_units": selected["filler_count"],
                 "ports": field["ports"], "clamps": len(atom_keys), "signed_factors": field["sidecar_factors"],
                 "selected_semantic_groups": len(selected_groups), "python_docs_groups": docs, "pep_groups": peps,
                 "m3_calls": len([item for item in responses if not item.get("skipped")]), "m3_input_tokens": input_tokens,
                 "m3_output_tokens": output_tokens, "source_bytes": source_bytes, "packed_mumbrane_bytes": packed_bytes,
                 "fieldir_bytes": fieldir_bytes, "generation_hash": field["generation_hash"]}
    _write(workspace / "mumbrane-inventory.json", inventory)
    _write(workspace / "build-report.json", {"build_status": "constructed_with_limitation", **inventory,
        "scope": "construction_and_integrity_only", "first_construction_limitation": "no M3-proposed signed factor survived independent critic agreement; no optimizer claim is authorized"})
    _event(workspace, "report", result="ok")


STAGES = {"model-check": model_check, "source-pin": source_pin, "source-audit": source_audit, "chunk-build": chunk_build,
          "compiler-freeze": compiler_freeze, "source-compile": source_compile, "transaction-build": transaction_build,
          "field-commit": field_commit, "field-verify": field_verify, "report": report}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("command", choices=(*STAGES, "run-all")); parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE); parser.add_argument("--target-units", type=int, default=8192); parser.add_argument("--max-chunks", type=int); parser.add_argument("--workers", type=int, default=4); args = parser.parse_args(argv)
    workspace = args.workspace.resolve(); workspace.mkdir(parents=True, exist_ok=True)
    sequence = ("model-check", "source-pin", "source-audit", "chunk-build", "compiler-freeze", "source-compile", "transaction-build", "field-commit", "field-verify", "report") if args.command == "run-all" else (args.command,)
    for name in sequence:
        if name == "transaction-build": STAGES[name](workspace, args.target_units)
        elif name == "source-compile": STAGES[name](workspace, args.max_chunks, args.workers)
        else: STAGES[name](workspace)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
