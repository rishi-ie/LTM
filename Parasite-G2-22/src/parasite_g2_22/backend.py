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
            import mlx.core as mx
            import xgrammar as xgr
            from mlx_lm import generate, load
            from mlx_lm.sample_utils import make_sampler
            from xgrammar import testing as xgr_testing
        except ImportError as exc:
            raise RuntimeError("MLX_LM_OR_XGRAMMAR_NOT_INSTALLED") from exc
        self._generate = generate
        self._mx = mx
        self._xgr = xgr
        self._xgr_testing = xgr_testing
        self._sampler = make_sampler(temp=0.0)
        # Qwen's text tokenizer lists multimodal sentinels as a JSON array,
        # while the XGrammar-compatible Transformers 4 runtime expects a map.
        # The tokens remain in tokenizer.json; this override only prevents
        # registering unused multimodal token attributes for this text lane.
        self.model, self.tokenizer = load(str(model_path), tokenizer_config={"extra_special_tokens": {}})

    @staticmethod
    def _schema(stage: str) -> dict:
        text = {"type": "string"}
        strings = {"type": "array", "items": text}
        record = {
            "type": "object", "additionalProperties": False,
            "required": ["clause_id", "kind"],
            "properties": {
                "clause_id": text, "kind": text, "polarity": text, "modality": text,
                "quoted": {"type": "boolean"}, "speaker_clause_id": {"type": ["string", "null"]},
                "condition_clause_ids": strings, "time_clause_ids": strings,
                "confidence": {"type": "number"},
            },
        }
        relation = {
            "type": "object", "additionalProperties": False,
            "required": ["operator", "left_clause_id", "right_clause_id", "evidence_clause_ids"],
            "properties": {
                "operator": text, "left_clause_id": text, "right_clause_id": text,
                "evidence_clause_ids": strings, "confidence": {"type": "number"},
            },
        }
        schemas = {
            "document-records": {"type": "object", "additionalProperties": False, "required": ["records"], "properties": {"records": {"type": "array", "items": record}, "unresolved_mentions": strings}},
            "document-relations": {"type": "object", "additionalProperties": False, "required": ["relations"], "properties": {"relations": {"type": "array", "items": relation}}},
            "request": {"type": "object", "additionalProperties": False, "required": ["question_clause_ids", "request_assumption_clause_ids", "explicit_scope_and_time", "route_terms", "policy_source"], "properties": {
                "question_clause_ids": strings, "request_assumption_clause_ids": strings,
                "explicit_scope_and_time": {"type": "object", "additionalProperties": text},
                "route_terms": strings, "policy_source": {"type": ["string", "null"]},
            }},
        }
        return schemas.get(stage, {"type": "object"})

    def _grammar_processor(self, stage: str):
        import json


        raw = getattr(self.tokenizer, "_tokenizer", self.tokenizer)
        vocab_size = int(getattr(getattr(self.model, "args", None), "vocab_size", len(raw)))
        info = self._xgr.TokenizerInfo.from_huggingface(raw, vocab_size=vocab_size)
        compiled = self._xgr.GrammarCompiler(info).compile_json_schema(json.dumps(self._schema(stage)))
        matcher = self._xgr.GrammarMatcher(compiled, terminate_without_stop_token=False)
        bitmask = self._xgr.allocate_token_bitmask(1, info.vocab_size)
        seen: int | None = None

        def process(tokens, logits):
            nonlocal seen
            values = [int(value) for value in tokens.tolist()]
            if seen is None:
                seen = len(values)
            else:
                for token in values[seen:]:
                    if not matcher.accept_token(token):
                        raise RuntimeError("XGRAMMAR_GENERATED_TOKEN_REJECTED")
                seen = len(values)
            if matcher.is_terminated():
                return logits
            if matcher.fill_next_token_bitmask(bitmask):
                allowed = self._xgr_testing.bitmask_to_bool_mask(bitmask, vocab_size=info.vocab_size)
                mask = self._mx.array(allowed.numpy())
                return self._mx.where(mask, logits, self._mx.array(float("-inf"), logits.dtype))
            return logits

        return process

    def complete(self, stage: str, prompt: str) -> str:
        messages = [{"role": "system", "content": "You are a source-faithful extraction engine."}, {"role": "user", "content": prompt}]
        try:
            rendered = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            rendered = self.tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        return self._generate(
            self.model, self.tokenizer, prompt=rendered, max_tokens=768,
            sampler=self._sampler, logits_processors=[self._grammar_processor(stage)], verbose=False,
        )

    def count_tokens(self, text: str) -> int:
        encoded = self.tokenizer.encode(text)
        return len(encoded.ids if hasattr(encoded, "ids") else encoded)
