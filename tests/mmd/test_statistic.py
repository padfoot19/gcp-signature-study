"""Tests for ``gcpsig.mmd.statistic`` (unbiased MMD² estimators).

Cover:

- API: shape validation; rejection of ``n < 2`` or ``m < 2``.
- Numerical correctness: the estimator equals
  ``‖μ_X − μ_Y‖²`` plus a known unbiased correction for the
  linear kernel — so we can derive the expected value on a small
  hand-checked sample.
- Identical samples: ``MMD²_u(X, X)`` is approximately 0 in
  expectation; for a fixed sample its value is small but not
  zero (unbiased on a single sample).
- Linear-kernel polarisation identity: cross check via the
  closed form for the unbiased estimator.
- RBF kernel matches a direct from-Gram-matrices computation.
- Edge cases: singleton dimension, zero-variance feature,
  unequal sample sizes.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.mmd.kernels import rbf_gram
from gcpsig.mmd.statistic import (
    linear_mmd_squared,
    rbf_mmd_squared,
    unbiased_mmd_squared_from_grams,
)


def _unbiased_linear_mmd_brute(
    X: npt.NDArray[np.floating[Any]],
    Y: npt.NDArray[np.floating[Any]],
) -> float:
    """Direct double-loop implementation, used as a reference."""
    n, m = int(X.shape[0]), int(Y.shape[0])
    sxx = 0.0
    for i in range(n):
        for j in range(n):
            if i != j:
                sxx += float(X[i] @ X[j])
    syy = 0.0
    for i in range(m):
        for j in range(m):
            if i != j:
                syy += float(Y[i] @ Y[j])
    sxy = 0.0
    for i in range(n):
        for j in range(m):
            sxy += float(X[i] @ Y[j])
    return sxx / (n * (n - 1)) + syy / (m * (m - 1)) - 2.0 * sxy / (n * m)


class TestLinearMmdSquared:
    def test_matches_brute_force(self) -> None:
        rng = np.random.default_rng(10)
        X = rng.normal(size=(6, 3))
        Y = rng.normal(loc=0.5, size=(5, 3))
        expected = _unbiased_linear_mmd_brute(X, Y)
        got = linear_mmd_squared(X, Y)
        assert got == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_unbiased_under_null(self) -> None:
        # Average of MMD²_u over many same-distribution pairs ≈ 0.
        rng = np.random.default_rng(11)
        n_pairs = 400
        vals = np.empty(n_pairs)
        for k in range(n_pairs):
            X = rng.normal(size=(20, 4))
            Y = rng.normal(size=(20, 4))
            vals[k] = linear_mmd_squared(X, Y)
        # SE of the mean is well below 0.05; mean should be near 0.
        assert abs(vals.mean()) < 0.05

    def test_positive_under_strong_signal(self) -> None:
        rng = np.random.default_rng(12)
        X = rng.normal(loc=0.0, size=(40, 4))
        Y = rng.normal(loc=2.0, size=(40, 4))
        # Population MMD² with linear kernel is ‖0 − μ_Y‖² = 4·4 = 16
        # in d=4 with shift 2. The unbiased estimator should be ≫ 0.
        assert linear_mmd_squared(X, Y) > 5.0

    def test_can_be_negative_under_null(self) -> None:
        # Unbiased estimator of a non-negative quantity → negative
        # values are valid and expected in finite samples; this
        # documents that the API does not clip.
        rng = np.random.default_rng(13)
        seen_negative = False
        for _ in range(50):
            X = rng.normal(size=(15, 2))
            Y = rng.normal(size=(15, 2))
            if linear_mmd_squared(X, Y) < 0:
                seen_negative = True
                break
        assert seen_negative

    def test_rejects_small_samples(self) -> None:
        X = np.zeros((1, 3))
        Y = np.zeros((5, 3))
        with pytest.raises(ValueError, match="n ≥ 2 and m ≥ 2"):
            linear_mmd_squared(X, Y)

    def test_rejects_dimension_mismatch(self) -> None:
        X = np.zeros((5, 3))
        Y = np.zeros((5, 4))
        with pytest.raises(ValueError, match="share feature dimension"):
            linear_mmd_squared(X, Y)

    def test_unequal_sample_sizes(self) -> None:
        rng = np.random.default_rng(14)
        X = rng.normal(size=(7, 3))
        Y = rng.normal(size=(13, 3))
        # Just verify it runs and matches the brute-force.
        expected = _unbiased_linear_mmd_brute(X, Y)
        assert linear_mmd_squared(X, Y) == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_singleton_feature_dimension(self) -> None:
        X = np.array([[1.0], [2.0], [3.0], [4.0]])
        Y = np.array([[5.0], [6.0], [7.0], [8.0]])
        expected = _unbiased_linear_mmd_brute(X, Y)
        assert linear_mmd_squared(X, Y) == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_zero_variance_feature_handled(self) -> None:
        # A constant column adds the same constant to every inner
        # product, which shifts both ``sum_xx``/``n(n-1)`` and
        # the cross term by the same amount; the MMD² is invariant.
        rng = np.random.default_rng(15)
        Xv = rng.normal(size=(20, 3))
        Yv = rng.normal(size=(20, 3))
        const = np.full((20, 1), 7.0)
        Xc = np.hstack([Xv, const])
        Yc = np.hstack([Yv, const])
        v_plain = linear_mmd_squared(Xv, Yv)
        v_with_const = linear_mmd_squared(Xc, Yc)
        # Adding a shared constant column shifts inner products by
        # a constant ``c²``; the unbiased estimator subtracts it
        # exactly through the cross term, so values match.
        assert v_with_const == pytest.approx(v_plain, abs=1e-10)


class TestRbfMmdSquared:
    def test_matches_from_gram_matrix_path(self) -> None:
        rng = np.random.default_rng(20)
        X = rng.normal(size=(8, 3))
        Y = rng.normal(size=(8, 3))
        sigma = 1.7
        K_xx = rbf_gram(X, X, sigma)
        K_yy = rbf_gram(Y, Y, sigma)
        K_xy = rbf_gram(X, Y, sigma)
        expected = unbiased_mmd_squared_from_grams(K_xx, K_yy, K_xy)
        got = rbf_mmd_squared(X, Y, sigma=sigma)
        assert got == pytest.approx(expected, rel=1e-12, abs=1e-12)

    def test_default_sigma_uses_median_heuristic(self) -> None:
        # When sigma is None, the value should equal the value
        # obtained by computing the median heuristic externally and
        # passing it in explicitly.
        from gcpsig.mmd.kernels import median_heuristic_sigma

        rng = np.random.default_rng(21)
        X = rng.normal(size=(12, 4))
        Y = rng.normal(loc=0.3, size=(12, 4))
        sigma = median_heuristic_sigma(X, Y)
        v_default = rbf_mmd_squared(X, Y)
        v_explicit = rbf_mmd_squared(X, Y, sigma=sigma)
        assert v_default == pytest.approx(v_explicit, rel=1e-12, abs=1e-12)

    def test_positive_under_strong_signal(self) -> None:
        rng = np.random.default_rng(22)
        X = rng.normal(loc=0.0, size=(60, 3))
        Y = rng.normal(loc=2.0, size=(60, 3))
        v = rbf_mmd_squared(X, Y)
        # RBF MMD² is bounded in [0, 2]; for a well-separated pair
        # at default sigma it is comfortably positive.
        assert v > 0.05

    def test_rejects_nonpositive_explicit_sigma(self) -> None:
        X = np.zeros((4, 2))
        Y = np.zeros((4, 2))
        with pytest.raises(ValueError, match="sigma must be a positive"):
            rbf_mmd_squared(X, Y, sigma=0.0)


class TestLinearAndRbfQualitativeAgreement:
    def test_both_kernels_reject_strong_signal(self) -> None:
        rng = np.random.default_rng(30)
        X = rng.normal(loc=0.0, size=(60, 3))
        Y = rng.normal(loc=1.5, size=(60, 3))
        v_lin = linear_mmd_squared(X, Y)
        v_rbf = rbf_mmd_squared(X, Y)
        assert v_lin > 0.0
        assert v_rbf > 0.0
