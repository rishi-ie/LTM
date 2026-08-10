"""Fresh, deterministic external-panel selection without runtime imports."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import tarfile
import zipfile
from pathlib import Path

from .contracts import Anchor, RawCase, Relation


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _short(items: list[RawCase], source: str, excluded: set[str]) -> list[RawCase]:
    eligible = [item for item in items if len(re.findall(r"\w+|[^\w\s]", item.text)) <= 128 and item.case_id not in excluded]
    return sorted(eligible, key=lambda item: hashlib.sha256((source + item.case_id + item.text).encode()).hexdigest())[:100]


def _pair(case_id: str, family: str, left: str, right: str, operator: str | None) -> RawCase:
    text = f"Premise: {left}\nHypothesis: {right}"
    left_start, right_start = text.index(left), text.index(right)
    anchors = (Anchor(f"claim:{case_id}:premise", left, "claim", left_start, left_start + len(left)), Anchor(f"claim:{case_id}:hypothesis", right, "claim", right_start, right_start + len(right)))
    relations = () if operator is None else (Relation(operator, (("evidence", anchors[0].element_id), ("claim", anchors[1].element_id)), 0, len(text)),)
    return RawCase(case_id, text, anchors, relations, "accept" if operator else "clarification_required", family)


def _snli(path: Path) -> list[RawCase]:
    with zipfile.ZipFile(path) as archive:
        member = next(name for name in archive.namelist() if name.endswith("snli_1.0_test.jsonl"))
        rows = [json.loads(line) for line in archive.read(member).decode().splitlines() if line]
    labels = {"entailment": "supports", "contradiction": "opposes", "neutral": None}
    return [_pair(f"snli-{row['pairID']}", "external-snli", row["sentence1"], row["sentence2"], labels[row["gold_label"]]) for row in rows if row.get("gold_label") in labels]


def _gap(path: Path) -> list[RawCase]:
    output: list[RawCase] = []
    for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines(), delimiter="\t"):
        target = "A" if row["A-coref"] == "TRUE" else "B" if row["B-coref"] == "TRUE" else None
        if not target:
            continue
        text, pronoun, entity = row["Text"], row["Pronoun"], row[target]
        first, second = text.index(pronoun), text.index(entity)
        anchors = (Anchor(f"question:gap-{row['ID']}:mention", pronoun, "question", first, first + len(pronoun)), Anchor(f"entity:gap-{row['ID']}:entity", entity, "entity", second, second + len(entity)))
        output.append(RawCase(f"gap-{row['ID']}", text, anchors, (Relation("refers_to", (("mention", anchors[0].element_id), ("entity", anchors[1].element_id)), 0, len(text)),), "accept", "external-gap"))
    return output


def _proofwriter(path: Path) -> list[RawCase]:
    output: list[RawCase] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        row = json.loads(line); theory = str(row.get("theory", row.get("context", ""))).strip(); question = str(row.get("question", row.get("query", ""))).strip(); label = str(row.get("label", row.get("answer", ""))).lower()
        packed = str(row.get("translation", {}).get("en", ""))
        if packed:
            match = re.search(r"\$question\$\s*=\s*(.*?)\s*;\s*\$context\$\s*=\s*(.*)", packed)
            if match:
                question, theory = match.group(1).strip(), match.group(2).strip()
        if not theory or not question:
            continue
        operator = "supports" if label in {"entailment", "true", "1"} else "opposes" if label in {"contradiction", "false", "0"} else None
        output.append(_pair(f"proofwriter-{number}", "external-proofwriter", theory, question, operator))
    return output


def _scifact(path: Path) -> list[RawCase]:
    with tarfile.open(path) as archive:
        members = {Path(member.name).name: member for member in archive.getmembers()}; claim_members = [member for name, member in members.items() if name in {"claims_dev.jsonl", "claims_train.jsonl", "claims_test.jsonl"}]; corpus_member = next(member for name, member in members.items() if name.startswith("corpus"))
        claims = [json.loads(line) for member in claim_members for line in archive.extractfile(member).read().decode().splitlines() if line]  # type: ignore[union-attr]
        corpus = {str(row["doc_id"]): row for row in (json.loads(line) for line in archive.extractfile(corpus_member).read().decode().splitlines() if line)}  # type: ignore[union-attr]
    output: list[RawCase] = []
    for row in claims:
        for doc_id, entries in row.get("evidence", {}).items():
            if not entries or doc_id not in corpus:
                continue
            entry, sentences = entries[0], corpus[doc_id].get("abstract", []); excerpt = " ".join(sentences[index] for index in entry.get("sentences", []) if index < len(sentences)).strip()
            if excerpt:
                output.append(_pair(f"scifact-{row['id']}-{doc_id}", "external-scifact", excerpt, row["claim"], "supports" if entry.get("label") == "SUPPORT" else "opposes" if entry.get("label") == "CONTRADICT" else None))
    return output


def fresh_external(cache: Path, prior_gold: Path) -> tuple[list[RawCase], dict]:
    files = {"snli": cache / "snli.zip", "gap": cache / "gap.tsv", "proofwriter": cache / "proofwriter.jsonl", "scifact": cache / "scifact.tar.gz"}
    if not all(path.exists() for path in files.values()):
        raise RuntimeError("G2_16_PINNED_EXTERNAL_SOURCE_MISSING")
    prior = {json.loads(line)["case_id"] for line in prior_gold.read_text(encoding="utf-8").splitlines() if line and json.loads(line)["case_id"].split("-", 1)[0] in files}
    panels = {"snli": _short(_snli(files["snli"]), "snli", prior), "gap": _short(_gap(files["gap"]), "gap", prior), "proofwriter": _short(_proofwriter(files["proofwriter"]), "proofwriter", prior), "scifact": _short(_scifact(files["scifact"]), "scifact", prior)}
    if any(len(panel) != 100 for panel in panels.values()):
        raise RuntimeError("G2_16_EXTERNAL_PANEL_INSUFFICIENT")
    return [case for name in ("snli", "gap", "proofwriter", "scifact") for case in panels[name]], {"source_sha256": {name: _sha(path) for name, path in files.items()}, "counts": {name: len(panel) for name, panel in panels.items()}, "r12_source_ids_excluded": len(prior)}
