"""Tests for ``gcpsig.mmd.kernels``.

Cover:

- API: shape and dtype contracts; rejection of degenerate inputs.
- Linear-kernel correctness against direct ``X @ Y.T``.
- RBF-kernel correctness against the closed-form on a small
  hand-checked example.
- Pairwise squared distance ≥ 0 even when ``X = Y`` (numerical
  cancellation).
- Median heuristic correctness on a hand-checked sample.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.mmd.kernels import (
    linear_gram,
    median_heuristic_sigma,
    pairwise_squared_distances,
    rbf_gram,
)


class TestLinearGram:
    def test_matches_direct_inner_product(self) -> None:
        rng = np.random.default_rng(0)
        X = rng.normal(size=(7, 3))
        Y = rng.normal(size=(5, 3))
        K = linear_gram(X, Y)
        assert K.shape == (7, 5)
        assert K.dtype == np.float64
        np.testing.assert_allclose(K, X @ Y.T, atol=1e-12)

    def test_rejects_dimension_mismatch(self) -> None:
        X = np.zeros((4, 3))
        Y = np.zeros((4, 5))
        with pytest.raises(ValueError, match="share feature dimension"):
            linear_gram(X, Y)

    def test_rejects_1d_input(self) -> None:
        X = np.zeros(10)
        Y = np.zeros((4, 1))
        with pytest.raises(ValueError, match="must be 2-D"):
            linear_gram(X, Y)

    def test_handles_singleton_dimension(self) -> None:
        X = np.array([[1.0], [2.0], [3.0]])
        Y = np.array([[4.0], [5.0]])
        K = linear_gram(X, Y)
        np.testing.assert_allclose(K, np.array([[4.0, 5.0], [8.0, 10.0], [12.0, 15.0]]))


class TestPairwiseSquaredDistances:
    def test_zero_diagonal_self_distances(self) -> None:
        rng = np.random.default_rng(1)
        X = rng.normal(size=(10, 4))
        D = pairwise_squared_distances(X, X)
        # Diagonal is exactly the self-distances; floating-point
        # cancellation can make these slightly negative pre-clip,
        # so verify the clip kicks in.
        np.testing.assert_allclose(np.diag(D), 0.0, atol=1e-10)
        assert (D >= 0.0).all()

    def test_known_distances(self) -> None:
        X = np.array([[0.0, 0.0], [1.0, 0.0]])
        Y = np.array([[0.0, 1.0], [1.0, 1.0]])
        D = pairwise_squared_distances(X, Y)
        # Distances: (0,0)-(0,1)=1, (0,0)-(1,1)=2, (1,0)-(0,1)=2, (1,0)-(1,1)=1
        np.testing.assert_allclose(D, np.array([[1.0, 2.0], [2.0, 1.0]]))


class TestRbfGram:
    def test_diagonal_self_kernel_is_one(self) -> None:
        rng = np.random.default_rng(2)
        X = rng.normal(size=(8, 5))
        K = rbf_gram(X, X, sigma=1.5)
        np.testing.assert_allclose(np.diag(K), 1.0, atol=1e-12)

    def test_known_value(self) -> None:
        X = np.array([[0.0]])
        Y = np.array([[1.0]])
        K = rbf_gram(X, Y, sigma=1.0)
        # k = exp(-1²/(2·1²)) = exp(-0.5)
        np.testing.assert_allclose(K, np.array([[np.exp(-0.5)]]))

    def test_rejects_nonpositive_sigma(self) -> None:
        X = np.zeros((3, 2))
        Y = np.zeros((3, 2))
        with pytest.raises(ValueError, match="sigma must be a positive"):
            rbf_gram(X, Y, sigma=0.0)
        with pytest.raises(ValueError, match="sigma must be a positive"):
            rbf_gram(X, Y, sigma=-1.0)


class TestMedianHeuristic:
    def test_known_sample(self) -> None:
        # Pooled sample: rows {0, 1, 4}; pairwise |Δ| = {1, 4, 3};
        # median = 3.
        X = np.array([[0.0]])
        Y = np.array([[1.0], [4.0]])
        sigma = median_heuristic_sigma(X, Y)
        assert sigma == pytest.approx(3.0)

    def test_invariant_under_swap(self) -> None:
        rng = np.random.default_rng(3)
        X = rng.normal(size=(13, 3))
        Y = rng.normal(size=(11, 3))
        s1 = median_heuristic_sigma(X, Y)
        s2 = median_heuristic_sigma(Y, X)
        assert s1 == pytest.approx(s2)

    def test_fallback_when_pool_is_singleton(self) -> None:
        X = np.array([[1.0, 2.0]])
        Y = np.array([[1.0, 2.0]])
        # Pooled pairwise distances: just one zero — falls back to 1.0
        # rather than collapsing the kernel.
        sigma = median_heuristic_sigma(X, Y)
        assert sigma == 1.0
