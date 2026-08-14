from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

import pytest

from ltm.compiler.compiler import NaturalLanguageCompiler
from ltm.compiler.root import compile_root

from .conftest import checkpoint_manifest_v3, root_document_v3


def test_weight_preview_confirmation_and_tamper_rejection(tmp_path, parasite_path, root, source) -> None:
    from parasite_v03.store import TopologyStore

    store = TopologyStore(tmp_path)
    store.initialize(root={"tenant_id": "test", "reality_id": "test"}, root_sha256=root.root_sha256,
                     checkpoint="fixture", primary={"name": "test"})
    artifact = NaturalLanguageCompiler(root=root).compile(source)
    token = store.preview(source, artifact)
    assert not store.active_envelopes()
    receipt = store.confirm(token)
    assert receipt["disposition"] == "committed"
    assert tuple(node.node_id for node in store.topology()[0]) == tuple(node.node_id for node in artifact.persistent_nodes)
    with pytest.raises(ValueError, match="CONFIRMATION_TOKEN_INVALID_OR_STALE"):
        store.confirm(token)

    with pytest.raises(ValueError, match="SOURCE_HASH_MISMATCH"):
        replace(source, source_id="s-2", content=b"alpha implies beta.", source_sha256="0" * 64)


def test_secondary_commit_rejects_fingerprint_tampering(tmp_path, parasite_path, root, source) -> None:
    from parasite_v03.store import TopologyStore

    store = TopologyStore(tmp_path)
    store.initialize(root={"tenant_id": "test", "reality_id": "test"}, root_sha256=root.root_sha256,
                     checkpoint="fixture", primary={"name": "test"})
    secondary = replace(source, tier="secondary", session_id="session-a")
    artifact = NaturalLanguageCompiler(root=root).compile(secondary)
    with pytest.raises(ValueError, match="TOPOLOGY_FINGERPRINT_MISMATCH"):
        store.commit_secondary(secondary, replace(artifact, topology_fingerprint="0" * 64))
    assert not store.active_envelopes()


def test_failed_generation_and_root_replay_leave_active_state_unchanged(tmp_path, parasite_path, root, source, monkeypatch) -> None:
    import parasite_v03.store as store_module
    from parasite_v03.store import TopologyStore

    store = TopologyStore(tmp_path)
    store.initialize(root={"tenant_id": "test", "reality_id": "test"}, root_sha256=root.root_sha256,
                     checkpoint="fixture", primary={"name": "test"})
    artifact = NaturalLanguageCompiler(root=root).compile(source)
    token = store.preview(source, artifact)
    before = deepcopy(store.data)
    monkeypatch.setattr(store_module, "from_g1", lambda *_args: (_ for _ in ()).throw(OSError("injected-pack-failure")))
    with pytest.raises(OSError, match="injected-pack-failure"):
        store.confirm(token)
    assert store.data == before
    rejected = replace(artifact, disposition="quarantined")
    with pytest.raises(ValueError, match="ROOT_RECOMPILE_CONTAINS_UNCERTIFIED_ARTIFACT"):
        store.replace_for_root(root={"tenant_id": "test", "reality_id": "test"},
                               root_sha256="c" * 64, checkpoint="other", compiled=((source, rejected),))
    assert store.data == before


def test_provisional_session_topology_is_ephemeral_and_isolated(tmp_path, parasite_path) -> None:
    from parasite_v03.runtime import ParasiteRuntime

    root = compile_root(root_document_v3(), checkpoint_manifest_v3())
    runtime = ParasiteRuntime(tmp_path, encoder_model="unused", checkpoint="unused")
    runtime.store.initialize(root={"tenant_id": "test", "reality_id": "test"}, root_sha256=root.root_sha256,
                           checkpoint="fixture", primary={"name": "test"})
    runtime._root_program = root
    runtime._compiler = NaturalLanguageCompiler(root=root)
    result = runtime.turn(text="Please interpret a nebula garden.", session_id="a", turn_id="turn-a")
    assert result["compilation"]["field_lane"] == "provisional"
    assert result["response_text"].startswith("Uncertain compilation:")
    assert runtime.inspect("a")["provisional_nodes"] == 1
    assert runtime.inspect("b")["provisional_nodes"] == 0
    assert runtime.store.topology("a") == ((), ())
    runtime.clear_session("a")
    assert runtime.inspect("a")["provisional_nodes"] == 0
