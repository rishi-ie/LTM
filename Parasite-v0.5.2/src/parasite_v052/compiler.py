"""Query-blind M3 proposal/critic compilation.  Writers retain all authority."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .contracts import CompiledPolicy, CompiledQuery, SemanticTransaction
from .m3 import call
from .writer import digest, write_group

SOURCE_SCHEMA = """Return JSON only. Schema: {"elements":[...]}.
Each element has kind entity|atom|factor, text (a verbatim source substring), occurrence (zero-based occurrence of text), key, polarity (+1|-1), modality asserted|possible|uncertain|required|hypothetical, and optional evidence [{text,occurrence}].
entity: key only. atom: predicate snake_case, non-empty arguments, key. factor: operator one of if_all_then, if_any_then, explicit_negation, equivalent, definition, same_entity, before, after, supports, opposes, exception; inputs and outcome must be keys of atoms emitted in this exact response.
Extract only directly stated source semantics. Do not infer. Do not create questions, answers, weights, IDs, routes, or any semantics without verbatim source evidence. Omit uncertain elements."""


class HybridCompiler:
    def __init__(self, root: Path, cache_root: Path):
        self.root, self.cache_root = root, cache_root

    def compile_source(self, source_id: str, source: str, source_hash: str, *, critic: bool = True):
        proposal, proposal_manifest = call(self.root, SOURCE_SCHEMA, source, cache_root=self.cache_root)
        if critic:
            review = (
                "You are an independent strict critic. Return JSON only using the same schema. "
                "Repeat exactly and only elements from PROPOSAL that are verbatim, directly supported by SOURCE. "
                "Do not repair, paraphrase, add, infer, or remove fields.\nPROPOSAL:\n"
                + json.dumps(proposal, sort_keys=True)
            )
            reviewed, critic_manifest = call(self.root, review, source, cache_root=self.cache_root)
        else:
            reviewed, critic_manifest = None, {"skipped": True}
        group = write_group(source_id, source, source_hash, proposal, reviewed, require_critic=critic)
        transaction = SemanticTransaction(source_id, source_hash, (group,), digest((source_id, source_hash, group.transaction_hash)))
        return transaction, (proposal_manifest, critic_manifest), proposal, reviewed


def compile_query(root: Path, question: str, predicates: tuple[str, ...], *, cache_root: Path | None = None):
    schema = 'Return JSON only: {"predicate":"allowed","arguments":["value"],"polarity":1}. No facts or answer. Allowed predicates: ' + ", ".join(predicates)
    first, first_manifest = call(root, schema, question, cache_root=cache_root)
    second, second_manifest = call(root, "Repeat only the exact proposal if it represents the question. " + json.dumps(first, sort_keys=True), question, cache_root=cache_root)
    if first != second or str(first.get("predicate", "")) not in predicates or int(first.get("polarity", 0)) not in {-1, 1}:
        return None, (first_manifest, second_manifest)
    value = (str(first["predicate"]), tuple(map(str, first.get("arguments", ()))), int(first["polarity"]))
    return CompiledQuery(*value, hashlib.sha256(repr(value).encode()).hexdigest()), (first_manifest, second_manifest)


def compile_policy(root: Path, text: str, request_hash: str, generation_hash: str, *, cache_root: Path | None = None):
    allowed = ("source_multiplier", "path_decay", "conjunction_mode", "alternative_margin")
    schema = 'Return JSON only: {"opcodes":[["opcode","value"]]}. Allowed: ' + ", ".join(allowed) + ". No facts, answers, routes, or IDs."
    first, first_manifest = call(root, schema, text, cache_root=cache_root)
    second, second_manifest = call(root, "Repeat exact valid policy JSON only: " + json.dumps(first, sort_keys=True), text, cache_root=cache_root)
    rows = tuple(sorted((str(a), str(b)) for a, b in first.get("opcodes", ())))
    if first != second or not rows or len(rows) > 4 or len({item[0] for item in rows}) != len(rows) or any(item[0] not in allowed for item in rows):
        return None, (first_manifest, second_manifest)
    return CompiledPolicy(rows, digest((rows, request_hash, generation_hash))), (first_manifest, second_manifest)
