"""Tests for ``gcpsig.controls.calibration_utils``."""

from __future__ import annotations

import math

import numpy as np
import pytest

from gcpsig.controls.calibration_utils import (
    MONOTONE_TOLERANCE,
    PowerCurveResult,
    ks_uniformity_test,
    lattice_counts,
    median_relative_se,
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
        # Uniform p-values: the flag flips with alpha alone, at its two extremes
        rng = np.random.default_rng(0)
        p_values = rng.uniform(0.0, 1.0, size=200)
        loose = ks_uniformity_test(p_values, alpha=1e-9)
        strict = ks_uniformity_test(p_values, alpha=1.0)
        assert loose.passed  # lower bar → almost always passes
        assert not strict.passed  # alpha=1 → can never exceed

    @pytest.mark.parametrize("alpha", [0.0, -0.01, math.nan, 1.5])
    def test_an_alpha_outside_zero_one_is_refused_through_the_composed_rule(
        self, alpha: float
    ) -> None:
        """At α ≤ 0 every vector passed, and the composed §6.8.1/§6.8.2 rule passed with it.

        ``uniformity.null_stream_rule`` is the one composer of that rule, which the era check also
        calls; the uniformity runner refused α outside (0, 1) and the era check did not (the
        ``controls/`` round, chunk 1, lens 3, I4).
        """
        from gcpsig.controls.runners.uniformity import null_stream_rule

        broken = np.full(200, 0.5)
        with pytest.raises(ValueError):
            null_stream_rule(broken, alpha=alpha)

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
        """A dip of exactly ``tolerance`` is forgiven.

        At n = 400 the at-bound pair sits on the lattice and is decided on counts; the just-past
        pair is off it and takes the floating-point form, whose own bound
        ``test_a_step_down_of_exactly_the_tolerance_is_monotone`` pins (lens 7's cut list).

        The existing case uses a "huge dip" and a generous tolerance, so the rule
        holds under any perturbation of the comparison. §6.8.3's acceptance rule turns
        on this exact bound, and the default 0.05 covers two standard errors of a step
        at n ≥ 800 — which only means anything if the bound is where it says it is.
        *(This said "two standard errors at n = 400" until 2026-10-30: the controls/
        round, chunk 1, lens 1, K5.)*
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
        # A synthetic acceptance shape: δ ∈ {0.01, 0.05, 0.1, 0.3, 0.5}, monotone, power(0.5)
        # ≥ 0.80. It is not §6.8.3's rule, which reads generator (ii)'s set-level power at ρ_w
        # from the event-set engine; ``power_curve`` has no production caller (lens 1, K5). This
        # said "Mimic §6.8.3" until 2026-11-05 (lens 8, L4).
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
        # A negative allowance is refused by the tolerance's own check, whose drop survived the
        # chunk-4 campaign (cr4b); only -0.05 witnesses it: the check runs first and refuses nan
        # and inf too, but without it ``Fraction`` would refuse them as well (chunk 6, round 8,
        # LB8; the order corrected 2026-10-30, lens 2).
        for bad in (-0.05, float("nan"), float("inf")):
            with pytest.raises(ValueError):
                replicates_for_step_allowance(bad)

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
        # A lower quartile at or below 0 is read, not refused: an unbiased MMD² median can have
        # one, and the gate reads this rule (the controls/ round, chunk 1, lens 2, C3).
        for quartile in (0.0, -1.0):
            assert math.isfinite(median_relative_se(1.0, quartile, 2.0, 10))
        # A median outside its own quartiles was read, and a non-finite n from a caller typed
        # wrongly, n = ∞ as a perfect 0.0 (lens 3, past its cap).
        assert median_relative_se(10.0, 0.5, 1.5, 200) == math.inf
        for n in (math.inf, math.nan):
            assert median_relative_se(1.0, 0.5, 1.5, n) == math.inf, n  # type: ignore[arg-type]

    def test_the_median_rule_estimates_the_medians_true_spread(self) -> None:
        """An independent oracle: the Monte Carlo spread of the sample median (review, chunk 4, F2).

        The test above recomputes the rule's own expression, so a shared misreading of the form
        would pass it. Here the truth is the standard deviation of the median over 4,000 normal
        samples of n = 200, where the asymptotic form is unbiased (``docs/phase6_diagnostics.md``
        2026-09-30: est/true 0.993–0.996). Dropping √(π/2) reads 0.80 of the truth, and a
        standard-deviation reading of the IQR (no 1.349) reads 1.35 of it.
        """
        from gcpsig.controls.calibration_utils import median_relative_se

        rng = np.random.default_rng(20260930)
        samples = rng.normal(1.0, 0.25, size=(4000, 200))
        medians = np.median(samples, axis=1)
        true = float(medians.std(ddof=1) / 1.0)
        q1, q3 = np.percentile(samples, [25, 75], axis=1)
        estimates = [
            median_relative_se(m, a, b, 200) for m, a, b in zip(medians, q1, q3, strict=True)
        ]
        assert float(np.mean(estimates)) / true == pytest.approx(1.0, abs=0.05)


class TestBoundaries:
    """Each rule's edge, read on the side it states."""

    def test_an_alpha_above_one_is_refused(self) -> None:
        with pytest.raises(ValueError):
            ks_uniformity_test(np.linspace(0.01, 0.99, 50), alpha=1.05)
        assert ks_uniformity_test(np.linspace(0.01, 0.99, 50), alpha=1.0).alpha == 1.0

    def test_no_replicates_give_no_counts(self) -> None:
        assert lattice_counts([0.0], 0) is None

    @pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
    def test_a_non_finite_power_is_refused_where_counts_are_read(self, bad: float) -> None:
        """Oracle: no count is NaN or infinite. One type at every entry point: ``round`` gave
        ``OverflowError`` for infinity, and ``None`` would send the tie band to its float form,
        where NaN reads as not tied (lens 8, L3). The monotone rule reads it as not monotone."""
        from gcpsig.controls.runners import power_sweep as ps

        with pytest.raises(ValueError):
            lattice_counts([0.5, bad], 400)
        with pytest.raises(ValueError):
            ps._independent_tied(0.5, bad, 400)
        with pytest.raises(ValueError):
            ps._harness_informative([0.5, bad], 0.05, 400)
        assert not monotone_within([0.5, bad], n=400)

    def test_a_step_down_of_exactly_the_tolerance_is_monotone(self) -> None:
        """Oracle: "no step down exceeds the tolerance". Off the lattice, binary-exact values."""
        assert monotone_within([0.75, 0.5], tolerance=0.25)
        assert not monotone_within([0.75, 0.4375], tolerance=0.25)

    def test_one_replicate_has_a_finite_se(self) -> None:
        """Oracle: the stated bound, n ≥ 1."""
        assert math.isfinite(median_relative_se(1.0, 0.5, 1.5, 1))

    def test_a_zero_median_has_no_relative_se(self) -> None:
        assert median_relative_se(0.0, -1.0, 1.0, 50) == math.inf
