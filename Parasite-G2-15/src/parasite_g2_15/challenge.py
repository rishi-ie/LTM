"""Independent G2.15-R7 challenge-corpus construction.

The runtime never imports this module.  It runs before the frozen prediction
stage and produces separately stored public and evaluator-only rows.
"""

from __future__ import annotations

import csv
import json
import re
import tarfile
import urllib.request
import zipfile
from dataclasses import asdict
from pathlib import Path

from .contracts import Anchor, RawCase, Relation
from .util import digest

_SOURCES = {
    "snli": "https://nlp.stanford.edu/projects/snli/snli_1.0.zip",
    "gap": "https://raw.githubusercontent.com/google-research-datasets/gap-coreference/master/gap-development.tsv",
    "proofwriter": "https://huggingface.co/datasets/D3xter1922/proofwriter-dataset/resolve/2f7fce2d122b85203d2a2e2db6b2a9137fb924e2/data-dev.jsonl",
    "scifact": "https://scifact.s3-us-west-2.amazonaws.com/release/latest/data.tar.gz",
}


def _download(url: str, path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "ltm-g2-15-r7"})
    with urllib.request.urlopen(request, timeout=90) as response:
        path.write_bytes(response.read())


def _anchor(case_id: str, name: str, text: str, kind: str, token: str) -> Anchor:
    start = text.index(token)
    return Anchor(f"{kind}:{case_id}:{name}", token, kind, start, start + len(token))


def _pair(case_id: str, family: str, left: str, right: str, relation: str | None) -> RawCase:
    text = f"Premise: {left}\nHypothesis: {right}"
    anchors = (
        _anchor(case_id, "premise", text, "claim", left),
        _anchor(case_id, "hypothesis", text, "claim", right),
    )
    relations = () if relation is None else (
        Relation(relation, (("evidence", anchors[0].anchor_id), ("claim", anchors[1].anchor_id)), 0, len(text)),
    )
    return RawCase(case_id, text, anchors, relations, "accept" if relation else "clarification_required", family)


def _stable(items: list[RawCase], count: int, source: str) -> list[RawCase]:
    eligible = [item for item in items if len(re.findall(r"\w+|[^\w\s]", item.text)) <= 128]
    rows = sorted(eligible, key=lambda item: digest((source, item.text, item.case_id)))[:count]
    if len(rows) != count:
        raise RuntimeError(f"G2_15_R7_{source.upper()}_INSUFFICIENT_ELIGIBLE")
    return rows


def _snli(path: Path) -> list[RawCase]:
    with zipfile.ZipFile(path) as archive:
        member = next(name for name in archive.namelist() if name.endswith("snli_1.0_test.jsonl"))
        rows = [json.loads(line) for line in archive.read(member).decode().splitlines() if line]
    result: list[RawCase] = []
    labels = {"entailment": "supports", "contradiction": "opposes", "neutral": None}
    for row in rows:
        label = labels.get(row.get("gold_label"))
        if row.get("gold_label") not in labels:
            continue
        result.append(_pair(f"snli-{row['pairID']}", "external-snli", row["sentence1"], row["sentence2"], label))
    return _stable(result, 100, "snli")


def _gap(path: Path) -> list[RawCase]:
    result: list[RawCase] = []
    for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines(), delimiter="\t"):
        target = "A" if row["A-coref"] == "TRUE" else "B" if row["B-coref"] == "TRUE" else None
        if target is None:
            continue
        text = row["Text"]
        pronoun = row["Pronoun"]
        entity = row[target]
        anchors = (
            _anchor(row["ID"], "mention", text, "question", pronoun),
            _anchor(row["ID"], "entity", text, "entity", entity),
        )
        relation = Relation("refers_to", (("mention", anchors[0].anchor_id), ("entity", anchors[1].anchor_id)), 0, len(text))
        result.append(RawCase(f"gap-{row['ID']}", text, anchors, (relation,), "accept", "external-gap"))
    return _stable(result, 100, "gap")


def _proofwriter(path: Path) -> list[RawCase]:
    result: list[RawCase] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines()):
        row = json.loads(line)
        translation = row.get("translation", {})
        packed = str(translation.get("en", ""))
        theory = str(row.get("theory", row.get("context", ""))).strip()
        question = str(row.get("question", row.get("query", ""))).strip()
        label = str(row.get("label", row.get("answer", ""))).lower()
        if packed:
            answer = re.search(r"\$answer\$\s*;.*?\$question\$\s*=\s*(.*?)\s*;\s*\$context\$\s*=\s*(.*)", packed)
            if answer:
                label_match = re.search(r"\$answer\$\s*=\s*([^;]+)", str(translation.get("ro", "")))
                label = label_match.group(1).strip().lower() if label_match else label
                question, theory = answer.group(1).strip(), answer.group(2).strip()
        if not theory or not question:
            continue
        relation = "supports" if label in {"entailment", "true", "1"} else "opposes" if label in {"contradiction", "false", "0"} else None
        result.append(_pair(f"proofwriter-{number}", "external-proofwriter", theory, question, relation))
    return _stable(result, 100, "proofwriter")


def _scifact(path: Path) -> list[RawCase]:
    with tarfile.open(path) as archive:
        members = {Path(member.name).name: member for member in archive.getmembers()}
        claims_member = next(member for name, member in members.items() if name.startswith("claims_dev"))
        corpus_member = next(member for name, member in members.items() if name.startswith("corpus"))
        claims = [json.loads(line) for line in archive.extractfile(claims_member).read().decode().splitlines() if line]  # type: ignore[union-attr]
        corpus = {str(row["doc_id"]): row for row in (json.loads(line) for line in archive.extractfile(corpus_member).read().decode().splitlines() if line)}  # type: ignore[union-attr]
    result: list[RawCase] = []
    for row in claims:
        evidence = row.get("evidence", {})
        for doc_id, entries in evidence.items():
            if not entries or doc_id not in corpus:
                continue
            entry = entries[0]
            sentences = corpus[doc_id].get("abstract", [])
            indexes = entry.get("sentences", [])
            excerpt = " ".join(sentences[index] for index in indexes if index < len(sentences)).strip()
            if not excerpt:
                continue
            relation = "supports" if entry.get("label") == "SUPPORT" else "opposes" if entry.get("label") == "CONTRADICT" else None
            result.append(_pair(f"scifact-{row['id']}-{doc_id}", "external-scifact", excerpt, row["claim"], relation))
    return _stable(result, 100, "scifact")


def external_cases(cache: Path, *, allow_network: bool) -> tuple[list[RawCase], dict]:
    files = {name: cache / ("snli.zip" if name == "snli" else "gap.tsv" if name == "gap" else "proofwriter.jsonl" if name == "proofwriter" else "scifact.tar.gz") for name in _SOURCES}
    for name, path in files.items():
        if not path.exists() and not allow_network:
            raise RuntimeError(f"G2_15_R7_EXTERNAL_SOURCE_MISSING:{name}")
        _download(_SOURCES[name], path)
    panels = {"snli": _snli(files["snli"]), "gap": _gap(files["gap"]), "proofwriter": _proofwriter(files["proofwriter"]), "scifact": _scifact(files["scifact"])}
    hashes = {name: digest(path.read_bytes().hex()) for name, path in files.items()}
    return [case for name in sorted(panels) for case in panels[name]], {"sources": _SOURCES, "sha256": hashes, "counts": {name: len(rows) for name, rows in panels.items()}}


def load_authored(path: Path) -> list[RawCase]:
    """Load externally authored, independently adjudicated raw-case gold."""
    if not path.exists():
        raise RuntimeError("G2_15_R7_AUTHORED_GOLD_MISSING")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    cases = [RawCase(row["case_id"], row["text"], tuple(Anchor(**item) for item in row["anchors"]), tuple(Relation(**{**item, "arguments": tuple(tuple(argument) for argument in item["arguments"])}) for item in row["relations"]), row["disposition"], row["family"]) for row in rows]
    if len(cases) != 400 or len({case.case_id for case in cases}) != 400:
        raise RuntimeError("G2_15_R7_AUTHORED_COUNT_OR_ID_FAILURE")
    return cases


def public_rows(cases: list[RawCase]) -> list[dict]:
    return [{"case_id": case.case_id, "text": case.text, "family": case.family} for case in cases]


def gold_rows(cases: list[RawCase]) -> list[dict]:
    return [asdict(case) for case in cases]
