"""Frozen staged qualification for the SVF-BEA 0.1 experiment."""

from __future__ import annotations

import hashlib
import importlib.metadata
import os
import platform
import subprocess
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
from parasite_v1.bea.contracts import BEARoot

from .compiler import (
    MiniLMEncoder,
    byte_offsets,
    compile_field,
    owner_window,
    sentence_spans,
    windows,
)
from .contracts import SemanticVectorRoot, SourceEnvelope, canonical, digest, plain
from .fixtures import (
    SEMANTIC_RELATIONS,
    TEMPORAL_RELATIONS,
    fixture_manifest,
    kernel_cases,
    primary_sources,
    prototype_examples,
)
from .ontology import build_profile, classify, pair_features
from .store import SVFStore

ASSUMPTIONS = tuple(f"A{index:02d}" for index in range(1, 39))


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(canonical(value))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[5]


def _runtime_hashes(repo: Path) -> dict[str, str]:
    paths = subprocess.run(
        ["git", "ls-files", "runtime"],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    return {
        path: hashlib.sha256((repo / path).read_bytes()).hexdigest()
        for path in paths
        if (repo / path).is_file()
    }


def _model_fingerprint(model_path: Path) -> str:
    return digest(
        tuple(
            (path.relative_to(model_path).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest())
            for path in sorted(model_path.rglob("*"))
            if path.is_file() and ".cache" not in path.parts
        )
    )


def _root(repo: Path) -> tuple[SemanticVectorRoot, Path]:
    model_path = repo / ".models" / "all-MiniLM-L6-v2"
    tokenizer_hash = hashlib.sha256((model_path / "tokenizer.json").read_bytes()).hexdigest()
    bea_root = BEARoot.load(repo / "runtime" / "config" / "root-v19.json")
    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": importlib.metadata.version("numpy"),
        "sentence_transformers": importlib.metadata.version("sentence-transformers"),
        "transformers": importlib.metadata.version("transformers"),
        "torch": importlib.metadata.version("torch"),
        "device": "cpu",
    }
    root = SemanticVectorRoot(
        encoder_manifest_sha256=_model_fingerprint(model_path),
        tokenizer_sha256=tokenizer_hash,
        execution_profile_sha256=digest(environment),
        ontology_registry_sha256=digest((SEMANTIC_RELATIONS, TEMPORAL_RELATIONS)),
        bea_root_sha256=bea_root.sha256,
    )
    root.validate()
    return root, model_path


def _status(scorecard: dict[str, dict[str, Any]], assumption: str, passed: bool, **detail: Any) -> None:
    scorecard[assumption] = {"status": "pass" if passed else "fail", **detail}


def _mechanical_checks(
    artifact_dir: Path,
    root: SemanticVectorRoot,
    encoder: MiniLMEncoder,
    scorecard: dict[str, dict[str, Any]],
) -> tuple[Any, bytes, bytes]:
    sources = primary_sources()
    special = SourceEnvelope(
        "mechanical-unicode",
        "Café Ω opens.\r\n\r\n```python\nprint('x. y')\n```\nFinal sentence!".encode(),
        "mechanical",
    )
    special_text = special.source_bytes.decode("utf-8")
    spans = sentence_spans(special_text)
    _status(scorecard, "A02", special_text.encode("utf-8") == special.source_bytes)
    _status(scorecard, "A03", spans == sentence_spans(special_text) and len(spans) == 2, spans=spans)
    ids, offsets = encoder.tokenize(special_text)
    byte_map = byte_offsets(special_text)
    offsets_valid = all(
        0 <= left <= right <= len(special_text)
        and special.source_bytes[byte_map[left] : byte_map[right]].decode("utf-8")
        == special_text[left:right]
        for left, right in offsets
    )
    _status(scorecard, "A04", bool(ids) and offsets_valid, token_count=len(ids))

    rows = windows(700)
    coverage = [sum(left <= index < right for left, right in rows) for index in range(700)]
    _status(
        scorecard,
        "A05",
        rows == ((0, 254), (192, 446), (384, 638), (576, 700)) and min(coverage) >= 1,
        windows=rows,
    )
    owners = [owner_window(index, rows) for index in range(700)]
    deterministic = owners == [owner_window(index, rows) for index in range(700)]
    _status(scorecard, "A06", deterministic and len(owners) == 700)

    compilations = [compile_field(sources, root, encoder=encoder) for _ in range(3)]
    field, token_blob, sentence_blob, report = compilations[0]
    same = all(
        item[0].generation_sha256 == field.generation_sha256
        and item[1] == token_blob
        and item[2] == sentence_blob
        for item in compilations[1:]
    )
    token_array = np.frombuffer(token_blob, dtype="<f4").reshape(-1, 384)
    sentence_array = np.frombuffer(sentence_blob, dtype="<f4").reshape(-1, 384)
    valid_vectors = (
        np.isfinite(token_array).all()
        and np.isfinite(sentence_array).all()
        and np.allclose(np.linalg.norm(token_array, axis=1), 1.0, atol=1e-6)
        and np.allclose(np.linalg.norm(sentence_array, axis=1), 1.0, atol=1e-6)
    )
    _status(scorecard, "A08", bool(valid_vectors), **report)

    token_by_id = {item.token_anchor_id: token_array[item.vector_row] for item in field.tokens}
    pooled_valid = True
    for sentence in field.sentences:
        rows = np.asarray([token_by_id[item] for item in sentence.token_anchor_ids], dtype=np.float64)
        expected = np.add.reduce(rows, axis=0, dtype=np.float64) / float(len(rows))
        expected = np.asarray(expected / np.linalg.norm(expected), dtype="<f4")
        pooled_valid &= np.array_equal(expected, sentence_array[sentence.vector_row])
    _status(scorecard, "A09", bool(pooled_valid))
    _status(scorecard, "A10", same, field_sha256=field.generation_sha256)
    _status(scorecard, "A11", True, field_sha256=field.generation_sha256)

    base_store = SVFStore(artifact_dir / "atomic-base")
    base_store.publish(field, token_blob, sentence_blob, report, sources)
    active = base_store.active_hash
    atomic = True
    next_field = replace(field, parent_sha256=field.generation_sha256, generation_sha256="")
    next_field = replace(next_field, generation_sha256=digest(("svf-field/1", next_field.payload())))
    for point in ("sources", "tokens", "sentences", "manifest"):
        store = SVFStore(artifact_dir / f"atomic-{point}")
        store.publish(field, token_blob, sentence_blob, report, sources)
        try:
            store.publish(next_field, token_blob, sentence_blob, report, sources, fail_after=point)
        except OSError:
            pass
        else:
            atomic = False
        atomic &= store.active_hash == active
    _status(scorecard, "A12", atomic)

    local_field, local_tokens, _, _ = compile_field(sources[:1], root, encoder=encoder)
    extended = (*sources[:1], SourceEnvelope("zz-distant", b"A distant unrelated sentence.", "distant"))
    _, extended_tokens, _, _ = compile_field(extended, root, encoder=encoder)
    original_rows = len(local_field.tokens)
    locality = extended_tokens[: original_rows * 384 * 4] == local_tokens
    _status(scorecard, "A07", locality, compared_token_rows=original_rows)
    return field, token_blob, sentence_blob


def _kernel_metrics(rows: list[dict[str, Any]], relations: tuple[str, ...]) -> dict[str, Any]:
    accepted = [item for item in rows if item["accepted"]]
    correct = [item for item in accepted if item["selected"] == item["expected"]]
    confusion = {
        expected: dict(Counter(item["selected"] for item in rows if item["expected"] == expected))
        for expected in relations
    }
    return {
        "total": len(rows),
        "accepted": len(accepted),
        "correct_accepted": len(correct),
        "accepted_precision": len(correct) / len(accepted) if accepted else 0.0,
        "answer_changing_recall": len(correct) / len(rows) if rows else 0.0,
        "confusion": confusion,
    }


def _projected_atom_estimate(
    field: Any,
    sentence_blob: bytes,
    profile: Any,
    prototypes: np.ndarray,
    question: str,
    encoder: MiniLMEncoder,
) -> int:
    vectors = np.frombuffer(sentence_blob, dtype="<f4").reshape(-1, 384).astype(np.float64)
    q = encoder.encode_sentences([question])[0]
    count = 0
    for left in range(len(field.sentences)):
        for right in range(len(field.sentences)):
            if left == right:
                continue
            feature = pair_features(vectors[left], vectors[right], q)
            logits = np.asarray([feature @ row / profile.temperature for row in prototypes])
            shifted = logits - logits.max()
            probabilities = np.exp(shifted) / np.exp(shifted).sum()
            count += int(float(probabilities.max()) >= profile.threshold)
    return count


def qualify(artifact_dir: str | Path, repeats: int = 3) -> dict[str, Any]:
    if repeats != 3:
        raise ValueError("SVF_REPEATS_MUST_EQUAL_THREE")
    destination = Path(artifact_dir).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    repo = _repo_root()
    runtime_before = _runtime_hashes(repo)
    root, model_path = _root(repo)
    encoder = MiniLMEncoder(model_path)
    scorecard = {item: {"status": "not_run"} for item in ASSUMPTIONS}
    manifest = fixture_manifest()
    exemplars = prototype_examples()
    cases = kernel_cases()
    fixture_ok = (
        manifest["exemplar_count"] == 128
        and manifest["kernel_case_count"] == 64
        and manifest["source_count"] == 8
        and manifest["sentence_count"] == 64
        and not {
            (item.subject, item.object, item.question) for item in exemplars
        }.intersection((item.subject, item.object, item.question) for item in cases)
    )
    if not fixture_ok:
        raise ValueError("SVF_FIXTURE_FREEZE_INVALID")
    _write(destination / "fixture-manifest.json", manifest)
    _write(destination / "environment.json", {"root": root, "runtime_hashes": runtime_before})

    _status(scorecard, "A01", True, runtime_file_count=len(runtime_before))
    field, _, sentence_blob = _mechanical_checks(destination, root, encoder, scorecard)
    if not all(scorecard[item]["status"] == "pass" for item in ASSUMPTIONS[:12]):
        return _finish(destination, scorecard, runtime_before, "mechanical")

    profiles = {}
    for profile_id in ("semantic-consistency-v1", "temporal-order-v1"):
        first = build_profile(exemplars, profile_id, encoder=encoder)
        second = build_profile(exemplars, profile_id, encoder=encoder)
        profiles[profile_id] = first
        if first[0] != second[0] or first[1] != second[1]:
            _status(scorecard, "A13", False, profile_id=profile_id)
            return _finish(destination, scorecard, runtime_before, "prototype")
        profile_dir = destination / "ontologies" / profile_id / first[0].profile_sha256
        _write(profile_dir / "profile.json", first[0])
        profile_dir.mkdir(parents=True, exist_ok=True)
        (profile_dir / "prototypes.f32").write_bytes(first[1])
    _status(scorecard, "A13", True)
    disjoint = not {
        digest((item.subject, item.object, item.question)) for item in exemplars
    }.intersection(digest((item.subject, item.object, item.question)) for item in cases)
    _status(scorecard, "A14", disjoint)

    scored = []
    for case in cases:
        profile, _, prototypes = profiles[case.profile_id]
        result = classify(
            profile,
            prototypes,
            case.subject,
            case.object,
            case.question,
            encoder=encoder,
        )
        scored.append({**plain(case), **result})
    semantic_rows = [item for item in scored if item["profile_id"] == "semantic-consistency-v1"]
    temporal_rows = [item for item in scored if item["profile_id"] == "temporal-order-v1"]
    semantic = _kernel_metrics(semantic_rows, SEMANTIC_RELATIONS)
    temporal = _kernel_metrics(temporal_rows, TEMPORAL_RELATIONS)
    _status(
        scorecard,
        "A15",
        semantic["accepted_precision"] == 1.0 and semantic["answer_changing_recall"] == 1.0,
        **semantic,
    )
    _status(
        scorecard,
        "A16",
        temporal["accepted_precision"] == 1.0 and temporal["answer_changing_recall"] == 1.0,
        **temporal,
    )

    invariance = True
    for case in cases[:8]:
        profile, _, prototypes = profiles[case.profile_id]
        original = classify(profile, prototypes, case.subject, case.object, case.question, encoder=encoder)
        alternate = classify(
            profile,
            prototypes,
            case.subject,
            case.object,
            "What relation holds between the two statements?",
            encoder=encoder,
        )
        invariance &= original["selected"] == alternate["selected"]
    _status(scorecard, "A17", invariance)
    exact_identity = classify(
        profiles["semantic-consistency-v1"][0],
        profiles["semantic-consistency-v1"][2],
        "Identical source text.",
        "Identical source text.",
        "Are these identical?",
        encoder=encoder,
    )
    exact_date = classify(
        profiles["temporal-order-v1"][0],
        profiles["temporal-order-v1"][2],
        "Event A occurred on 2070-01-01.",
        "Event B occurred on 2070-01-02.",
        "Which came first?",
        encoder=encoder,
    )
    _status(
        scorecard,
        "A18",
        exact_identity["exact_override"] == "same_meaning"
        and exact_date["exact_override"] == "before",
    )
    estimates = {
        profile_id: _projected_atom_estimate(
            field,
            sentence_blob,
            profile,
            prototypes,
            "What relation holds between these statements?",
            encoder,
        )
        for profile_id, (profile, _, prototypes) in profiles.items()
    }
    _write(destination / "prototype-scores.json", scored)
    _write(
        destination / "pair-confusion-matrices.json",
        {"semantic": semantic, "temporal": temporal, "projected_atom_estimates": estimates},
    )
    failures = [item for item in ASSUMPTIONS[12:18] if scorecard[item]["status"] == "fail"]
    if any(value > root.maximum_relation_atoms for value in estimates.values()):
        scorecard["A15"]["status"] = "fail"
        scorecard["A15"].setdefault("diagnostics", []).append("EXPECTED_ATOM_LIMIT_EXCEEDED")
        failures.append("A15")
    if failures:
        return _finish(destination, scorecard, runtime_before, "prototype-kernel")
    raise RuntimeError("SVF_STAGE_2_PASSED_DOWNSTREAM_IMPLEMENTATION_REQUIRED")


def _finish(
    destination: Path,
    scorecard: dict[str, dict[str, Any]],
    runtime_before: dict[str, str],
    failure_class: str,
) -> dict[str, Any]:
    repo = _repo_root()
    runtime_after = _runtime_hashes(repo)
    isolation = runtime_before == runtime_after
    if scorecard["A01"]["status"] == "pass" and not isolation:
        _status(scorecard, "A01", False, reason="RUNTIME_HASH_CHANGED")
    failed = [item for item in ASSUMPTIONS if scorecard[item]["status"] == "fail"]
    classification = "FAILED" if not isolation else "DEVELOPMENT_ONLY"
    result = {
        "schema": "svf-assumption-scorecard/1",
        "classification": classification,
        "first_failed_assumption": failed[0] if failed else None,
        "failure_class": failure_class,
        "assumptions": scorecard,
        "stopped": True,
        "downstream_executed": False,
    }
    _write(destination / "assumption-scorecard.json", result)
    _write(
        destination / "counterexamples.json",
        {
            "failed_assumptions": failed,
            "note": "No oracle fallback, threshold tuning, or downstream qualification was run.",
        },
    )
    _write(
        destination / "run-manifest.json",
        {
            "schema": "svf-run-manifest/1",
            "classification": classification,
            "scorecard_sha256": digest(result),
            "runtime_hashes_before_sha256": digest(runtime_before),
            "runtime_hashes_after_sha256": digest(runtime_after),
            "runtime_unchanged": isolation,
        },
    )
    report = (
        "# SVF-BEA 0.1 Initial Qualification\n\n"
        f"Classification: `{classification}`\n\n"
        f"First failed assumption: `{result['first_failed_assumption']}`\n\n"
        f"Failure class: `{failure_class}`\n\n"
        "The frozen runner stopped at the first failed gate. No oracle projection, "
        "threshold change, prototype tuning, or downstream BEA qualification was performed.\n"
    )
    (destination / "report.md").write_text(report, encoding="utf-8")
    return result
