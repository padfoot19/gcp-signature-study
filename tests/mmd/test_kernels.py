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


class TestSampleValidationAtTheCallSites:
    """`_validate_sample`'s two size guards, exercised through the public functions.

    ``docs/testing_instructions.md`` §2.5: test a guard through the path that calls it, not
    through the validator. Five mutants lived on these two lines
    (``arr.shape[0] < 1`` -> ``< 0`` / ``shape[1] < 1``, ``arr.shape[1] < 1`` -> ``< 0``)
    and survived the whole mmd-consuming suite, because nothing passed an empty sample to
    anything.

    **`median_heuristic_sigma` is the entry point these tests use, and the choice is the
    point.** It is the only one of the four where the guard is the *sole* defence: with the
    ``n < 1`` guard dead, `linear_gram` and `rbf_gram` return an empty ``(0, m)`` Gram and
    `linear_mmd_squared` still raises — from the **second** guard in
    `unbiased_mmd_squared_from_grams`, which is also a ``ValueError``, so a
    ``pytest.raises(ValueError)`` there passes with the first guard removed (§2.6).
    `median_heuristic_sigma` has no such second line: measured 2026-08-27, with the guard
    dead it returns **2.03** — a perfectly plausible σ computed from one sample alone. A
    silent wrong number, not a crash, feeding a pre-registered kernel.
    """

    @pytest.mark.parametrize("fn", [linear_gram, median_heuristic_sigma])
    def test_an_empty_sample_is_rejected(self, fn: object) -> None:
        good = np.ones((3, 4))
        empty = np.empty((0, 4))
        with pytest.raises(ValueError, match="at least one sample"):
            fn(empty, good)  # type: ignore[operator]
        with pytest.raises(ValueError, match="at least one sample"):
            fn(good, empty)  # type: ignore[operator]

    def test_an_empty_sample_is_rejected_by_rbf_gram(self) -> None:
        with pytest.raises(ValueError, match="at least one sample"):
            rbf_gram(np.empty((0, 4)), np.ones((3, 4)), sigma=1.0)

    @pytest.mark.parametrize("fn", [linear_gram, median_heuristic_sigma])
    def test_a_sample_with_no_features_is_rejected(self, fn: object) -> None:
        """The `d < 1` guard — a ``(n, 0)`` array is 2-D, so the ndim check lets it through."""
        featureless = np.empty((3, 0))
        with pytest.raises(ValueError, match="at least one feature"):
            fn(featureless, featureless)  # type: ignore[operator]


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

    def test_fallback_is_exactly_one_when_every_pooled_point_is_identical(self) -> None:
        """The reachable fallback, pinned to its exact value.

        Renamed from ``test_fallback_when_pool_is_singleton`` on 2026-08-27: the pool here
        has **two** points, not one, so the old name claimed a condition the body did not
        construct (``docs/testing_instructions.md`` §2.1). `_validate_sample` requires a row
        of each of X and Y, so a singleton pool cannot be built at all — the branch that
        name referred to was unreachable and has been removed.

        ``== 1.0`` and not ``approx``: the fallback is a literal the docstring promises, so
        the assertion should fail if it drifts to 1.1. It did not, before this — the
        ``1.0 -> 1.1`` mutant survived the whole mmd-consuming suite.
        """
        X = np.array([[1.0, 2.0]])
        Y = np.array([[1.0, 2.0]])
        # Pooled pairwise distances: a single zero, so the median is zero and the
        # `sigma <= 0` route returns the fallback rather than collapsing the kernel.
        assert median_heuristic_sigma(X, Y) == 1.0

    def test_the_fallback_needs_only_half_the_pairs_to_coincide(self) -> None:
        """The real trigger is ``median == 0``, not "every distance is zero".

        This pins the correction to a claim this docstring itself made and got wrong on
        2026-08-27: the fallback was documented as firing only when the pool had "fewer
        than two distinct points". A **median** of zero needs only half the pairs to
        coincide. Here the pool holds three distinct points — twelve copies of one and two
        others — and still takes the fallback, which no reading of the old wording admits.

        Found by `/code-review xhigh` 2026-08-27. It matters beyond the wording: at the
        production feature map ``‖x‖ ≈ 7–13``, σ = 1.0 sends every off-diagonal RBF entry
        to ≈ 0, so the §6.1 robustness arm and the §6.7 Phase-5 RBF headline return a null
        with no power and no error raised.
        """
        duplicated = np.ones((12, 3))
        distinct = np.array([[5.0, 5.0, 5.0], [9.0, 9.0, 9.0]])
        pool_x = np.vstack([duplicated, distinct])
        assert len(np.unique(np.vstack([pool_x, distinct[:1]]), axis=0)) == 3
        assert median_heuristic_sigma(pool_x, distinct[:1]) == 1.0

    def test_a_minority_of_coincident_pairs_does_not_take_the_fallback(self) -> None:
        """The near-miss: below half, the median is a real distance and must be returned.

        Without this, ``median == 0`` could be widened to ``mean == 0`` or to "any zero
        distance" and the test above would not notice.
        """
        pool = np.array([[0.0], [0.0], [10.0], [20.0], [30.0]])
        sigma = median_heuristic_sigma(pool, np.array([[40.0]]))
        assert sigma > 0.0 and sigma != 1.0

    def test_three_identical_points_also_take_the_fallback(self) -> None:
        """Not a singleton-pool artefact: any all-identical pool has median distance 0."""
        X = np.array([[4.0], [4.0]])
        Y = np.array([[4.0], [4.0]])
        assert median_heuristic_sigma(X, Y) == 1.0

    def test_a_pool_of_two_distinct_points_uses_their_distance(self) -> None:
        """The boundary the fallback must NOT swallow — n_z = 2 with a real distance.

        Pins the smallest pool that has a genuine median against the fallback taking it:
        `n_z < 2` widened to `<= 2` would return 1.0 here instead of 3.0. That widening
        survived every test until now, because the only two-point fixture had *identical*
        points and so returned 1.0 either way — a saturated fixture (§2.4).
        """
        assert median_heuristic_sigma(np.array([[0.0]]), np.array([[3.0]])) == pytest.approx(3.0)
