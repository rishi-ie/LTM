from __future__ import annotations

import sys
from pathlib import Path

import pytest

from ltm.compiler.contracts import SourceEnvelope
from ltm.compiler.root import compile_root


def root_document(*, unknown_policy: str = "opaque", states: int = 10_000) -> dict:
    return {
        "profile_id": "compiler-v2-test",
        "compiler": {
            "revision": "root-attention/2",
            "checkpoint_sha256": "from-manifest",
            "registry_revision": "g1/2",
            "active_node_kinds": ["fact"],
            "active_relations": ["implies"],
            "active_context_axes": ["polarity"],
            "types": {"fact": {"aliases": ["alpha", "beta"], "unique_by": ["normalized_text"]}},
            "operators": {"implies": {"aliases": ["implies"]}},
            "constraints": {"unknown_policy": unknown_policy, "identity_compatible": [["fact", "fact"]]},
            "persistence": {"weight": ["fact"], "secondary": ["fact"], "request": ["fact"]},
            "attention": {
                "window_wordpieces": 32,
                "overlap_wordpieces": 8,
                "maximum_source_wordpieces": 256,
                "maximum_span_wordpieces": 16,
                "maximum_span_candidates": 16,
                "maximum_pair_candidates": 64,
                "maximum_role_candidates": 64,
                "pair_batch_size": 64,
                "maximum_decoder_states": states,
                "maximum_identity_group": 8,
            },
            "confidence_thresholds": {"span": 0.9, "relation": 0.9, "role": 0.9, "identity": 0.9, "context": 0.9},
            "alternative_margins": {"span": 0.1, "relation": 0.1, "role": 0.1, "identity": 0.1, "context": 0.1},
            "penalties": {},
        },
    }


def root_document_v3() -> dict:
    value = root_document()
    value["profile_id"] = "compiler-v3-test"
    value["compiler"].update({
        "revision": "root-attention/3",
        "active_node_kinds": ["fact", "conversation_turn", "provenance_artifact"],
        "types": {
            "fact": {"aliases": ["alpha", "beta"], "unique_by": ["normalized_text"]},
            "conversation_turn": {"aliases": []},
            "provenance_artifact": {"aliases": []},
        },
        "fallback_carriers": {"request": "conversation_turn", "weight": "provenance_artifact", "secondary": "provenance_artifact"},
    })
    return value


def checkpoint_manifest_v3() -> dict:
    value = checkpoint_manifest()
    value["head_schema"] = "span-edge-role-identity/3"
    for name in ("node:conversation_turn", "node:provenance_artifact"):
        value["semantic_vectors"][name] = (0.125, 0.25, 0.5, 1.0)
    return value


def checkpoint_manifest() -> dict:
    names = ("node:fact", "relation:implies", "role:implies:premise", "role:implies:conclusion", "context:polarity")
    return {
        "revision": "learned-attention/2",
        "checkpoint_sha256": "a" * 64,
        "model_manifest_sha256": "b" * 64,
        "semantic_vectors": {name: (0.125, 0.25, 0.5, 1.0) for name in names},
    }


@pytest.fixture
def root():
    return compile_root(root_document(), checkpoint_manifest())


@pytest.fixture
def source():
    return SourceEnvelope.from_text(tenant_id="test", reality_id="test", source_id="s-1", tier="weight", text="alpha implies beta")


@pytest.fixture
def parasite_path():
    path = Path(__file__).resolve().parents[4] / "experiments/packages/Parasite-v0.3/src"
    sys.path.insert(0, str(path))
    try:
        yield path
    finally:
        sys.path.remove(str(path))
