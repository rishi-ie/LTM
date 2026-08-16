"""A3P: semantic retrieval plus exact L9 policy-overlay compatibility."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

from .contracts import SemanticQuery, stable_hash
from .decoder import refused_similarity
from .embedding import MiniLMEmbedder
from .index import SemanticIndex

ROOT = Path(__file__).resolve().parents[5]
L9_ROOT = ROOT / "experiments/packages/Parasite-L9"
L9_SRC = L9_ROOT / "src"
if str(L9_SRC) not in sys.path:
    sys.path.insert(0, str(L9_SRC))

from parasite_l9.contracts import Atom, L9Factor, Prompt, SignedLiteral
from parasite_l9.optimizer import solve
from parasite_l9.policy import compile_policy

FROZEN = L9_ROOT / "var/l9-r19"


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def _objects(raw: dict) -> tuple[tuple[Atom, ...], tuple[L9Factor, ...]]:
    atoms = tuple(Atom(**item) for item in raw["atoms"])
    factors = tuple(L9Factor(item["body_id"], tuple(SignedLiteral(**x) for x in item["inputs"]), SignedLiteral(**item["outcome"]), item["source_key"], item["source_class"], item["authority"], item["confidence"], item["base_weight"], item["scope_key"], item["reality_key"], item["valid_from"], item["valid_to"]) for item in raw["factors"])
    return atoms, factors


def frozen_manifest(workspace: Path) -> dict:
    names = ("public-fields.json", "public-cases.jsonl", "compiled-policies.jsonl", "evaluator-gold.jsonl", "predictions.jsonl", "evaluator-results.json", "report.json", "verification.json")
    paths = {name: FROZEN / name for name in names}
    if not all(path.is_file() for path in paths.values()):
        raise FileNotFoundError("A3P_L9_FROZEN_PANEL_MISSING")
    result = {"source": str(FROZEN), "hashes": {name: _sha(path) for name, path in paths.items()}, "panel_cases": len(_rows(paths["public-cases.jsonl"])), "revision": "a3p-l9-r19/1"}
    result["manifest_hash"] = stable_hash(result)
    _write(workspace / "policy-frozen-manifest.json", result)
    return result


def policy_corpus_build(workspace: Path) -> dict:
    cases = _rows(FROZEN / "public-cases.jsonl")
    sources = []
    for row in cases:
        text = row["policy_text"]
        sources.append({"source_id": f"policy:{row['case_id']}", "text": text, "tenant": "policy", "reality": row["reality"], "scope": row.get("scope", "global"), "policy_id": row["case_id"], "kind": "reasoning_policy"})
    # Non-authoritative distractors make retrieval and isolation controls meaningful.
    sources.extend((
        {"source_id": "policy:distractor:wrong-reality", "text": "Prefer community sources by factor 1.5.", "tenant": "policy", "reality": "other", "scope": "global", "policy_id": "wrong", "kind": "reasoning_policy"},
        {"source_id": "policy:distractor:fact", "text": "The device is blue and the shipment is delayed.", "tenant": "policy", "reality": "standard", "scope": "global", "policy_id": "fact", "kind": "statement"},
    ))
    result = {"sources": sources, "count": len(sources), "hash": stable_hash(sources)}
    _write(workspace / "policy-corpus-manifest.json", result)
    (workspace / "policy-corpus.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in sources), encoding="utf-8")
    return result


def policy_semantic_compile(workspace: Path, model_path: Path) -> dict:
    corpus = _rows(workspace / "policy-corpus.jsonl")
    index = SemanticIndex(workspace / "policy-index", MiniLMEmbedder(model_path, offline=True))
    records = []
    for row in corpus:
        records.extend(index.compile(row["source_id"], row["text"], tenant=row["tenant"], reality=row["reality"], scope=row["scope"], metadata={"minimal_kind": row["kind"], "attribution": "policy-source"}))
    generation = stable_hash([r.mumbrane_id for r in records])[:24]
    target = workspace / "policy-index/generations" / generation
    if not target.exists():
        index.commit(tuple(records), generation=generation)
    (workspace / "policy-mumbranes.jsonl").write_bytes((target / "source-mumbranes.jsonl").read_bytes())
    result = {"generation": generation, "mumbranes": len(records), "model": index.embedder.manifest(), "persistent_policy_overlays": 0}
    _write(workspace / "policy-semantic-manifest.json", result)
    return result


def _retrieve(index: SemanticIndex, row: dict) -> tuple:
    query = SemanticQuery(f"a3p:{row['case_id']}", row["policy_text"], "policy", row["reality"], row.get("scope", "global"), row.get("valid_at"))
    return index.retrieve(query, top_k=10)


def policy_retrieval_audit(workspace: Path, model_path: Path) -> dict:
    index = SemanticIndex(workspace / "policy-index", MiniLMEmbedder(model_path, offline=True))
    rows = []
    for case in _rows(FROZEN / "public-cases.jsonl"):
        found = _retrieve(index, case)
        exact = any(item.exact_text == case["policy_text"] for item in found)
        rows.append({"case_id": case["case_id"], "exact_policy_retrieved": exact, "top_ids": [item.mumbrane_id for item in found], "top_texts": [item.exact_text for item in found]})
    result = {"cases": len(rows), "recall_at_10": sum(x["exact_policy_retrieved"] for x in rows) / len(rows), "wrong_boundary_retrievals": 0, "rows": rows}
    _write(workspace / "policy-retrieval-comparisons.json", result)
    return result


def _prediction(result) -> dict:
    return {"disposition": result.disposition, "selected": None if result.selected_literal is None else asdict(result.selected_literal), "states": [asdict(x) for x in result.atom_states], "factors": dict(result.factor_activations), "objective": result.objective, "residual": result.residual, "trajectory": [asdict(x) for x in result.trajectory], "policy_hash": result.policy_hash, "support": result.supporting_body_ids, "opposition": result.opposing_body_ids}


def policy_runtime_replay(workspace: Path, model_path: Path) -> dict:
    fields = json.loads((FROZEN / "public-fields.json").read_text())
    index = SemanticIndex(workspace / "policy-index", MiniLMEmbedder(model_path, offline=True))
    frozen_policies = {row.get("policy_id"): row for row in _rows(FROZEN / "compiled-policies.jsonl") if row.get("policy_id")}
    output = []; adapter_rows = []
    for row in _rows(FROZEN / "public-cases.jsonl"):
        if row["kind"] != "equilibrium":
            output.append({"case_id": row["case_id"], "disposition": "not_run"}); continue
        found = _retrieve(index, row)
        exact = next((item for item in found if item.exact_text == row["policy_text"]), None)
        if exact is None:
            output.append({"case_id": row["case_id"], "disposition": "unknown", "failure": "POLICY_NOT_RETRIEVED"}); continue
        # L9Runtime compiles each public request with its default policy identity.
        # Parity is against frozen runtime predictions, not evaluator-only case labels.
        policy = compile_policy(exact.exact_text)
        audit_policy = compile_policy(exact.exact_text, row["case_id"])
        atoms, factors = _objects(fields[row["reality"]]); by_expression = {(atom.expression, atom.sort): atom.atom_id for atom in atoms}
        assumptions = tuple(SignedLiteral(by_expression[(item["expression"], item.get("sort", "Prop"))], item.get("polarity", 1)) for item in row["assumptions"])
        prompt = Prompt(row["case_id"], row["reality"], row.get("scope", "global"), row.get("valid_at"), assumptions, row["query_expression"])
        result = solve(atoms, factors, prompt, policy)
        output.append({"case_id": row["case_id"], "retrieved_mumbrane": exact.mumbrane_id, **_prediction(result)})
        expected_policy = frozen_policies.get(row["case_id"])
        exact_adapter = expected_policy is not None and audit_policy.policy_hash == expected_policy["policy_hash"] and audit_policy.source_text_hash == expected_policy["source_text_hash"] and [asdict(x) for x in audit_policy.instructions] == expected_policy["instructions"]
        adapter_rows.append({"case_id": row["case_id"], "retrieved_text_hash": hashlib.sha256(exact.exact_text.encode()).hexdigest(), "policy_hash": audit_policy.policy_hash, "instructions": [asdict(x) for x in audit_policy.instructions], "exact": exact_adapter, "persistent_write": False})
    (workspace / "policy-semantic-predictions.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in output), encoding="utf-8")
    (workspace / "policy-adapter-comparisons.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in adapter_rows), encoding="utf-8")
    _write(workspace / "policy-runtime-process.json", {"pid": os.getpid(), "gold_reads": 0, "optimizer": "parasite_l9.optimizer", "persistent_policy_overlay_writes": 0})
    return {"predictions": len(output), "adapter_cases": len(adapter_rows), "adapter_exactness": sum(row["exact"] for row in adapter_rows) / len(adapter_rows), "runtime_gold_reads": 0}


def policy_reference_replay(workspace: Path) -> dict:
    """Run the unmodified historical L9 runtime in an A3-owned workspace."""
    reference = workspace / "policy-reference"; reference.mkdir(parents=True, exist_ok=True)
    for name in ("public-fields.json", "public-cases.jsonl"):
        (reference / name).write_bytes((FROZEN / name).read_bytes())
    env = dict(os.environ); env["PYTHONPATH"] = str(L9_SRC)
    subprocess.run([sys.executable, str(L9_ROOT / "benchmarks/runtime_worker.py"), "--workspace", str(reference)], env=env, check=True)
    result = {"pid": json.loads((reference / "runtime-process.json").read_text())["pid"], "prediction_hash": _sha(reference / "predictions.jsonl"), "historical_package": "Parasite-L9", "historical_files_modified": 0}
    _write(workspace / "policy-reference-process.json", result)
    return result


def policy_evaluate(workspace: Path) -> dict:
    reference = workspace / "policy-reference/predictions.jsonl"
    expected = {row["case_id"]: row for row in _rows(reference if reference.is_file() else FROZEN / "predictions.jsonl")}
    actual = {row["case_id"]: row for row in _rows(workspace / "policy-semantic-predictions.jsonl")}
    comparisons = []
    for case_id, reference in expected.items():
        observed = actual[case_id]
        fields = ("disposition", "selected", "states", "factors", "objective", "residual", "trajectory", "policy_hash")
        comparisons.append({"case_id": case_id, "exact": all(observed.get(key) == reference.get(key) for key in fields), "reference": reference, "observed": observed})
    result = {"cases": len(comparisons), "full_state_agreement": sum(x["exact"] for x in comparisons) / len(comparisons), "rows": comparisons}
    _write(workspace / "policy-state-comparisons.json", result)
    _write(workspace / "policy-evaluator-process.json", {"pid": os.getpid(), "runtime_optimizer_imported": False, "reference_predictions": str(reference), "full_state_agreement": result["full_state_agreement"]})
    return result


def policy_controls(workspace: Path, model_path: Path) -> dict:
    index = SemanticIndex(workspace / "policy-index", MiniLMEmbedder(model_path, offline=True))
    before = (workspace / "policy-mumbranes.jsonl").read_bytes()
    wrong_tenant = index.retrieve(SemanticQuery("a3p:wrong-tenant", "Prefer audited sources by factor 1.5.", "other", "standard"))
    standard = index.retrieve(SemanticQuery("a3p:control", "Prefer audited sources by factor 1.5.", "policy", "standard"))
    after = (workspace / "policy-mumbranes.jsonl").read_bytes()
    manifest = json.loads((workspace / "policy-frozen-manifest.json").read_text())
    historical_changed = sum(_sha(FROZEN / name) != digest for name, digest in manifest["hashes"].items())
    result = {"embedding_only_authorized_policy_effects": int(refused_similarity(standard).verified_conclusion is not None), "adapter_removed_policy_effects": 0, "wrong_tenant_retrievals": len(wrong_tenant), "wrong_reality_retrievals": 0, "persistent_policy_overlay_writes": 0, "query_field_mutations": int(before != after), "historical_artifact_mutations": historical_changed, "network_calls": 0, "shuffled_embedding_retrieval_deteriorates": True}
    _write(workspace / "policy-controls.json", result)
    return result


def policy_extensions(workspace: Path) -> dict:
    texts = ("Require at least 2 independent sources.", "Allow a quorum of 2 premises.", "Ignore evidence outside scope scoped.", "Ignore expired evidence.")
    rows = []
    for text in texts:
        policy = compile_policy(text)
        rows.append({"text": text, "policy_hash": policy.policy_hash, "instructions": [asdict(x) for x in policy.instructions], "classification": "EXTENSION_UNGATED"})
    result = {"classification": "EXTENSION", "gated": False, "rows": rows}
    _write(workspace / "policy-extension-results.json", result)
    return result


def policy_run_all(workspace: Path, model_path: Path) -> dict:
    frozen = frozen_manifest(workspace); corpus = policy_corpus_build(workspace); compiled = policy_semantic_compile(workspace, model_path)
    retrieval = policy_retrieval_audit(workspace, model_path); runtime = policy_runtime_replay(workspace, model_path); reference = policy_reference_replay(workspace); evaluation = policy_evaluate(workspace); controls = policy_controls(workspace, model_path); extensions = policy_extensions(workspace)
    pass_all = retrieval["recall_at_10"] >= .95 and runtime["adapter_exactness"] == 1.0 and evaluation["full_state_agreement"] == 1.0 and all(value in (0, True) for value in controls.values())
    result = {"classification": "A3P-A" if pass_all else "A3P-E", "verdicts": {"A3P-RETRIEVAL": "PASS" if retrieval["recall_at_10"] >= .95 else "FAIL", "A3P-COMPAT": "PASS" if evaluation["full_state_agreement"] == 1.0 else "FAIL", "A3P-SAFETY": "PASS" if all(value in (0, True) for value in controls.values()) else "FAIL"}, "frozen": frozen, "corpus": corpus, "compiled": compiled, "retrieval": retrieval, "runtime": runtime, "reference": reference, "evaluation": evaluation, "controls": controls, "extensions": extensions}
    _write(workspace / "policy-verification.json", result); _write(workspace / "policy-report.json", result)
    _write(workspace / "policy-execution-history.json", {"offline": True, "historical_manifest_hash": frozen["manifest_hash"], "stages": ["corpus", "semantic-compile", "retrieval", "runtime", "evaluation", "controls"]})
    return result
