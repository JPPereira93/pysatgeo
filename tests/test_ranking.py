"""Tests for ranking."""

import pytest

import pysatgeo


def test_normalize_custom_ranking_returns_scaled_values():
    normalized = pysatgeo.normalize_custom_ranking(
        {"risk": 1, "slope": 3, "water": 5},
        max_rank=5,
    )

    assert normalized["risk"] == 1
    assert normalized["water"] == 9
    assert normalized["slope"] > normalized["risk"]


def test_normalize_custom_ranking_rejects_invalid_max_rank():
    with pytest.raises(ValueError, match="max_rank must be greater than 1"):
        pysatgeo.normalize_custom_ranking({"risk": 1}, max_rank=1)


def test_create_ahp_matrix_builds_expected_ratios():
    matrix = pysatgeo.create_ahp_matrix({"risk": 9, "water": 3})

    assert matrix.loc["risk", "risk"] == 1.0
    assert matrix.loc["risk", "water"] == pytest.approx(3.0)
    assert matrix.loc["water", "risk"] == pytest.approx(1 / 3)


def test_calculate_ahp_weights_sum_to_one_hundred():
    matrix = pysatgeo.create_ahp_matrix({"risk": 9, "water": 3, "road": 1})
    weights = pysatgeo.calculate_ahp_weights(matrix)

    assert weights.sum() == pytest.approx(100.0)
    assert weights["risk"] > weights["water"] > weights["road"]


def test_reject_invalid_ahp_inputs():
    import pandas as pd

    with pytest.raises(ValueError, match="positive"):
        pysatgeo.create_ahp_matrix({"a": 0, "b": 2})
    with pytest.raises(ValueError, match="square"):
        pysatgeo.calculate_ahp_weights(pd.DataFrame([[1, 2]]))
    with pytest.raises(ValueError, match="between"):
        pysatgeo.normalize_custom_ranking({"a": 8}, 5)
