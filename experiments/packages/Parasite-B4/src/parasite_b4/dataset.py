"""Pinned FOLIO/P-FOLIO adapters used by B4-R2.

No labels or human derivations are ever returned by ``runtime_public_rows``.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from .fol import FormulaError, parse, supported_reason

FOLIO_SHA256 = "06c24f8ba79d832314394525e55ce29ffef4ad52384f0f6ae2cfe7dada89d6c7"
PFOLIO_SHA256 = "0d06313a5215c36847fba83438345d1f7017d206298595c8513e16584ed04014"
EXPECTED = {"train": (1001, 340), "validation": (203, 73), "test": (226, 74)}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_archives(data: Path, supplied: Path | None = None) -> tuple[Path, Path]:
    """Copy already downloaded official archives into the ignored attempt root."""
    data.mkdir(parents=True, exist_ok=True)
    targets = (data / "folio-b4.zip", data / "p-folio-b4.zip")
    if supplied:
        source = (supplied / "folio-b4.zip", supplied / "p-folio-b4.zip")
        for src, dst in zip(source, targets, strict=True):
            if not dst.exists():
                if not src.exists():
                    raise FileNotFoundError(src)
                shutil.copy2(src, dst)
    for path, expected in zip(targets, (FOLIO_SHA256, PFOLIO_SHA256), strict=True):
        if not path.exists() or sha256(path) != expected:
            raise ValueError(f"ARCHIVE_HASH_MISMATCH:{path.name}")
    return targets


def _jsonl(blob: bytes) -> list[dict[str, Any]]:
    return [json.loads(line) for line in blob.decode("utf-8", errors="strict").splitlines() if line.strip()]


def folio_splits(archive: Path) -> dict[str, list[dict[str, Any]]]:
    with zipfile.ZipFile(archive) as source:
        result = {}
        for split in EXPECTED:
            name = f"FOLIO/folio_{split}.jsonl"
            result[split] = _jsonl(source.read(name))
    for split, rows in result.items():
        worlds = len({row["story_id"] for row in rows})
        if (len(rows), worlds) != EXPECTED[split]:
            raise ValueError(f"FOLIO_SCHEMA_COUNT:{split}:{len(rows)}:{worlds}")
    return result


def pfolio_rows(archive: Path) -> list[dict[str, str]]:
    with zipfile.ZipFile(archive) as source:
        names = [name for name in source.namelist() if name.lower().endswith(".csv") and not name.startswith("__MACOSX/")]
        if len(names) != 1:
            raise ValueError("PFOLIO_SCHEMA")
        return list(csv.DictReader(io.TextIOWrapper(source.open(names[0]), encoding="utf-8-sig")))


def audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    reasons: Counter[str] = Counter()
    eligible = 0
    details: list[dict[str, Any]] = []
    for row in rows:
        formulas = folio_formulas(row["premises-FOL"]) + [row["conclusion-FOL"]]
        row_reasons: list[str] = []
        for source in formulas:
            try:
                parsed = parse(source)
                reason = supported_reason(parsed)
                if reason:
                    row_reasons.append(reason)
            except FormulaError as error:
                row_reasons.append(f"parse_{error}")
        if not row_reasons:
            eligible += 1
        else:
            reasons.update(set(row_reasons))
        details.append({"example_id": row["example_id"], "story_id": row["story_id"], "eligible": not row_reasons, "reasons": sorted(set(row_reasons))})
    return {"eligible": eligible, "total": len(rows), "eligible_fraction": eligible / len(rows) if rows else 0.0, "unsupported_constructs": dict(sorted(reasons.items())), "rows": details}


def runtime_public_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{
        "example_id": row["example_id"], "story_id": row["story_id"],
        "premises_fol": folio_formulas(row["premises-FOL"]), "conclusion_fol": row["conclusion-FOL"],
        "premises_text": row["premises"], "conclusion_text": row["conclusion"],
    } for row in rows]


def evaluator_gold_rows(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    return [{"example_id": row["example_id"], "label": row["label"], "story_id": row["story_id"]} for row in rows]


def folio_formulas(value: str | list[str]) -> list[str]:
    """FOLIO stores one premise formula per newline in a single text field."""
    return [item.strip() for item in (value.splitlines() if isinstance(value, str) else value) if item.strip()]


def pfolio_audit(rows: list[dict[str, str]], test_story_ids: set[str | int]) -> dict[str, Any]:
    test_ids = {str(item) for item in test_story_ids}
    selected = [row for row in rows if row.get("story_id") in test_ids]
    statuses = Counter((row.get("proof_correctness") or "BLANK").strip() for row in selected)
    nonblank = [row for row in selected if (row.get("Derivation - Corrected") or row.get("Derivation") or "").strip()]
    depths = Counter((row.get("Derivation index") or "").strip() for row in nonblank)
    deep = [row for row in nonblank if int((row.get("Derivation index") or "0").replace("D", "") or 0) >= 15]
    return {"matched_rows": len(selected), "matched_stories": len({row.get("story_id") for row in selected}), "proof_statuses": dict(statuses), "nonblank_derivations": len(nonblank), "depth_15_20_rows": len(deep), "depth_15_20_stories": len({row.get("story_id") for row in deep}), "derivation_depths": dict(depths)}
