from parasite_svf.islq import Hypothesis
from parasite_svf.islq3 import _entity_binding


def test_identity_role_prefers_subject_over_shared_scaffolding():
    hypothesis = Hypothesis("fact", (("amber", 1),), None, 1.0, ((8, 9),), "fact")
    spans = (
        {"normalized": "atlas", "surface": "Atlas", "start": 1, "end": 2,
         "ids": (1,), "serial": "atlas"},
        {"normalized": "iris north", "surface": "Iris North", "start": 5, "end": 7,
         "ids": (2, 3), "serial": "iris-north"},
    )
    assert _entity_binding(spans, hypothesis)["serial"] == "iris-north"
