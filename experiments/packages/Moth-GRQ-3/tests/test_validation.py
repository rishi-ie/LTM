from __future__ import annotations

import pytest

from moth_grq3.validation import validate_case


def valid_case():
    return {
        "case_id": "valid",
        "category": "forget",
        "session_id": "main",
        "turns": [
            {"speaker": "user", "text": "Project Delta is ready."},
            {"speaker": "forget", "text": "", "turn_index": 0},
        ],
        "checkpoints": [
            {
                "checkpoint_id": "q",
                "after_turn": 1,
                "question": "Is Project Delta ready?",
                "expected": "unknown",
            }
        ],
    }


def test_exact_schema_and_expectation_oracle():
    validate_case(valid_case())
    malformed = valid_case()
    malformed["turns"][1] = {
        "speaker": "user",
        "text": "Hello.",
        "operation": "forget",
        "turn_index": 0,
    }
    with pytest.raises(ValueError, match="GRQ3_SCHEMA_KEYS_INVALID"):
        validate_case(malformed)
    wrong = valid_case()
    wrong["checkpoints"][0]["expected"] = "true"
    with pytest.raises(ValueError, match="GRQ3_EXPECTATION_MISMATCH"):
        validate_case(wrong)
