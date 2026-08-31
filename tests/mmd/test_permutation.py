"""Tests for ``gcpsig.mmd.permutation``.

Cover the API contract, the per-call reproducibility guarantee,
and the qualitative permutation-test behaviour that does **not**
need a K-S calibration to verify (those live in
``test_calibration.py``):

- Reproducibility: same seed → same permutation distribution
  byte-identically.
- Different seeds → different permutation distributions.
- Default seed (``seed=None``) is stable across calls with
  matched input shapes.
- Edge cases: ``B = 1``; very small samples ``n = m = 5``;
  unequal sample sizes.
- Power monotonicity (a smoke check of the harness's wiring; the
  full Type-I uniformity calibration is in ``test_calibration``).
"""

from __future__ import annotations

import dataclasses
import itertools

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.mmd.permutation import (
    B_PREREG,
    PermutationResult,
    permutation_test,
)
from gcpsig.mmd.statistic import linear_mmd_squared, rbf_mmd_squared


def _gaussian_pair(
    rng: np.random.Generator,
    *,
    n: int,
    m: int,
    d: int,
    delta: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Two Gaussian samples with a controlled mean shift."""
    X = rng.normal(size=(n, d))
    Y = rng.normal(loc=delta, size=(m, d))
    return X, Y


class TestPermutationResultDataclass:
    def test_fields_and_p_value_formula(self) -> None:
        rng = np.random.default_rng(0)
        X, Y = _gaussian_pair(rng, n=20, m=20, d=3, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=200, seed=1)
        assert isinstance(res, PermutationResult)
        assert res.B == 200
        assert res.permutation_distribution.shape == (200,)
        assert res.permutation_distribution.dtype == np.float64
        n_ge = int(np.sum(res.permutation_distribution >= res.observed))
        assert res.p_value == pytest.approx((1 + n_ge) / (200 + 1))

    def test_p_value_in_unit_interval(self) -> None:
        rng = np.random.default_rng(1)
        X, Y = _gaussian_pair(rng, n=30, m=30, d=2, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=100, seed=2)
        assert 1.0 / (100 + 1) <= res.p_value <= 1.0

    def test_b_prereg_constant(self) -> None:
        # Sanity: the locked permutation count exposed for callers.
        assert B_PREREG == 10_000

    def test_the_result_is_frozen(self) -> None:
        """``frozen=True`` is unpinned otherwise — the mutant to ``False`` survived.

        A result bundle a caller can mutate after the fact is a p-value a caller can edit
        after the fact, which is the shape of latitude this project's whole apparatus exists
        to remove.
        """
        rng = np.random.default_rng(0)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=2, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=50, seed=1)
        with pytest.raises(dataclasses.FrozenInstanceError):
            res.p_value = 0.001  # type: ignore[misc]

    def test_equality_is_identity_because_the_result_holds_an_array(self) -> None:
        """``eq=False`` is deliberate and load-bearing, and nothing recorded that.

        The dataclass carries ``permutation_distribution``, a numpy array. A generated
        ``__eq__`` would compare it elementwise and return an array, so ``a == b`` raises
        "truth value of an array with more than one element is ambiguous" — turning any
        incidental equality check, an ``in`` test or an ``assertEqual``, into a crash.
        ``eq=False`` falls back to identity, which is well-defined.

        The ``eq=False -> True`` mutant survived the whole mmd-consuming suite. This test
        pins the *reason*: two runs with the same seed produce equal p-values and must still
        compare unequal, because they are different objects.
        """
        rng = np.random.default_rng(1)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=2, delta=0.0)
        a = permutation_test(X, Y, linear_mmd_squared, B=50, seed=3)
        b = permutation_test(X, Y, linear_mmd_squared, B=50, seed=3)
        assert a.p_value == b.p_value, "same seed must give the same p-value"
        assert a != b, "equality must be identity, not field-wise"
        assert a == a


class TestPhipsonSmythTieRule:
    """Permutations that *tie* the observed statistic count toward the p-value.

    ``docs/pre_registration.md`` §6.1 fixes the p-value as
    ``(1 + #{T_perm ≥ T_obs}) / (B + 1)``, citing Phipson & Smyth (2010). The
    published point of that formula is that the observed value is itself one of
    the permutation outcomes, so it must be counted: with ``>`` in place of
    ``≥`` the estimator is anti-conservative and no longer exact for finite
    ``B``.

    Every other test here compares the p-value against ``n_ge`` recomputed from
    the module's *own* returned distribution, which cannot separate the two
    rules — on a continuous statistic exact ties have probability zero, so both
    give the same number on every fixture in this file. Verified: mutating the
    comparison to ``>`` left all thirteen tests passing. A tie has to be
    constructed deliberately, and a degenerate statistic is the honest way to do
    it — every permutation then returns exactly ``T_obs``.

    References
    ----------
    Phipson & Smyth (2010), "Permutation P-values Should Never Be Zero",
    Stat. Appl. Genet. Mol. Biol. 9(1).
    """

    def test_a_statistic_tied_on_every_permutation_gives_p_equal_to_one(self) -> None:
        rng = np.random.default_rng(11)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=2, delta=0.0)
        B = 50

        def constant_statistic(_a: npt.NDArray[np.float64], _b: npt.NDArray[np.float64]) -> float:
            return 1.0

        res = permutation_test(X, Y, constant_statistic, B=B, seed=3)
        # All B permuted values equal the observed one, so all B tie.
        assert np.all(res.permutation_distribution == res.observed)
        # Counting ties: (1 + B) / (B + 1) = 1. Excluding them: 1 / (B + 1).
        assert res.p_value == pytest.approx(1.0)
        assert res.p_value != pytest.approx(1.0 / (B + 1))

    def test_ties_are_counted_when_only_some_permutations_tie(self) -> None:
        """The partial case, so the rule is pinned away from the degenerate one.

        A statistic that reports a coarse *rank* rather than a real number puts a
        controllable share of permutations exactly on the observed value. Whatever
        that share is, counting it or not changes the p-value, and the count must
        include it.
        """
        rng = np.random.default_rng(12)
        X, Y = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        B = 60

        def coarse_statistic(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
            # Quantised hard enough that exact ties are common but not universal.
            return float(np.round(linear_mmd_squared(a, b), 1))

        res = permutation_test(X, Y, coarse_statistic, B=B, seed=4)
        n_tied = int(np.sum(res.permutation_distribution == res.observed))
        n_strictly_greater = int(np.sum(res.permutation_distribution > res.observed))
        assert n_tied > 0, "fixture must actually produce ties, or it proves nothing"

        assert res.p_value == pytest.approx((1 + n_strictly_greater + n_tied) / (B + 1))
        assert res.p_value != pytest.approx((1 + n_strictly_greater) / (B + 1))


class TestReproducibility:
    def test_same_seed_byte_identical(self) -> None:
        rng = np.random.default_rng(2)
        X, Y = _gaussian_pair(rng, n=12, m=15, d=3, delta=0.0)
        r1 = permutation_test(X, Y, linear_mmd_squared, B=300, seed=42)
        r2 = permutation_test(X, Y, linear_mmd_squared, B=300, seed=42)
        np.testing.assert_array_equal(r1.permutation_distribution, r2.permutation_distribution)
        assert r1.observed == r2.observed
        assert r1.p_value == r2.p_value

    def test_different_seeds_differ(self) -> None:
        rng = np.random.default_rng(3)
        X, Y = _gaussian_pair(rng, n=15, m=15, d=3, delta=0.0)
        r1 = permutation_test(X, Y, linear_mmd_squared, B=300, seed=1)
        r2 = permutation_test(X, Y, linear_mmd_squared, B=300, seed=2)
        # Observed statistic does not depend on seed.
        assert r1.observed == r2.observed
        # Permutation distributions almost certainly differ.
        assert not np.array_equal(r1.permutation_distribution, r2.permutation_distribution)

    def test_default_seed_stable_for_matched_shapes(self) -> None:
        rng = np.random.default_rng(4)
        X1, Y1 = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        X2, Y2 = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        r1 = permutation_test(X1, Y1, linear_mmd_squared, B=200)
        r2 = permutation_test(X2, Y2, linear_mmd_squared, B=200)
        # Different input data → different observed/p, but the
        # *permutation index stream* (and therefore the relative
        # ranks) is keyed on the shapes alone via the
        # SeedSequence(entropy=[RNG_SEED, n, m]) policy. A weak
        # but non-trivial check: both runs should populate the
        # full distribution without exception.
        assert r1.permutation_distribution.shape == (200,)
        assert r2.permutation_distribution.shape == (200,)


class TestEdgeCases:
    def test_b_one(self) -> None:
        rng = np.random.default_rng(5)
        X, Y = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=1, seed=0)
        assert res.B == 1
        assert res.permutation_distribution.shape == (1,)

    def test_b_zero_rejected(self) -> None:
        rng = np.random.default_rng(6)
        X, Y = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        with pytest.raises(ValueError, match="B must be ≥ 1"):
            permutation_test(X, Y, linear_mmd_squared, B=0, seed=0)

    def test_small_samples(self) -> None:
        rng = np.random.default_rng(7)
        X, Y = _gaussian_pair(rng, n=5, m=5, d=2, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=200, seed=0)
        # 252 distinct partitions = C(10,5); B=200 is fine. Just
        # check the harness completes and produces a valid p.
        assert 1.0 / 201.0 <= res.p_value <= 1.0

    def test_unequal_sample_sizes(self) -> None:
        rng = np.random.default_rng(8)
        X, Y = _gaussian_pair(rng, n=8, m=17, d=3, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=200, seed=0)
        assert res.permutation_distribution.shape == (200,)

    def test_dimension_mismatch_rejected(self) -> None:
        X = np.zeros((10, 3))
        Y = np.zeros((10, 4))
        with pytest.raises(ValueError, match="share feature dimension"):
            permutation_test(X, Y, linear_mmd_squared, B=10, seed=0)


class TestPowerMonotonicity:
    @pytest.mark.parametrize("kernel_name", ["linear", "rbf"])
    def test_rejection_rate_nondecreasing(self, kernel_name: str) -> None:
        deltas = [0.0, 0.1, 0.3, 0.5, 1.0]
        n_pairs = 60
        n_per = 30
        d = 3
        B = 200
        alpha = 0.05

        if kernel_name == "linear":
            stat = linear_mmd_squared
        else:
            stat = rbf_mmd_squared

        rejections = []
        for delta in deltas:
            n_reject = 0
            for k in range(n_pairs):
                pair_rng = np.random.default_rng(1_000 + 1000 * int(delta * 100) + k)
                X = pair_rng.normal(size=(n_per, d))
                Y = pair_rng.normal(loc=delta, size=(n_per, d))
                res = permutation_test(X, Y, stat, B=B, seed=2_000 + k)
                if res.p_value <= alpha:
                    n_reject += 1
            rejections.append(n_reject / n_pairs)

        # Expected pattern: ~α at δ=0, increasing to high power at δ=1.0.
        # Test the qualitative shape: monotone non-decreasing within
        # tolerance, and clear separation between endpoints.
        for prev, nxt in itertools.pairwise(rejections):
            # Allow small downticks from finite-sample noise.
            assert nxt + 0.10 >= prev
        assert rejections[0] < 0.20  # Type-I near alpha (with slack)
        assert rejections[-1] > 0.80  # power high at δ=1.0
