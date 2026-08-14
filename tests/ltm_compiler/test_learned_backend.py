from __future__ import annotations

import json

from ltm.compiler.model import LearnedAttentionBackend, MiniLMEncoder, RootAttentionModel
from ltm.compiler.root import compile_root
from ltm.compiler.training import train

from .conftest import root_document


def test_v2_checkpoint_bootstrap_training_and_learned_evidence(tmp_path, source) -> None:
    """This is a wiring gate, not a natural-language accuracy benchmark."""
    model_path = ".models/all-MiniLM-L6-v2"
    encoder = MiniLMEncoder(model_path, "from-model")
    checkpoint = tmp_path / "bootstrap"
    RootAttentionModel(encoder.dimension).export(checkpoint, encoder.model_manifest_sha256,
                                                  {"bootstrap": True, "seed": 9300})
    root = compile_root(root_document(), checkpoint)
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text(json.dumps({
        "source_id": "learned-fixture", "text": "alpha implies beta",
        "nodes": [{"kind": "fact", "start": 0, "end": 5}, {"kind": "fact", "start": 14, "end": 18}],
        "relations": [{"type": "implies", "source": 0, "target": 1}], "contexts": [], "identities": [],
    }) + "\n")
    trained = tmp_path / "trained"
    manifest = train(dataset=corpus, root_program=root, encoder_model=model_path,
                     model_manifest_sha256=encoder.model_manifest_sha256, output=trained,
                     epochs=1, learning_rate=3e-4)
    assert manifest["revision"] == "learned-attention/2"
    backend = LearnedAttentionBackend(model_path, trained, root.model_manifest_sha256)
    encoding = backend.encode(source, root)
    spans, typed = backend.score_spans(source, encoding, root)
    edges = backend.score_relations(spans, typed, root)
    roles = backend.score_roles(edges, spans, typed, root)
    identities = backend.score_identity(spans, typed, root)
    assert spans and typed
    assert all(0.0 <= item.score.calibrated <= 1.0 for item in (*typed, *edges, *roles, *identities))
    reloaded = json.loads((trained / "manifest.json").read_text())
    assert reloaded["head_schema"] == "span-edge-role-identity/3"
