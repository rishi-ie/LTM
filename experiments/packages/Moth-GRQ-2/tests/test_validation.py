from __future__ import annotations

import pytest

from moth_grq2.validation import validate_conversation


def case(turns):
    return {
        "case_id": "validation",
        "session_id": "main",
        "turns": turns,
        "checkpoints": [
            {
                "checkpoint_id": "q",
                "after_turn": len(turns) - 1,
                "question": "Is Project Delta ready?",
                "expected": "unknown",
            }
        ],
    }


def test_forget_requires_an_earlier_active_compiled_user_turn():
    validate_conversation(
        case(
            [
                {"speaker": "user", "text": "Project Delta is ready."},
                {"speaker": "forget", "text": "", "turn_index": 0},
            ]
        )
    )
    with pytest.raises(ValueError, match="GRQ2_FORGET_NOT_PRIOR"):
        validate_conversation(
            case(
                [
                    {"speaker": "user", "text": "Project Delta is ready."},
                    {"speaker": "forget", "text": "", "turn_index": 1},
                ]
            )
        )
    with pytest.raises(ValueError, match="GRQ2_FORGET_TARGET_NOT_ACTIVE"):
        validate_conversation(
            case(
                [
                    {"speaker": "assistant", "text": "Project Delta is ready."},
                    {"speaker": "forget", "text": "", "turn_index": 0},
                ]
            )
        )
