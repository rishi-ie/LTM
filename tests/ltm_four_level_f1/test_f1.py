from pathlib import Path

import pytest

from ltm_r2.codec import pack_program, unpack_program
from ltm_four_level_f1.cases import causal, panel, preflight
from ltm_four_level_f1.runtime import build_program, compile_root, execute, non_root_hash


def test_panel_shape_and_packed_root_causality(tmp_path: Path):
    assert len(panel())==192 and len(preflight())==8
    twins=causal("active_operators",0); results=[]; hashes=[]
    for row in twins:
        path=tmp_path/row["case_id"]; pack_program(path,build_program(row["root"],row["fixture"])); restored=unpack_program(path)
        results.append(execute(restored,row["query"])["disposition"]); hashes.append(non_root_hash(restored))
    assert results==["unknown","candidate"] and len(set(hashes))==1


@pytest.mark.parametrize("attack",["missing","unknown","duplicate","factual_port"])
def test_root_attacks_fail_closed(attack):
    row=causal("source_multiplier",0)[1]
    with pytest.raises(ValueError): execute(build_program(row["root"],row["fixture"],root_attack=attack),row["query"])


def test_evaluator_is_independent():
    source=Path(__file__).resolve().parents[2]/"src/ltm_four_level_f1/oracle.py"
    text=source.read_text()
    assert "from .runtime" not in text and "import runtime" not in text
