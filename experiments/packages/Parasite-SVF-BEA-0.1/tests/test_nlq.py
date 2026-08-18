from pathlib import Path

import torch

from parasite_svf.nlq import (
    CAL_COUNTS,
    CONCEPTS,
    KINDS,
    TRAIN_COUNTS,
    _batch,
    _entity_key,
    _model,
    generate_rows,
)
from parasite_svf.nlq_verify import IndependentWordPiece

REPO = Path(__file__).resolve().parents[4]
MODEL = REPO / ".models" / "all-MiniLM-L6-v2"


def test_dataset_contract_and_split():
    training = generate_rows(TRAIN_COUNTS, 1019, "train")
    calibration = generate_rows(CAL_COUNTS, 2029, "cal")
    assert len(training) == 24000 and len(calibration) == 4800
    assert {row.construction_family for row in training}.isdisjoint(
        {row.construction_family for row in calibration}
    )
    assert {item for row in training for item in row.entity_tuple}.isdisjoint(
        {item for row in calibration for item in row.entity_tuple}
    )
    assert {row.kind for row in training} == set(KINDS)
    assert all(0 <= item < len(CONCEPTS) for row in training for item in row.coordinate_tuple)


def test_independent_wordpiece_matches_frozen_tokenizer():
    tokenizer, _model_value = _model(MODEL)
    verifier = IndependentWordPiece(MODEL / "vocab.txt")
    for text in (
        "Mira is a writer of poetry.",
        "Records do not identify Entity-7 as archive-cleared.",
        "Any entity that is a bread maker must also be a ledger steward.",
    ):
        encoded = tokenizer(text, return_offsets_mapping=True, add_special_tokens=True)
        ids, offsets = verifier.encode(text)
        assert ids == encoded["input_ids"]
        assert offsets == [tuple(item) for item in encoded["offset_mapping"]]


def test_multitask_shapes_and_exact_span_labels():
    tokenizer, model = _model(MODEL)
    rows = generate_rows({"positive_fact": 1, "negative_fact": 1, "conjunction": 1, "universal_rule": 1, "abstain": 1, "long_form": 1}, 7, "tiny")
    encoded, labels, _offsets = _batch(tokenizer, rows)
    with torch.no_grad():
        outputs = model(
            input_ids=encoded["input_ids"],
            attention_mask=encoded["attention_mask"],
            special_tokens_mask=encoded["special_tokens_mask"],
        )
    assert outputs[0].shape == (6, 4)
    assert outputs[1].shape == (6, 2)
    assert outputs[2].shape == outputs[3].shape == (6, 14)
    assert all(item.shape == (6, encoded["input_ids"].shape[1] + 1) for item in outputs[4:])
    assert labels["spans"].shape == (6, 6)
    assert _entity_key("  MÍRA\tStone ") == "míra stone"
