from __future__ import annotations

import re
from dataclasses import dataclass

from .contracts import EphemeralFactorBundle, RetrievedSource, SemanticQuery, stable_hash


@dataclass(frozen=True, slots=True)
class ExactFactor:
    source_hash: str
    expression: str
    polarity: int = 1
    weight: float = 1.0
    factor_id: str = ""


class AdapterError(ValueError): pass


class Adapter:
    def __init__(self, adapter_id: str, revision: str, parser): self.adapter_id, self.revision, self.parser = adapter_id, revision, parser
    def build(self, query: SemanticQuery, sources: tuple[RetrievedSource, ...]) -> EphemeralFactorBundle:
        if query.adapter_id != self.adapter_id: raise AdapterError("WRONG_ADAPTER")
        factors = tuple(self.parser(source) for source in sources)
        if not factors: raise AdapterError("NO_EXACT_FACTORS")
        digest = stable_hash([f.__dict__ if hasattr(f, "__dict__") else {n: getattr(f, n) for n in f.__slots__} for f in factors])
        return EphemeralFactorBundle(query.query_id, self.adapter_id, self.revision, tuple(s.source_hash for s in sources), factors, digest)


def _fact(source: RetrievedSource) -> ExactFactor:
    text = source.exact_text.strip()
    polarity = -1 if re.search(r"\b(not|never|false|no)\b", text, re.IGNORECASE) else 1
    expression = re.sub(r"\s+", " ", text)
    return ExactFactor(source.source_hash, expression, polarity, 1.0, stable_hash((source.source_hash, expression)))


ADAPTERS = {name: Adapter(name, "parasite-a3-adapters/1", _fact) for name in (
    "controlled_facts", "boolean", "ordering", "fol_fragment", "reasoning_policy", "mathematics",
)}


def build_adapter(query: SemanticQuery, sources: tuple[RetrievedSource, ...]) -> EphemeralFactorBundle:
    try: adapter = ADAPTERS[query.adapter_id or ""]
    except KeyError as exc: raise AdapterError("ADAPTER_NOT_REGISTERED") from exc
    return adapter.build(query, sources)
