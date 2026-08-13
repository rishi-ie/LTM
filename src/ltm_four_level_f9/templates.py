from copy import deepcopy
from ltm_four_level_f8.templates import primary_source as f8_primary, root_template as f8_root
from ltm_four_level_f61.templates import root_template as f61_root

def root_template(profile_id="parasite-f9-integrated-v1"):
    root = deepcopy(f8_root(profile_id))
    root["base_root"]["base_root"]["f61_interpretation"] = f61_root()["f61_interpretation"]
    root["integration_contract"] = {"revision": "f9-root/1", "safe_disagreement": "clarify_without_mutation", "activation": "compatible_whole_stack_only"}
    return root

def primary_source(): return f8_primary()
