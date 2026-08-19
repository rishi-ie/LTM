# MOTH-GRQ-1

Isolated qualification of signed propositional reasoning across a controlled
natural-language Moth conversation.

The package imports Moth's compiler and immutable workspace boundary and calls
the unchanged Parasite v19 solver/verifier. It does not import Moth's
software-review grounder, lowerer, decoder, or renderer.

Run:

~~~bash
PYTHONPATH=experiments/packages/Moth-GRQ-1/src:moth/src:runtime/src \
  .venv/bin/python -m moth_grq --help
~~~

The core result uses deterministic rendering. MiniMax is outside the semantic
classification.
