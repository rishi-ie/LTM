from parasite_svf.islq import Hypothesis
from parasite_svf.islq2 import _acyclic, _relation_with_path


def _hypothesis(kind, atoms=(), rule=None):
    return Hypothesis(kind, atoms, rule, 1.0, (), kind)


def test_witness_path_and_cycle_law():
    left = _hypothesis("fact", (("a", 1),))
    right = _hypothesis("fact", (("c", 1),))
    rules = ((1, "a", "b"), (2, "b", "c"))
    assert _acyclic(rules)
    assert _relation_with_path(left, right, rules) == ("entails", (1, 2))
    assert not _acyclic(rules + ((3, "c", "a"),))
