"""Bounded same-session occurrence resolution."""

from __future__ import annotations

import re


def words(value: str) -> set[str]: return set(re.findall(r"[\w]+", value.casefold())) - {"the", "a", "an", "is", "are", "it", "that", "this", "do", "does", "can", "we", "supported", "permitted"}


def eligible(occurrences: dict, tenant: str, reality: str, session: str, *, include_weight: bool = True) -> list[dict]:
    rows = [row for row in occurrences.values() if row.get("active") and row["tenant_id"] == tenant and row["reality_id"] == reality and (include_weight and row["tier"] == "weight" or row.get("session_id") == session)]
    return sorted(rows, key=lambda row: (-row["recency"], row["occurrence_id"]))[:32]


def resolve(text: str, candidates: list[dict]) -> tuple[str, tuple[str, ...], float]:
    query = words(text); scored = []
    for row in candidates:
        label = words(row["label"]); score = len(query & label) / max(1, len(query | label));
        if score: scored.append((score, row["recency"], row["occurrence_id"]))
    scored.sort(reverse=True)
    if not scored:
        if re.search(r"\b(it|that|this|one)\b", text.casefold()) and len(candidates) == 1: return "existing", (candidates[0]["occurrence_id"],), 1.0
        return "new", (), 1.0
    top = scored[0][0]; winners = tuple(row[2] for row in scored if row[0] == top)
    return ("existing", winners, top - (scored[1][0] if len(scored) > 1 else 0.0)) if len(winners) == 1 else ("ambiguous", winners, 0.0)
