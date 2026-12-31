"""Ranking and AHP helper functions."""

import numpy as np
import pandas as pd


def normalize_custom_ranking(ranking_data, max_rank, min_new_scale=1, max_new_scale=9):
    """Normalize ranks into a new integer scoring scale."""
    if not np.isfinite(max_rank) or max_rank <= 1:
        raise ValueError("max_rank must be greater than 1")
    if (
        not np.isfinite([min_new_scale, max_new_scale]).all()
        or max_new_scale < min_new_scale
    ):
        raise ValueError("The new scale must be finite and increasing")
    if any(
        not np.isfinite(value) or not 1 <= value <= max_rank
        for value in ranking_data.values()
    ):
        raise ValueError("Ranks must be finite and between 1 and max_rank")
    return {
        key: min_new_scale
        + int((value - 1) / (max_rank - 1) * (max_new_scale - min_new_scale))
        for key, value in ranking_data.items()
    }


def create_ahp_matrix(normalized_ranks):
    """Create an AHP pairwise-comparison matrix from positive ranks."""
    factors = list(normalized_ranks)
    values = np.asarray(list(normalized_ranks.values()), dtype=float)
    if not values.size or not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Normalized ranks must be non-empty, positive and finite")
    return pd.DataFrame(
        values[:, None] / values[None, :], index=factors, columns=factors
    )


def calculate_ahp_weights(ahp_matrix):
    """Calculate percentage weights from an AHP pairwise-comparison matrix."""
    if ahp_matrix.empty or ahp_matrix.shape[0] != ahp_matrix.shape[1]:
        raise ValueError("AHP matrix must be non-empty and square")
    if (
        not ahp_matrix.index.is_unique
        or not ahp_matrix.columns.is_unique
        or set(ahp_matrix.index) != set(ahp_matrix.columns)
    ):
        raise ValueError(
            "AHP matrix must contain the same unique row and column factors"
        )
    ahp_matrix = ahp_matrix.loc[ahp_matrix.index, ahp_matrix.index]
    values = ahp_matrix.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("AHP matrix entries must be positive and finite")
    normalized_matrix = ahp_matrix.divide(ahp_matrix.sum(), axis=1)
    weights = normalized_matrix.mean(axis=1)
    return (weights / weights.sum()) * 100
