"""F6.1 Root extension and Primary policy source."""

from copy import deepcopy
from ltm_four_level_f6.templates import root_template as f6_root, primary_source


def root_template():
    root = f6_root(); root["profile_id"] = "parasite-f61-calibrated-natural-v1"
    root["f61_interpretation"] = {"revision": "f61-root/1", "minimum_probability": 0.90, "minimum_margin": 0.10, "minimum_logit_gap": 0.25, "minimum_contrastive_probability": 0.90, "minimum_contrastive_margin": 0.10, "minimum_contrastive_logit_gap": 0.25, "contrastive_required": True, "clarification_permitted": True}
    return root
