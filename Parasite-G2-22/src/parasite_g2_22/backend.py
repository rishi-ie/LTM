from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class ProposalBackend(Protocol):
    def complete(self, stage: str, prompt: str) -> str: ...


def json_payload(value: str) -> object:
    value = value.strip()
    if value.startswith("```"):
        value = value.split("\n", 1)[1] if "\n" in value else ""
        if value.rstrip().endswith("```"):
            value = value.rstrip()[:-3]
    start = value.find("{")
    end = value.rfind("}")
    if start < 0 or end < start:
        raise ValueError("MODEL_JSON_MISSING")
    return json.loads(value[start:end + 1])


@dataclass
class ScriptedBackend:
    """Test-only backend. It must never be selected for authoritative runs."""

    outputs: dict[str, list[str]]

    def complete(self, stage: str, prompt: str) -> str:
        values = self.outputs.get(stage, [])
        if not values:
            raise ValueError(f"SCRIPTED_STAGE_MISSING:{stage}")
        return values.pop(0)


class MLXBackend:
    def __init__(self, model_path: Path):
        try:
            from mlx_lm import generate, load
            from mlx_lm.sample_utils import make_sampler
        except ImportError as exc:
            raise RuntimeError("MLX_LM_NOT_INSTALLED") from exc
        self._generate = generate
        self._sampler = make_sampler(temp=0.0)
        self.model, self.tokenizer = load(str(model_path))

    def complete(self, stage: str, prompt: str) -> str:
        rendered = self.tokenizer.apply_chat_template(
            [{"role": "system", "content": "You are a source-faithful extraction engine."}, {"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
        )
        return self._generate(self.model, self.tokenizer, prompt=rendered, max_tokens=768, sampler=self._sampler, verbose=False)
