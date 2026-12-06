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
import warnings

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.config import RNG_SEED
from gcpsig.mmd.permutation import (
    B_PREREG,
    PermutationResult,
    _resolve_rng,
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


class TestNonFiniteStatisticIsRefused:
    """A non-finite statistic must not be reported — it produces the FLOOR p-value.

    Found by `/code-review xhigh` 2026-08-27, verified before adoption. This is the worst
    failure shape available to a permutation test: it is not noise, and it is not a wrong
    answer in a random direction. ``nan >= nan`` is False for every draw, so ``n_ge = 0``
    and ``p = 1/(B + 1)`` — the *smallest attainable* p-value, i.e. maximal significance,
    from data carrying no information. Measured before the fix: one NaN in an 8x4 sample
    returned ``observed=nan, p_value=0.001`` at B = 999, exactly the floor.

    Nothing upstream caught it. `_validate_sample` does not test finiteness, and
    ``np.maximum``/``np.exp``/``np.median`` propagate NaN silently, so pytest's
    ``filterwarnings = "error"`` never fired either.
    """

    def test_a_nan_in_the_input_is_refused_not_reported(self) -> None:
        rng = np.random.default_rng(0)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=4, delta=0.0)
        X[0, 0] = np.nan
        with pytest.raises(ValueError, match="non-finite test statistic"):
            permutation_test(X, Y, linear_mmd_squared, B=99, seed=1)

    def test_an_inf_in_the_input_is_refused(self) -> None:
        """``inf`` reaches the guard too — but only once numpy's warning is allowed through.

        The two non-finite routes are not alike, and the difference is the reason this guard
        exists. An ``inf`` makes numpy emit ``RuntimeWarning: invalid value encountered in
        reduce``, which this suite's ``filterwarnings = "error"`` turns into a failure before
        the guard is reached. A **NaN** emits nothing at all — ``np.maximum``, ``np.exp`` and
        ``np.median`` all propagate it in silence — so in production, where warnings are not
        errors, the NaN path is the one that reaches a reported p-value unannounced.

        Warnings are suppressed here deliberately, to exercise the production path rather
        than the test-harness one.
        """
        rng = np.random.default_rng(1)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=4, delta=0.0)
        Y[3, 2] = np.inf
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with pytest.raises(ValueError, match="non-finite test statistic"):
                permutation_test(X, Y, linear_mmd_squared, B=99, seed=1)

    def test_the_nan_route_emits_no_warning_at_all(self) -> None:
        """Why an input check or a warning filter is not a substitute for the guard.

        If NaN warned, ``filterwarnings = "error"`` would already have caught this class and
        the floor-p-value bug could not have survived. It does not warn, which is exactly
        why it did.
        """
        rng = np.random.default_rng(4)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=4, delta=0.0)
        X[0, 0] = np.nan
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            value = linear_mmd_squared(X, Y)
        assert np.isnan(value)
        assert caught == [], f"NaN unexpectedly warned: {[str(w.message) for w in caught]}"

    def test_a_non_finite_statistic_from_finite_inputs_is_also_refused(self) -> None:
        """The case an input check would miss, which is why the guard sits at this layer.

        The statistic is caller-supplied and arbitrary; it can go non-finite on inputs that
        are perfectly well-formed. Validating X and Y would not see this.
        """
        rng = np.random.default_rng(2)
        X, Y = _gaussian_pair(rng, n=6, m=6, d=3, delta=0.0)
        with pytest.raises(ValueError, match="non-finite test statistic"):
            permutation_test(X, Y, lambda a, b: float("nan"), B=99, seed=1)

    def test_a_statistic_finite_on_the_observed_but_not_on_a_permutation_is_refused(
        self,
    ) -> None:
        """The ``or`` in the guard, which every other test here leaves untested.

        All the cases above put a NaN in the *input*, which makes the observed statistic and
        every permutation statistic non-finite together — so ``A or B`` and ``A and B`` agree
        and a mutant swapping them survives. Measured 2026-08-27: it did.

        This separates them. The statistic is finite on the original partition and NaN on
        every permuted one, which is the shape a genuinely unstable statistic takes: the
        observed value looks perfectly ordinary and the null is quietly poisoned.
        """
        rng = np.random.default_rng(6)
        X, Y = _gaussian_pair(rng, n=6, m=6, d=3, delta=0.0)
        original = (X.tobytes(), Y.tobytes())

        def unstable(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
            if (a.tobytes(), b.tobytes()) == original:
                return 1.0
            return float("nan")

        with pytest.raises(ValueError, match="non-finite test statistic"):
            permutation_test(X, Y, unstable, B=99, seed=1)

    def test_the_result_rejects_a_non_one_dimensional_distribution(self) -> None:
        """Pins the `ndim` half of the invariant — `shape[0]` vs `shape[-1]` otherwise tie."""
        with pytest.raises(ValueError, match="must be 1-D"):
            PermutationResult(
                observed=0.0,
                permutation_distribution=np.zeros((4, 4)),
                p_value=0.5,
                B=4,
            )

    def test_finite_statistics_still_pass(self) -> None:
        """The near-miss: the guard must not reject an ordinary run."""
        rng = np.random.default_rng(3)
        X, Y = _gaussian_pair(rng, n=8, m=8, d=4, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=99, seed=1)
        assert np.isfinite(res.observed)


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


class TestResolveRngPolicy:
    """The seed rule every permutation loop draws from, branch by branch.

    Test A's engine, Test B's level loop and the §9 fast paths all draw their index stream
    from ``_resolve_rng``. Its whole content is the branch on ``seed is None``: inverting it
    makes an explicit seed silently ignored *and* the ``seed=None`` default non-deterministic,
    a breach of CLAUDE.md's single-seed rule, and every test that passes an explicit seed and
    compares a run with itself cannot tell the branches apart. These tests were written against
    Test B's copy of the rule; they moved here on 2026-11-12, when the copy was removed
    (review, ``supervised/`` chunk 1, R2).
    """

    @staticmethod
    def _draws(rng: np.random.Generator) -> npt.NDArray[np.float64]:
        return rng.random(8)

    def test_explicit_seed_is_honoured_and_sizes_do_not_enter(self) -> None:
        # If the explicit branch were bypassed, (n, m) would key the stream and
        # these two would differ; if it were taken with the sizes folded in, the
        # first pair would differ too.
        np.testing.assert_array_equal(
            self._draws(_resolve_rng(7, 5, 11)), self._draws(_resolve_rng(7, 40, 40))
        )
        assert not np.array_equal(
            self._draws(_resolve_rng(7, 5, 11)), self._draws(_resolve_rng(8, 5, 11))
        )

    def test_default_seed_is_deterministic_and_keyed_on_the_sample_sizes(self) -> None:
        np.testing.assert_array_equal(
            self._draws(_resolve_rng(None, 5, 11)), self._draws(_resolve_rng(None, 5, 11))
        )
        assert not np.array_equal(
            self._draws(_resolve_rng(None, 5, 11)), self._draws(_resolve_rng(None, 5, 12))
        )
        assert not np.array_equal(
            self._draws(_resolve_rng(None, 5, 11)), self._draws(_resolve_rng(None, 6, 11))
        )

    def test_the_default_stream_is_not_an_explicit_seed_stream(self) -> None:
        """``seed=None`` derives from ``RNG_SEED``; it is not ``default_rng(None)``.

        Two independent ``default_rng(None)`` generators agree with probability ~0,
        so this assertion is what separates "deterministic default" from "fresh
        entropy every call" — the failure mode that would make a permutation test
        unreproducible while every same-seed test still passed.
        """
        expected = np.random.default_rng(np.random.SeedSequence(entropy=[RNG_SEED, 5, 11]))
        np.testing.assert_array_equal(self._draws(_resolve_rng(None, 5, 11)), self._draws(expected))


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
        """``seed=None`` must be reproducible: same input, same stream, twice.

        This asserted only ``.shape == (200,)`` on two runs until 2026-08-27 — two
        assertions no seeding policy can fail, on a test named for the seeding policy. Its
        own comment called it "a weak but non-trivial check"; it was weak and it was
        trivial. Found by `/code-review xhigh` (`docs/testing_instructions.md` §2.1).
        """
        rng = np.random.default_rng(4)
        X, Y = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        a = permutation_test(X, Y, linear_mmd_squared, B=200)
        b = permutation_test(X, Y, linear_mmd_squared, B=200)
        assert np.array_equal(a.permutation_distribution, b.permutation_distribution)
        assert a.p_value == b.p_value

    def test_the_default_stream_actually_derives_from_rng_seed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """CLAUDE.md's single-source-of-truth claim, held to account.

        "One reproducibility seed. ``gcpsig.config.RNG_SEED`` is the single source of truth.
        All randomness — permutation tests, train/test splits, window sampling, anomaly-scan
        bootstrap — flows through it."

        Nothing on this surface tested that. Measured 2026-08-27: replacing
        ``SeedSequence(entropy=[RNG_SEED, n, m])`` with ``entropy=[n, m]`` — severing the
        project's declared seed from the default path entirely — passed all 81 tests in
        ``tests/mmd``. This test perturbs ``RNG_SEED`` itself and requires the stream to
        move, which is the only way to show the constant is load-bearing rather than
        merely mentioned.
        """
        rng = np.random.default_rng(5)
        X, Y = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        baseline = permutation_test(X, Y, linear_mmd_squared, B=200)

        with monkeypatch.context() as patched:
            patched.setattr("gcpsig.mmd.permutation.RNG_SEED", RNG_SEED + 1)
            perturbed = permutation_test(X, Y, linear_mmd_squared, B=200)

        assert not np.array_equal(
            baseline.permutation_distribution, perturbed.permutation_distribution
        ), "changing RNG_SEED left the default permutation stream identical — it is not wired in"

        restored = permutation_test(X, Y, linear_mmd_squared, B=200)
        assert np.array_equal(
            baseline.permutation_distribution, restored.permutation_distribution
        ), "the perturbation leaked past the test"


class TestEdgeCases:
    def test_b_one(self) -> None:
        """At B = 1 the p-value is confined to {0.5, 1.0}, and that is the boundary's content.

        Both original assertions were vacuous: ``res.B == 1`` reduces to ``1 == 1`` (the
        constructor stores the argument verbatim), and ``shape == (1,)`` is entailed by
        ``__post_init__``, which raises unless the length equals ``B``. Neither read anything
        about ``B = 1``. Found by the test-vacuity lens 2026-09-01.
        """
        rng = np.random.default_rng(5)
        X, Y = _gaussian_pair(rng, n=10, m=10, d=2, delta=0.0)
        res = permutation_test(X, Y, linear_mmd_squared, B=1, seed=0)
        assert res.B == 1
        # (1 + n_ge) / (B + 1) with B = 1 and n_ge in {0, 1} -> exactly 0.5 or 1.0. This is
        # the smallest value the Phipson & Smyth denominator ever takes, so an off-by-one in
        # it shows up here as 1.0 or 2.0.
        assert res.p_value in (0.5, 1.0)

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
        """The pooled set must be split at ``n``, which is the only thing n != m can get wrong.

        The original assertion was ``shape == (200,)``, entailed by ``__post_init__`` for any
        result that exists — so it passed with *equal* sizes and with a statistic that read
        neither argument. The fixture's one distinguishing property was decorative. This is
        the twin of the already-fixed `test_default_seed_stable_for_matched_shapes`; the
        earlier round found one instance and left this one four lines below it.
        """
        rng = np.random.default_rng(8)
        X, Y = _gaussian_pair(rng, n=8, m=17, d=3, delta=0.0)
        seen: list[tuple[int, int]] = []

        def recording(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
            seen.append((a.shape[0], b.shape[0]))
            return float(linear_mmd_squared(a, b))

        res = permutation_test(X, Y, recording, B=200, seed=0)
        assert res.permutation_distribution.shape == (200,)
        # Every call — observed and all 200 permutations — must see the original split.
        assert set(seen) == {(8, 17)}, f"pool split at the wrong index: {sorted(set(seen))}"

    def test_dimension_mismatch_rejected(self) -> None:
        X = np.zeros((10, 3))
        Y = np.zeros((10, 4))
        with pytest.raises(ValueError, match="share feature dimension"):
            permutation_test(X, Y, linear_mmd_squared, B=10, seed=0)


@pytest.mark.slow  # rbf arm 17.0 s measured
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


class TestTheGramEngineIsThePermutationEngine:
    """``gram_permutation_test`` against ``permutation_test`` with the statistic that builds the
    same Gram from the permuted samples (docs/optimization_ledger.md, row 23).

    Two oracles, because the engines are the same algebra and need not be the same bits: under
    some BLAS kernels a Gram entry's last place depends on where its rows sit in the product
    (CI's AVX-512 runner, 2026-12-04), so the Gram gathered from the pool can differ in the last
    place from the one built on the permuted rows. On integer-valued samples every entry is an
    exact sum of small integer products under any kernel, so the engines must agree bit for bit:
    that tests the gathering, not the BLAS. On real-valued samples they agree to the last places,
    and the p is the same: the ledger's ≤ULP claim."""

    @staticmethod
    def _rbf(X: np.ndarray, Y: np.ndarray) -> np.ndarray:
        from gcpsig.mmd.kernels import median_heuristic_sigma, rbf_gram

        Z = np.vstack([X, Y])
        return rbf_gram(Z, Z, median_heuristic_sigma(X, Y))

    @staticmethod
    def _linear(X: np.ndarray, Y: np.ndarray) -> np.ndarray:
        from gcpsig.mmd.kernels import linear_gram

        Z = np.vstack([X, Y])
        return linear_gram(Z, Z)

    @pytest.mark.parametrize(("n", "m", "d"), [(7, 31, 1), (12, 90, 3), (40, 400, 3)])
    @pytest.mark.parametrize("seed", [None, 5])
    @pytest.mark.parametrize("kernel", ["rbf", "linear"])
    def test_every_draw_is_the_permutation_engine_s(
        self, n: int, m: int, d: int, seed: int | None, kernel: str
    ) -> None:
        from gcpsig.mmd.permutation import gram_permutation_test
        from gcpsig.mmd.statistic import linear_mmd_squared, rbf_mmd_squared

        rng = np.random.default_rng(n * 100 + m + d)
        X = rng.integers(-3, 4, size=(n, d)).astype(float) + 1.0
        Y = rng.integers(-3, 4, size=(m, d)).astype(float)
        gram, stat = (
            (self._rbf, lambda a, b: rbf_mmd_squared(a, b, sigma=None))
            if kernel == "rbf"
            else (self._linear, linear_mmd_squared)
        )
        old = permutation_test(X, Y, stat, 199, seed=seed)
        new = gram_permutation_test(X, Y, gram, 199, seed=seed)
        assert new.observed == old.observed
        assert np.array_equal(new.permutation_distribution, old.permutation_distribution)
        assert new.p_value == old.p_value and new.B == old.B

    @pytest.mark.parametrize(("n", "m", "d"), [(7, 31, 1), (12, 90, 3), (40, 400, 3)])
    @pytest.mark.parametrize("kernel", ["rbf", "linear"])
    def test_on_real_valued_samples_the_p_is_the_same_and_each_draw_to_the_last_places(
        self, n: int, m: int, d: int, kernel: str
    ) -> None:
        """The ≤ULP claim: the p exactly, each statistic within 1e-12 of the draws' scale. A
        wrongly gathered block moves a statistic by its own order, about 1e12 times the bound;
        Vanda's AVX-512 kernel moved the production geometry's by at most two last places."""
        from gcpsig.mmd.permutation import gram_permutation_test
        from gcpsig.mmd.statistic import linear_mmd_squared, rbf_mmd_squared

        rng = np.random.default_rng(n * 100 + m + d)
        X = rng.standard_normal((n, d)) + 0.3
        Y = rng.standard_normal((m, d))
        gram, stat = (
            (self._rbf, lambda a, b: rbf_mmd_squared(a, b, sigma=None))
            if kernel == "rbf"
            else (self._linear, linear_mmd_squared)
        )
        old = permutation_test(X, Y, stat, 199, seed=5)
        new = gram_permutation_test(X, Y, gram, 199, seed=5)
        scale = 1e-12 * float(np.max(np.abs(old.permutation_distribution)))
        assert abs(new.observed - old.observed) <= scale
        np.testing.assert_allclose(
            new.permutation_distribution, old.permutation_distribution, rtol=0, atol=scale
        )
        assert new.p_value == old.p_value and new.B == old.B

    def test_a_gram_not_the_pool_s_is_refused(self) -> None:
        from gcpsig.mmd.permutation import gram_permutation_test

        X, Y = np.zeros((3, 1)), np.ones((4, 1))
        with pytest.raises(ValueError):
            gram_permutation_test(X, Y, lambda a, b: np.eye(6), 9, seed=1)

    def test_a_non_finite_gram_is_refused_as_the_engine_refuses(self) -> None:
        from gcpsig.mmd.permutation import gram_permutation_test

        X, Y = np.zeros((3, 1)), np.ones((4, 1))
        with pytest.raises(ValueError):
            gram_permutation_test(X, Y, lambda a, b: np.full((7, 7), np.nan), 9, seed=1)


class TestTheSumEngineIsThePermutationEngine:
    """``linear_sum_permutation_test`` against ``permutation_test`` with ``linear_mmd_squared``
    (docs/optimization_ledger.md, row 26): the era check's engine, Test A by sufficient sums.

    Three oracles. On integer-valued samples every Gram entry, every row sum and every squared
    norm is an exact integer, so the sum form and the Gram form are the same numbers before the
    divisions, and the divisions are the same operations: every draw is the same bits, with the
    guard band at zero too (that tests the sums, not the band). On real-valued samples the two
    forms round differently: the p is the same and each draw within its last places, the
    ledger's ≤ULP claim. And at the era check's smallest groups, where a draw redraws the observed
    partition and ties it in exact arithmetic, the sum form without its band moves the p (the
    positive control) and with it does not."""

    @staticmethod
    def _engine() -> object:
        from gcpsig.mmd.permutation import linear_sum_permutation_test

        return linear_sum_permutation_test

    @pytest.mark.parametrize(
        ("n", "m", "d"), [(2, 8, 3), (3, 30, 5), (12, 90, 3), (40, 400, 7), (9, 2, 4), (30, 6, 3)]
    )
    @pytest.mark.parametrize("seed", [None, 5])
    @pytest.mark.parametrize("guard", ["as_shipped", "zero"])
    def test_on_integer_samples_every_draw_is_the_permutation_engine_s(
        self, n: int, m: int, d: int, seed: int | None, guard: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import gcpsig.mmd.permutation as pm

        if guard == "zero":
            monkeypatch.setattr(pm, "SUM_ENGINE_GUARD", 0.0)
        rng = np.random.default_rng(n * 100 + m + d)
        X = rng.integers(-3, 4, size=(n, d)).astype(float) + 1.0
        Y = rng.integers(-3, 4, size=(m, d)).astype(float)
        old = permutation_test(X, Y, linear_mmd_squared, 199, seed=seed)
        new = pm.linear_sum_permutation_test(X, Y, 199, seed=seed)
        assert new.observed == old.observed
        assert np.array_equal(new.permutation_distribution, old.permutation_distribution)
        assert new.p_value == old.p_value and new.B == old.B

    @pytest.mark.parametrize(
        ("n", "m", "d"), [(2, 8, 40), (5, 50, 40), (12, 90, 3), (40, 400, 60), (50, 5, 40)]
    )
    @pytest.mark.parametrize("offset", [0.0, 0.3])
    def test_on_real_valued_samples_the_p_is_the_same_and_each_draw_to_the_last_places(
        self, n: int, m: int, d: int, offset: float
    ) -> None:
        """The ≤ULP claim: the observed statistic exactly (it is ``linear_mmd_squared(X, Y)``),
        the p exactly, each draw within 1e-12 of the draws' scale. A wrongly gathered group moves
        a statistic by its own order, about 1e12 times the bound."""
        from gcpsig.mmd.permutation import linear_sum_permutation_test

        rng = np.random.default_rng(n * 100 + m + d)
        X = rng.standard_normal((n, d)) + offset
        Y = rng.standard_normal((m, d))
        old = permutation_test(X, Y, linear_mmd_squared, 999, seed=5)
        new = linear_sum_permutation_test(X, Y, 999, seed=5)
        assert new.observed == old.observed == linear_mmd_squared(X, Y)
        scale = 1e-12 * float(np.max(np.abs(old.permutation_distribution)))
        np.testing.assert_allclose(
            new.permutation_distribution, old.permutation_distribution, rtol=0, atol=scale
        )
        assert new.p_value == old.p_value and new.B == old.B

    def test_at_the_smallest_groups_the_band_keeps_the_p_the_sum_form_alone_moves(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """2 + 8 rows: 45 labelings, so about B/45 draws redraw the observed partition and tie it
        in exact arithmetic; ``permutation_test`` breaks each tie by its own rounding. Over 20
        samples, the sum form without its band moves at least one p (the hazard is real here, so
        this test can fail), and with its band none."""
        import gcpsig.mmd.permutation as pm

        moved_without, moved_with = 0, 0
        for k in range(20):
            rng = np.random.default_rng(1000 + k)
            X = rng.standard_normal((2, 60)) * 0.4 + 0.2
            Y = rng.standard_normal((8, 60)) * 0.4
            old = permutation_test(X, Y, linear_mmd_squared, 999, seed=k)
            moved_with += pm.linear_sum_permutation_test(X, Y, 999, seed=k).p_value != old.p_value
            with monkeypatch.context() as mp:
                mp.setattr(pm, "SUM_ENGINE_GUARD", 0.0)
                bare = pm.linear_sum_permutation_test(X, Y, 999, seed=k)
            moved_without += bare.p_value != old.p_value
        assert moved_without > 0, "the positive control: the sum form alone moves a p here"
        assert moved_with == 0

    def test_the_band_hands_back_every_redraw_of_the_observed_partition(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Each draw whose event group is the observed one's rows is evaluated by
        ``linear_mmd_squared``: counted by spying on it, against the redraws counted by
        replaying ``permutation_test``'s stream."""
        import gcpsig.mmd.permutation as pm

        rng = np.random.default_rng(7)
        X, Y = rng.standard_normal((2, 30)), rng.standard_normal((8, 30))
        replay = _resolve_rng(3, 2, 8)
        idx = np.arange(10)
        redraws = 0
        for _ in range(999):
            replay.shuffle(idx)
            redraws += int(idx[:2].max()) < 2
        calls: list[int] = []
        original = linear_mmd_squared

        def spy(a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]) -> float:
            calls.append(len(a))
            return float(original(a, b))

        monkeypatch.setattr(pm, "linear_mmd_squared", spy)
        pm.linear_sum_permutation_test(X, Y, 999, seed=3)
        assert redraws > 0
        assert len(calls) - 1 >= redraws  # less the observed statistic's own call

    @pytest.mark.parametrize(
        "case",
        ["B=0", "dimensions", "one_row", "empty", "non_finite", "one_dimensional"],
    )
    def test_it_refuses_what_the_permutation_engine_refuses(self, case: str) -> None:
        from gcpsig.mmd.permutation import linear_sum_permutation_test

        X: npt.NDArray[np.float64] = np.zeros((3, 2))
        Y: npt.NDArray[np.float64] = np.ones((4, 2))
        B = 9
        if case == "B=0":
            B = 0
        elif case == "dimensions":
            Y = np.ones((4, 3))
        elif case == "one_row":
            X = np.zeros((1, 2))
        elif case == "empty":
            X = np.zeros((0, 2))
        elif case == "non_finite":
            X = np.array([[0.0, np.inf], [1.0, 0.0], [0.0, 1.0]])
        else:
            X = np.zeros(3)
        # An infinite entry first trips NumPy's invalid-value warning in both engines' observed
        # statistic (an error under this suite's filter); the refusal under test is the next one.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            with pytest.raises(ValueError):
                permutation_test(X, Y, linear_mmd_squared, B, seed=1)
            with pytest.raises(ValueError):
                linear_sum_permutation_test(X, Y, B, seed=1)
