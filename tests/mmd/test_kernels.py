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
        """Closed form at σ = 2, deliberately **not** at σ = 1.

        This test read ``sigma=1.0`` until 2026-08-27, where ``2σ² = 2`` — and the whole
        bandwidth expression ``2.0 * sigma * sigma`` therefore equals the constant ``2.0``.
        Every mutant that deletes the σ dependence (``2.0 * sigma / sigma``,
        ``(2.0 / sigma) * sigma``) produces exactly this number, so the one test pinning the
        closed form was pinned at the single σ that cannot see the parameter. A saturated
        fixture in the sense of ``docs/testing_instructions.md`` §2.4: the value chosen made
        the interesting branch inert.

        σ = 2 gives ``2σ² = 8`` and separates the two by ``exp(-0.125)`` vs ``exp(-0.5)``.
        """
        X = np.array([[0.0]])
        Y = np.array([[1.0]])
        K = rbf_gram(X, Y, sigma=2.0)
        # k = exp(-1²/(2·2²)) = exp(-1/8)
        np.testing.assert_allclose(K, np.array([[np.exp(-0.125)]]))

    @pytest.mark.parametrize(
        ("sigma", "expected"),
        [
            (0.5, np.exp(-2.0)),  # 2σ² = 0.5  -> exp(-1/0.5)
            (2.0, np.exp(-0.125)),  # 2σ² = 8    -> exp(-1/8)
            (4.0, np.exp(-0.03125)),  # 2σ² = 32   -> exp(-1/32)
        ],
    )
    def test_bandwidth_is_two_sigma_squared(self, sigma: float, expected: float) -> None:
        """The kernel must respond to σ, and respond as ``exp(-d²/(2σ²))`` exactly.

        The oracle is arithmetic done by hand in the parametrisation above, not a second
        call into the module — ``docs/testing_instructions.md`` §2.3.

        Named for what it pins: not "rbf works", but *the bandwidth is 2σ², not 2*. Before
        this, the entire suite — all 16 test files that import ``gcpsig.mmd``, 82 tests —
        passed with the bandwidth replaced by the constant ``2.0``. σ is pre-registered
        (``pre_registration.md`` §6.1, "σ from median heuristic"), the RBF result is the §6.1
        robustness check, and §6.7 makes the RBF joint the Phase-5 *headline*, so a bandwidth
        error moves reported p-values in both studies.
        """
        K = rbf_gram(np.array([[0.0]]), np.array([[1.0]]), sigma=sigma)
        np.testing.assert_allclose(K, np.array([[expected]]), rtol=1e-12)

    def test_a_wider_sigma_gives_a_larger_off_diagonal_kernel(self) -> None:
        """Monotonicity in σ — a property no single-point closed form can express.

        Pins the *direction* of the dependence as well as its value, so a sign error inside
        the exponent that happened to match one hand-computed cell still fails here.
        """
        rng = np.random.default_rng(4)
        X = rng.normal(size=(6, 3))
        Y = rng.normal(size=(5, 3)) + 2.0
        values = [float(rbf_gram(X, Y, sigma=s).mean()) for s in (0.5, 1.0, 2.0, 4.0)]
        assert values == sorted(values), f"kernel must increase with sigma; got {values}"
        assert values[0] < values[-1], f"sigma must change the kernel at all; got {values}"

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
