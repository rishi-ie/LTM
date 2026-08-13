from ltm_four_level_f6.demo import _classifier
from ltm_four_level_f6.model import ReplayBridge

from ltm_four_level_f61.model import ScoredBridge
from ltm_four_level_f61.runtime import CalibratedNaturalRuntime


def request(turn_id, text):
    return {"turn_revision": "natural-conversation/1", "turn_id": turn_id, "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": "session-a", "text": text}


def test_scored_bridge_records_primary_and_contrastive_certificates():
    bridge = ScoredBridge(replay=ReplayBridge(_classifier))
    acts, certificate = bridge.classify_many(("The gate is open.",))
    assert acts == ("assertion",) and certificate["accepted"] and certificate["contrastive_winner"] == certificate["primary_code"]


def test_f61_runtime_reuses_f5_and_preserves_safe_uncertainty(tmp_path):
    runtime = CalibratedNaturalRuntime(tmp_path, bridge=ScoredBridge(replay=ReplayBridge(_classifier)))
    runtime.init()
    result = runtime.turn(request("one", "Maybe the gate is open."))
    assert result["disposition"] == "uncertain" and runtime.verify()["verified"]


def test_contrastive_rejection_clarifies_without_mutation(tmp_path):
    class Disagreeing(ScoredBridge):
        def _contrast(self, clause, first, second): return second, 1.0, 1.0, 100.0, "x"
    runtime = CalibratedNaturalRuntime(tmp_path, bridge=Disagreeing(replay=ReplayBridge(_classifier)))
    runtime.init(); before = runtime.f5.f4.data["active_state"]
    result = runtime.turn(request("one", "The gate is open."))
    assert result["disposition"] == "clarification_required" and runtime.f5.f4.data["active_state"] == before
