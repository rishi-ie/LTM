import numpy as np
import pytest

from parasite_svf.odq import (
    CoordinateCompiler,
    compile_sentence,
    qualification_panel,
    run_case,
    train_compiler,
)


def test_optimized_coordinates_and_fixed_runtime_laws():
    compiler, metrics = train_compiler()
    assert metrics["calibration_precision"] == metrics["calibration_coverage"] == 1.0
    assert (
        compile_sentence("Ada is both poet and baker.", compiler).atoms[0].coordinate
        != compile_sentence("Ada is baker.", compiler).atoms[0].coordinate
    )
    categories = {}
    for case in qualification_panel():
        categories.setdefault(case.category, case)
    for case in categories.values():
        result = run_case(case, compiler)
        assert result.disposition == case.expected_disposition
        assert result.relation == (
            None if case.expected_disposition == "unknown" else case.expected_relation
        )
        assert result == run_case(case, compiler, reverse_sources=True)


def test_coordinate_weight_corruption_is_rejected():
    compiler, _ = train_compiler()
    weights = compiler.weights.copy()
    weights.flat[0] += 1.0
    with pytest.raises(ValueError, match="ODQ_WEIGHT_HASH_MISMATCH"):
        CoordinateCompiler(compiler.manifest, np.asarray(weights, dtype="<f8"))
