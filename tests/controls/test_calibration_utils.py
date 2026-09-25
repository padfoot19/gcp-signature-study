"""Tests for ``gcpsig.controls.calibration_utils``."""

from __future__ import annotations

import math

import numpy as np
import pytest

from gcpsig.controls.calibration_utils import (
    MONOTONE_TOLERANCE,
    PowerCurveResult,
    autocorrelation_block_length,
    ks_uniformity_test,
    lattice_counts,
    monotone_within,
    power_curve,
)

# ---------------------------------------------------------------------------
# ks_uniformity_test
# ---------------------------------------------------------------------------


class TestKSUniformityTest:
    def test_uniform_passes(self) -> None:
        rng = np.random.default_rng(42)
        p_values = rng.uniform(0.0, 1.0, size=2_000)
        result = ks_uniformity_test(p_values)
        assert result.passed
        assert result.p_value > 0.05
        assert result.n == 2_000
        assert result.alpha == 0.05

    def test_non_uniform_fails(self) -> None:
        # Beta(2, 5) is sharply non-uniform on [0, 1]
        rng = np.random.default_rng(42)
        p_values = rng.beta(2.0, 5.0, size=2_000)
        result = ks_uniformity_test(p_values)
        assert not result.passed
        assert result.p_value < 1e-3

    def test_alpha_threshold_drives_passed(self) -> None:
        # Pick a borderline distribution and check that the flag flips with alpha
        rng = np.random.default_rng(0)
        p_values = rng.uniform(0.0, 1.0, size=200)
        loose = ks_uniformity_test(p_values, alpha=1e-9)
        strict = ks_uniformity_test(p_values, alpha=1.0)
        assert loose.passed  # lower bar → almost always passes
        assert not strict.passed  # alpha=1 → can never exceed

    def test_empty_input_rejected(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            ks_uniformity_test([])

    def test_2d_input_rejected(self) -> None:
        with pytest.raises(ValueError, match="1-D"):
            ks_uniformity_test(np.zeros((3, 3)))

    def test_out_of_range_p_value_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"\[0, 1\]"):
            ks_uniformity_test([0.1, 0.5, 1.5])

    def test_the_range_is_closed_at_both_ends(self) -> None:
        """``[0, 1]`` means inclusive, and only the far side of it was tested.

        1.5 is rejected by any plausible bound, so the guard could tighten to an open
        interval and nothing would fail — yet a permutation p-value of exactly 1.0 is
        the ordinary outcome when no draw exceeds the observed statistic, and it would
        then be refused as out of range. The rejected side needs values that sit just
        outside, not far outside.
        """
        ok = ks_uniformity_test([0.0, 0.25, 0.5, 0.75, 1.0])
        assert math.isfinite(ok.statistic)
        for bad in ([0.1, 0.5, -1e-12], [0.1, 0.5, 1.0 + 1e-12]):
            with pytest.raises(ValueError, match=r"\[0, 1\]"):
                ks_uniformity_test(bad)

    def test_non_finite_rejected(self) -> None:
        with pytest.raises(ValueError, match="non-finite"):
            ks_uniformity_test([0.1, float("nan"), 0.3])


# ---------------------------------------------------------------------------
# power_curve
# ---------------------------------------------------------------------------


class TestPowerCurve:
    def test_recovers_known_rejection_probability(self) -> None:
        # Test fn rejects with probability `delta`. Power curve should recover δ.
        def reject_with_prob_delta(delta: float, rng: np.random.Generator) -> bool:
            return bool(rng.random() < delta)

        deltas = (0.0, 0.25, 0.5, 0.75, 1.0)
        result = power_curve(reject_with_prob_delta, deltas, n_simulations=2_000)
        # SE on each estimate ≤ sqrt(0.25/2000) ≈ 0.011; 5σ ≈ 0.055.
        for d, p in zip(deltas, result.powers, strict=True):
            assert abs(p - d) < 0.06, f"delta={d}: power={p}, expected ≈ {d}"

    def test_monotonicity_check(self) -> None:
        # Build a result by hand to test the predicate directly
        result = PowerCurveResult(
            deltas=(0.0, 0.1, 0.2, 0.5),
            powers=(0.05, 0.10, 0.30, 0.85),
            n_simulations=1_000,
            alpha=0.05,
        )
        assert result.is_monotonic_increasing()

        bad = PowerCurveResult(
            deltas=(0.0, 0.1, 0.2),
            powers=(0.5, 0.05, 0.6),  # huge dip
            n_simulations=1_000,
            alpha=0.05,
        )
        assert not bad.is_monotonic_increasing(tolerance=0.05)
        # With a generous tolerance, the dip is forgiven
        assert bad.is_monotonic_increasing(tolerance=0.5)

    def test_power_at_lookup(self) -> None:
        result = PowerCurveResult(
            deltas=(0.0, 0.1, 0.5),
            powers=(0.04, 0.50, 0.90),
            n_simulations=100,
            alpha=0.05,
        )
        assert result.power_at(0.1) == 0.50
        assert result.power_at(0.5) == 0.90
        with pytest.raises(KeyError):
            result.power_at(0.3)

    def test_the_lookup_tolerance_is_inclusive(self) -> None:
        """``abs(d - delta) <= atol`` — exact hits and misses never reach the boundary.

        Every existing lookup passes a grid value verbatim, so the comparison could
        become strict without failing. The tolerance exists because callers hold
        floats that have been through arithmetic; a match at exactly ``atol`` is the
        case it is there to serve.

        The offsets are **dyadic**, and that is the whole point. My first attempt used
        ``0.1 + 1e-9`` against ``atol=1e-9``, where the realised difference is
        9.999999994736442e-10 — just *inside* the tolerance, so ``<`` and ``<=`` agree
        and the mutant survived. Landing exactly on the bound needs values that are
        exact in binary: ``1.0 + 2**-20`` differs from ``1.0`` by precisely ``2**-20``.
        """
        atol = 2.0**-20
        result = PowerCurveResult(
            deltas=(0.0, 1.0, 2.0), powers=(0.04, 0.50, 0.90), n_simulations=100, alpha=0.05
        )
        assert abs((1.0 + atol) - 1.0) == atol, "the fixture must sit exactly on the bound"
        assert result.power_at(1.0 + atol, atol=atol) == 0.50
        with pytest.raises(KeyError, match="not in evaluated grid"):
            result.power_at(1.0 + 2.0 * atol, atol=atol)

    def test_monotonicity_is_inclusive_at_the_tolerance(self) -> None:
        """``nxt < prev - tolerance`` — a dip of exactly ``tolerance`` is forgiven.

        The existing case uses a "huge dip" and a generous tolerance, so the rule
        holds under any perturbation of the comparison. §6.8.3's acceptance rule turns
        on this exact bound, and the default 0.05 is calibrated as two standard errors
        at n = 400 — which only means anything if the bound is where it says it is.
        """
        at_bound = PowerCurveResult(
            deltas=(0.0, 0.1), powers=(0.50, 0.45), n_simulations=400, alpha=0.05
        )
        assert at_bound.is_monotonic_increasing(tolerance=0.05)
        just_past = PowerCurveResult(
            deltas=(0.0, 0.1), powers=(0.50, 0.45 - 1e-9), n_simulations=400, alpha=0.05
        )
        assert not just_past.is_monotonic_increasing(tolerance=0.05)

    def test_reproducibility_same_seed(self) -> None:
        def reject_with_prob_delta(delta: float, rng: np.random.Generator) -> bool:
            return bool(rng.random() < delta)

        a = power_curve(reject_with_prob_delta, [0.1, 0.5], n_simulations=200, seed=7)
        b = power_curve(reject_with_prob_delta, [0.1, 0.5], n_simulations=200, seed=7)
        assert a.powers == b.powers

    def test_different_seed_gives_different_curve(self) -> None:
        def reject_with_prob_delta(delta: float, rng: np.random.Generator) -> bool:
            return bool(rng.random() < delta)

        a = power_curve(reject_with_prob_delta, [0.5], n_simulations=200, seed=7)
        b = power_curve(reject_with_prob_delta, [0.5], n_simulations=200, seed=8)
        assert a.powers != b.powers

    def test_synthetic_injection_acceptance_shape(self) -> None:
        # Mimic §6.8.3: deltas ∈ {0.01, 0.05, 0.1, 0.3, 0.5}; require monotone
        # and power(0.5) ≥ 0.80. Use a test fn that maps δ → reject prob roughly
        # like the protocol expects.
        def fake_test(delta: float, rng: np.random.Generator) -> bool:
            # Probability of rejection grows with delta, hits ~0.95 at 0.5
            prob = 1.0 - math.exp(-6.0 * delta)
            return bool(rng.random() < prob)

        result = power_curve(
            fake_test,
            [0.01, 0.05, 0.1, 0.3, 0.5],
            n_simulations=1_000,
            seed=42,
        )
        assert result.is_monotonic_increasing()
        assert result.power_at(0.5) >= 0.80

    def test_empty_deltas_rejected(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            power_curve(lambda d, rng: True, [], n_simulations=10)

    def test_non_positive_n_simulations_rejected(self) -> None:
        with pytest.raises(ValueError, match="n_simulations"):
            power_curve(lambda d, rng: True, [0.5], n_simulations=0)

    def test_one_simulation_is_legal_and_the_count_starts_at_zero(self) -> None:
        """Two things the existing cases cannot see, on the same call.

        The size guard was only ever tripped, never satisfied at its boundary, so
        ``n_simulations <= 0`` could tighten to ``<= 1`` and refuse a legal
        single-simulation curve.

        And the rejection counter's initial value was free. Every power assertion in
        this file is a range or a comparison — "recovers a known rejection
        probability" to within Monte-Carlo error, monotonicity, reproducibility — and
        all of them tolerate a count that starts at 1 instead of 0. A deterministic
        test function makes the power exact, so the accumulator has nowhere to hide.
        """
        always = power_curve(lambda d, rng: True, [0.5], n_simulations=1, seed=0)
        assert always.powers == (1.0,)
        never = power_curve(lambda d, rng: False, [0.5], n_simulations=1, seed=0)
        assert never.powers == (0.0,), "an accumulator starting anywhere but 0 shows here"
        # A half-rejecting function pins the divisor as well as the origin.
        calls = {"n": 0}

        def alternate(_d: float, _rng: object) -> bool:
            calls["n"] += 1
            return calls["n"] % 2 == 0

        half = power_curve(alternate, [0.5], n_simulations=4, seed=0)
        assert half.powers == (0.5,)
        assert half.n_simulations == 4


# ---------------------------------------------------------------------------
# autocorrelation_block_length
# ---------------------------------------------------------------------------


def _ar1(n: int, rho: float, seed: int) -> np.ndarray:
    """Generate a Gaussian AR(1) series for testing."""
    rng = np.random.default_rng(seed)
    var = 1.0
    eps_var = var * (1.0 - rho * rho)
    y = np.empty(n, dtype=np.float64)
    y[0] = rng.normal(0.0, math.sqrt(var))
    eps = rng.normal(0.0, math.sqrt(eps_var), size=n - 1)
    for t in range(1, n):
        y[t] = rho * y[t - 1] + eps[t - 1]
    return y


def _ar1_plus_periodic(n: int, rho: float, period: int, amp: float, seed: int) -> np.ndarray:
    """AR(1) short-range structure + a weak sinusoid at ``period``.

    The empirical ACF dips below 0.1 at short lag (AR(1) decorrelation) then
    **re-rises** above 0.1 near lag ``period`` — the diurnal-periodicity
    signature the §9.3 sup-window rule handles and first-crossing does not.
    """
    rng = np.random.default_rng(seed)
    eps = rng.normal(0.0, math.sqrt(1.0 - rho * rho), size=n)
    ar = np.empty(n, dtype=np.float64)
    ar[0] = eps[0]
    for t in range(1, n):
        ar[t] = rho * ar[t - 1] + eps[t]
    ticks = np.arange(n, dtype=np.float64)
    return ar + amp * np.sin(2.0 * np.pi * ticks / period)


def _acf_at_lag(x: np.ndarray, lag: int) -> float:
    """Normalised empirical ACF of ``x`` at ``lag`` (matches the primitive)."""
    centred = x - x.mean()
    return float(np.dot(centred[:-lag], centred[lag:]) / np.dot(centred, centred))


class TestMonotoneWithin:
    """The §6.8.3 monotone rule, registered by amendment 2026-09-25 (reuse lens R1).

    Every oracle below is arithmetic on the counts, done by hand: a step down of ``k_prev − k_next``
    rejections is monotone iff it is at most ``tolerance × n``.
    """

    def test_the_registered_tolerance_is_0_05(self) -> None:
        """§6.8 item 3 as amended 2026-09-25: no step down larger than 0.05.

        Three copies of this number existed. The one that decided the recorded §6.8.3 PASS could be
        changed to 0.02, turning that PASS's "monotone" false, while 318 tests stayed green.
        """
        assert MONOTONE_TOLERANCE == 0.05

    def test_a_step_of_exactly_the_tolerance_is_monotone_on_the_counts(self) -> None:
        """0.14 → 0.11 at n = 100 is 14 → 11, a step of 3 = 0.03 × 100: monotone at 0.03.

        In floating point ``0.14 − 0.03`` is 0.11000000000000001, so the same step was judged
        not monotone; given no ``n``, the helper still falls back to that form.
        """
        assert monotone_within([0.14, 0.11], tolerance=0.03, n=100)
        assert not monotone_within([0.14, 0.10], tolerance=0.03, n=100)
        assert not monotone_within([0.14, 0.11], tolerance=0.03)

    def test_off_the_lattice_it_is_the_floating_point_rule(self) -> None:
        assert monotone_within([0.5, 0.45], tolerance=0.05, n=400)  # 200 → 180, a step of 20
        assert not monotone_within([0.5, 0.45 - 1e-9], tolerance=0.05, n=400)
        # The first case is on the lattice (0.45 × 400 = 180), so the fallback was only ever seen
        # returning False; a fallback that always refused passed (vacuity lens, 2026-09-25).
        assert lattice_counts([0.5, 0.45 + 1e-9], 400) is None, "fixture must be off the lattice"
        assert monotone_within([0.5, 0.45 + 1e-9], tolerance=0.05, n=400)

    def test_a_flat_or_rising_curve_is_monotone_at_zero_tolerance(self) -> None:
        assert monotone_within([0.1, 0.1, 0.5], tolerance=0.0, n=10)
        assert not monotone_within([0.2, 0.1], tolerance=0.0, n=10)

    def test_a_non_finite_power_is_not_monotone(self) -> None:
        assert not monotone_within([0.1, float("nan"), 0.5], n=10)
        assert not monotone_within([0.1, float("inf")])

    @pytest.mark.parametrize("tolerance", [-0.01, float("nan"), float("inf")])
    @pytest.mark.parametrize("n", [None, 10])
    def test_a_negative_nan_or_infinite_tolerance_is_refused_on_both_paths(
        self, tolerance: float, n: int | None
    ) -> None:
        """L7 (linear lens, 2026-09-25): ``inf`` was refused on the exact path (by ``Fraction``,
        as a side effect) and accepted on the floating-point one."""
        with pytest.raises(ValueError):
            monotone_within([0.1, 0.2], tolerance=tolerance, n=n)


class TestAutocorrelationBlockLength:
    def test_iid_noise_returns_one(self) -> None:
        # White noise: ACF(1) ≈ 1/sqrt(n) ≈ 0.0032 for n=100k, well below 0.1.
        rng = np.random.default_rng(42)
        x = rng.normal(size=100_000)
        assert autocorrelation_block_length(x) == 1

    def test_ar1_rho_0_5_recovers_lag4(self) -> None:
        # For ρ=0.5: ACF(k) = 0.5^k. First k with 0.5^k < 0.1 is k=4 (0.0625).
        x = _ar1(50_000, rho=0.5, seed=42)
        assert autocorrelation_block_length(x) == 4

    def test_ar1_rho_0_9_recovers_lag22(self) -> None:
        # For ρ=0.9: 0.9^21 ≈ 0.1094, 0.9^22 ≈ 0.0985 < 0.1. Allow ±1 from
        # finite-sample noise.
        x = _ar1(200_000, rho=0.9, seed=42)
        block = autocorrelation_block_length(x)
        assert block in (21, 22, 23)

    def test_threshold_parameter_honoured(self) -> None:
        # For ρ=0.8 and threshold=0.5: 0.8^4 = 0.4096 < 0.5, 0.8^3 = 0.512 > 0.5.
        x = _ar1(50_000, rho=0.8, seed=42)
        assert autocorrelation_block_length(x, threshold=0.5) == 4

    def test_capping_at_max_lag_seconds(self) -> None:
        # Strongly correlated short series whose ACF stays high — should hit the cap.
        x = _ar1(500, rho=0.99, seed=42)
        block = autocorrelation_block_length(x, max_lag_seconds=50)
        # ACF stays high; capped at min(50, 499) = 50.
        assert block == 50

    def test_zero_variance_rejected(self) -> None:
        with pytest.raises(ValueError, match="zero variance"):
            autocorrelation_block_length(np.full(100, 3.14))

    def test_too_short_rejected(self) -> None:
        with pytest.raises(ValueError, match="too short"):
            autocorrelation_block_length([1.0])

    def test_non_finite_rejected(self) -> None:
        with pytest.raises(ValueError, match="non-finite"):
            autocorrelation_block_length([1.0, float("nan"), 3.0])

    def test_invalid_threshold_rejected(self) -> None:
        x = _ar1(100, rho=0.3, seed=1)
        with pytest.raises(ValueError, match="threshold"):
            autocorrelation_block_length(x, threshold=0.0)
        with pytest.raises(ValueError, match="threshold"):
            autocorrelation_block_length(x, threshold=1.5)

    def test_invalid_max_lag_rejected(self) -> None:
        x = _ar1(100, rho=0.3, seed=1)
        with pytest.raises(ValueError, match="max_lag_seconds"):
            autocorrelation_block_length(x, max_lag_seconds=0)

    def test_2d_input_rejected(self) -> None:
        with pytest.raises(ValueError, match="1-D"):
            autocorrelation_block_length(np.zeros((10, 2)))


class TestPeriodicityPresent:
    """§9.3 sup-window rule vs a dip-then-re-rise (diurnal) ACF (amendment 2026-07-08).

    The first-crossing rule this replaced was structurally blind to an ACF
    that dips below the threshold at short lag and re-rises near the period
    (24, the diurnal-24h analogue): it returned the short block, which the
    moving-block bootstrap then used to destroy the diurnal dependence
    (anti-conservative null). These tests pin that the sup-window rule is not
    fooled. The series is deterministic (fixed seed, n large enough that the
    empirical ACF is close to theoretical).
    """

    def test_sup_window_not_fooled_by_short_lag_dip(self) -> None:
        x = _ar1_plus_periodic(n=20_000, rho=0.5, period=24, amp=0.816, seed=20_260_708)

        # Old first-crossing rule, computed inline (the primitive no longer
        # offers it): the first lag whose |ACF| < 0.1 — a short block.
        acf = np.array([_acf_at_lag(x, k) for k in range(1, 31)])
        first_crossing = int(np.flatnonzero(np.abs(acf) < 0.1)[0]) + 1
        assert first_crossing <= 8

        # New sup-window rule: a block spanning the periodicity, not the dip.
        block = autocorrelation_block_length(x, max_lag_seconds=30)
        assert block >= 20
        assert block < 30  # a genuine long block exists below the cap here
        assert block > first_crossing + 10  # the two rules diverge sharply

        # The divergence is caused by the ACF re-rising above threshold at the
        # period — exactly the lag first-crossing is blind to.
        assert abs(_acf_at_lag(x, 24)) >= 0.1

    def test_diurnal_rerise_at_cap_drives_to_cap(self) -> None:
        # When the re-rise sits at the cap (period == cap), the sup-window rule
        # drives the block length to the cap — the honest "descriptive-only"
        # outcome for a genuinely diurnal series (§10 contingency, checked at
        # the runner level in test_block_length.py via the `passed` flag).
        x = _ar1_plus_periodic(n=20_000, rho=0.5, period=24, amp=0.816, seed=20_260_708)
        assert autocorrelation_block_length(x, max_lag_seconds=24) == 24


class TestResolutionRule:
    """The one-tenth replicate-resolution rule (amendment 2026-09-25, eighth entry).

    The oracle is the rule's own inequality, evaluated directly at n and n − 1, not the closed
    form the implementation uses: the returned n is the smallest meeting it.
    """

    @pytest.mark.parametrize(
        ("cut", "expected"), [(0.05, 1_900), (0.80, 400), (0.10, 900), (0.01, 9_900), (0.5, 100)]
    )
    def test_the_floor_is_the_smallest_n_meeting_the_rule(self, cut: float, expected: int) -> None:
        from gcpsig.controls.calibration_utils import replicates_for_cut

        n = replicates_for_cut(cut)
        assert n == expected
        allowed = min(cut, 1 - cut) / 10

        def se(k: int) -> float:
            return math.sqrt(cut * (1 - cut) / k)

        assert se(n) <= allowed * (1 + 1e-12)
        assert se(n - 1) > allowed

    @pytest.mark.parametrize("cut", [0.0, 1.0, -0.1, 1.5, float("nan")])
    def test_a_cut_outside_the_open_unit_interval_is_refused(self, cut: float) -> None:
        from gcpsig.controls.calibration_utils import replicates_for_cut

        with pytest.raises(ValueError):
            replicates_for_cut(cut)

    def test_the_step_allowance_covers_two_standard_errors_of_a_step(self) -> None:
        from gcpsig.controls.calibration_utils import replicates_for_step_allowance

        n = replicates_for_step_allowance(0.05)
        assert n == 800

        def two_se_of_a_step(k: int) -> float:  # two independent rates at p = 1/2
            return 2 * math.sqrt(2 * 0.25 / k)

        assert two_se_of_a_step(n) <= 0.05 * (1 + 1e-12)
        assert two_se_of_a_step(n - 1) > 0.05
        with pytest.raises(ValueError):
            replicates_for_step_allowance(0.0)

    def test_the_median_rule_reads_the_recorded_threshold_as_4_6_percent(self) -> None:
        """The 2026-08-24 §9.2 threshold: median 2.5866e-4, IQR [1.755e-4, 3.566e-4], n = 200."""
        from gcpsig.controls.calibration_utils import median_relative_se

        sigma = (3.566e-4 - 1.755e-4) / 1.349
        expected = math.sqrt(math.pi / 2) * sigma / math.sqrt(200) / 2.5866e-4
        assert median_relative_se(2.5866e-4, 1.755e-4, 3.566e-4, 200) == pytest.approx(expected)
        assert 0.045 < expected < 0.047
        for bad in (
            (0.0, 1.0, 2.0, 10),
            (-1.0, 1.0, 2.0, 10),
            (1.0, 2.0, 1.0, 10),
            (1.0, 1.0, 2.0, 0),
            (float("nan"), 1.0, 2.0, 10),
        ):
            assert median_relative_se(*bad) == math.inf, bad
