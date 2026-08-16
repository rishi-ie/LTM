# Parasite-L11

An isolated, offline experiment for fresh natural-language paraphrases of the
historically verified L9 reasoning-policy instructions. MiniLM only proposes a
policy intent; the frozen L9 compiler validates canonical text and the frozen
L9 optimizer/evaluator establish behavior.

```bash
PYTHONPATH=experiments/packages/Parasite-L11/src python -m parasite_l11 run-all --offline
```

Local evidence is written to ignored `var/l11-r1/`.

The measured `l11-r1` result is `L11-B`: the mapper safely rejected many fresh
policies, but it made one wrong valid-policy compilation and accepted six
invalid policies. Fresh natural-language policy authority is therefore not
authorized.
