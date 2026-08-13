"""Real-logit and contrastive F6.1 proposal boundary."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable

from ltm_four_level_f6.model import QwenBridge, ReplayBridge, default_snapshot
from ltm_four_level_f6.prompt import CODES

from .prompt import CLASSIFIER, CLASSIFIER_REVISION, CONTRASTIVE, CONTRASTIVE_REVISION


class ScoredBridge:
    """Untrusted model adapter; acceptance is decided only by the F6 gate."""
    def __init__(self, snapshot: Path | None = None, *, replay=None, policy=None):
        self.real = None if replay else QwenBridge(snapshot or default_snapshot()); self.replay = replay
        self.manifest = replay.manifest if replay else self.real.manifest; self.device = "replay" if replay else "unloaded"
        self.policy = policy or {"minimum_logit_gap": .25, "minimum_contrastive_probability": .90, "minimum_contrastive_margin": .10, "minimum_contrastive_logit_gap": .25}

    def _load(self):
        if self.replay: return
        self.real.load(); self.device = self.real.device
        if not hasattr(self, "_code_ids"):
            self._code_ids = {code: self.real._tokenizer.encode(code, add_special_tokens=False)[0] for code in CODES}
            self._choice_ids = {str(index): self.real._tokenizer.encode(str(index), add_special_tokens=False)[0] for index in (1, 2)}

    def _logits(self, system: str, user: str):
        self._load(); tokenizer, torch = self.real._tokenizer, self.real._torch
        text = tokenizer.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        inputs = tokenizer(text, return_tensors="pt").to(self.real.device)
        with torch.no_grad(): logits = self.real._model(**inputs).logits[0, -1]
        return logits, int(inputs.input_ids.numel())

    @staticmethod
    def _restricted(logits, ids: dict[str, int]):
        import torch
        keys = tuple(ids); values = torch.stack(tuple(logits[ids[key]].float() for key in keys)); probabilities = torch.softmax(values, dim=0)
        top = torch.topk(probabilities, min(2, len(keys))); first, second = int(top.indices[0]), int(top.indices[1])
        return keys[first], keys[second], float(top.values[0]), float(top.values[1]), float(values[first] - values[second]), {key: float(probabilities[index]) for index, key in enumerate(keys)}

    def _score(self, clause: str):
        if self.replay:
            act = self.replay.classifier(clause); code = next(key for key, value in CODES.items() if value == act)
            other = next(key for key in CODES if key != code)
            return code, other, 1.0, 0.0, 100.0, {code: 1.0, other: 0.0}, {"device": "replay", "input_tokens": len(clause.split())}
        logits, tokens = self._logits(CLASSIFIER, clause); first, second, probability, runner, gap, distribution = self._restricted(logits, self._code_ids)
        return first, second, probability, runner, gap, distribution, {"device": self.device, "input_tokens": tokens}

    def _contrast(self, clause: str, first: str, second: str):
        # Candidate order is source-bound; the selected winner is mapped back to a code.
        flip = int(hashlib.sha256(clause.encode()).hexdigest(), 16) & 1
        ordered = (first, second) if not flip else (second, first)
        if self.replay: return first, 1.0, 1.0, 100.0, hashlib.sha256(repr(ordered).encode()).hexdigest()
        prompt = CONTRASTIVE.format(first_name=CODES[ordered[0]], second_name=CODES[ordered[1]])
        logits, _ = self._logits(prompt, clause); selected, _, probability, runner, gap, _ = self._restricted(logits, self._choice_ids)
        winner = ordered[int(selected) - 1]
        return winner, probability, probability - runner, gap, hashlib.sha256(repr(ordered).encode()).hexdigest()

    def classify_many(self, clauses: tuple[str, ...]):
        values, certificates = [], []
        for clause in clauses:
            first, second, probability, runner, gap, distribution, details = self._score(clause)
            winner, verifier_probability, verifier_margin, verifier_gap, order_hash = self._contrast(clause, first, second)
            accepted = winner == first and gap >= self.policy["minimum_logit_gap"] and verifier_probability >= self.policy["minimum_contrastive_probability"] and verifier_margin >= self.policy["minimum_contrastive_margin"] and verifier_gap >= self.policy["minimum_contrastive_logit_gap"]
            certificates.append({"model_manifest_hash": self.manifest["manifest_hash"], "snapshot_revision": "cdbee75f17c01a7cc42f958dc650907174af0554", "prompt_revision": CLASSIFIER_REVISION, "contrastive_prompt_revision": CONTRASTIVE_REVISION, "device": details["device"], "input_tokens": details["input_tokens"], "primary_code": first, "runner_up_code": second, "probability": probability if accepted else 0.0, "margin": probability - runner if accepted else 0.0, "logit_gap": gap if accepted else 0.0, "distribution": distribution, "contrastive_winner": winner, "contrastive_probability": verifier_probability, "contrastive_margin": verifier_margin, "contrastive_logit_gap": verifier_gap, "contrastive_order_hash": order_hash, "accepted": accepted})
            values.append(CODES[first])
        # candidates.py accepts one certificate. It uses its weakest score; retain all clauses for audit.
        weakest = min(certificates, key=lambda row: (row["probability"], row["margin"], row["contrastive_probability"], row["contrastive_margin"]))
        merged = {**weakest, "clauses": certificates, "probability": min(row["probability"] for row in certificates), "margin": min(row["margin"] for row in certificates)}
        return tuple(values), merged

    def classify(self, clause):
        values, certificate = self.classify_many((clause,)); return values[0], certificate

    def choose_template(self, permitted: Iterable[str], summary: str):
        if self.replay: return self.replay.choose_template(permitted, summary)
        return self.real.choose_template(permitted, summary)
