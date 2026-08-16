"""F6.1 runtime: F6 execution with a calibrated proposal bridge."""

from __future__ import annotations

from ltm_four_level_f6.runtime import NaturalRuntime
from ltm_four_level_f6.gate import DEFAULTS

from .model import ScoredBridge
from .templates import root_template, primary_source


class CalibratedNaturalRuntime(NaturalRuntime):
    def __init__(self, workspace, *, bridge=None, snapshot=None):
        super().__init__(workspace, bridge=bridge, snapshot=snapshot)

    def _bridge(self):
        if self.bridge is None: self.bridge = ScoredBridge(self.snapshot, policy=self.data.get("f61_interpretation"))
        return self.bridge

    def init(self, root=None, primary=None, *, verify_weights=False):
        root = root or root_template(); policy = root.get("f61_interpretation")
        if not isinstance(policy, dict) or policy.get("revision") != "f61-root/1" or not policy.get("contrastive_required"):
            raise ValueError("F61_ROOT_INVALID")
        base_root = {key: value for key, value in root.items() if key != "f61_interpretation"}
        result = super().init(base_root, primary or primary_source(), verify_weights=verify_weights)
        self.data["revision"] = "natural-conversation-f61/1"; self.data["f61_interpretation"] = policy
        self.data["controls"].update({"confidence": policy["minimum_probability"], "margin": policy["minimum_margin"], "minimum_logit_gap": policy["minimum_logit_gap"], "minimum_contrastive_probability": policy["minimum_contrastive_probability"], "minimum_contrastive_margin": policy["minimum_contrastive_margin"], "minimum_contrastive_logit_gap": policy["minimum_contrastive_logit_gap"]})
        self._write(); return {**result, "f61_generation": self.data["active_generation"], "scoring_revision": "f61-act-scoring/1"}

    def verify(self):
        result = super().verify()
        valid = self.data.get("revision") == "natural-conversation-f61/1" and self.data.get("active_generation") in self.data.get("generations", {}) and self.f5.verify()["verified"] and self.data.get("f61_interpretation", {}).get("contrastive_required") is True
        return {**result, "verified": bool(valid)}
