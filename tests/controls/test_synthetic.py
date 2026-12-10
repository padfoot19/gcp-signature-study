"""Tests for ``gcpsig.controls.synthetic``.

Distributional checks rely on the law of large numbers; sample sizes
are picked so the tolerances are met with very high probability under
a fixed seed (no flakiness).
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pyarrow.parquet as pq
import pytest
from scipy import stats

from gcpsig.acquisition._gcp_format import (
    OUT_OF_BOUND_HIGH,
    OUT_OF_BOUND_LOW,
    SECONDS_PER_DAY,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.acquisition.clean import PARQUET_SCHEMA
from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.power_sweep import (
    BURST_SECONDS,
    FLUCTUATION_PHI,
    FLUCTUATION_SIGMA,
    TEST_3_LAG_1,
    _generate_window_trial_sums,
)
from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    BurstInterEggCorrelationGenerator,
    FluctuatingInterEggCorrelationGenerator,
    InterEggCorrelationGenerator,
    MarginalBiasGenerator,
    MeanShiftGenerator,
    PseudoArchiveEmitter,
    SecondOverlay,
    SharedCoinInterEggGenerator,
    SharedVolatilityGenerator,
    SignBalancedInterEggGenerator,
    TemporalCorrelationGenerator,
    VarianceInflationGenerator,
    _balanced_sign_vector,
    _build_synthetic_day_table,
)


def _lag1_autocorr(x: np.ndarray) -> float:
    """Sample lag-1 autocorrelation along axis 0, averaged across columns."""
    centred = x - x.mean(axis=0, keepdims=True)
    num = (centred[:-1] * centred[1:]).sum(axis=0)
    den = (centred * centred).sum(axis=0)
    return float(np.mean(num / den))


# ---------------------------------------------------------------------------
# BinomialNullGenerator
# ---------------------------------------------------------------------------


class TestBinomialNullGenerator:
    def test_shape_and_dtype(self) -> None:
        x = BinomialNullGenerator().generate(500, 4, seed=1)
        assert x.shape == (500, 4)
        assert x.dtype == np.float32

    def test_marginal_moments_match_binomial_200_half(self) -> None:
        x = BinomialNullGenerator().generate(200_000, 1, seed=42).astype(np.float64)
        # CLT: mean ~ N(100, 50/n), so 6σ tolerance is ~6·sqrt(50/200000) = 0.095
        assert abs(x.mean() - TRIAL_THEORETICAL_MEAN) < 0.1
        assert abs(x.var() - TRIAL_THEORETICAL_VARIANCE) < 1.0

    def test_no_temporal_or_cross_egg_correlation(self) -> None:
        x = BinomialNullGenerator().generate(20_000, 5, seed=42).astype(np.float64)
        # Lag-1 autocorr of N=20000 iid samples is ~ N(0, 1/20000), so |r| < 0.04 is 5σ.
        assert abs(_lag1_autocorr(x)) < 0.04
        # Cross-egg correlation: |r| < 0.04 between any two columns
        for i in range(5):
            for j in range(i + 1, 5):
                r = np.corrcoef(x[:, i], x[:, j])[0, 1]
                assert abs(r) < 0.04, f"egg pair ({i},{j}) corr {r:.4f}"

    def test_reproducibility_same_seed_identical(self) -> None:
        a = BinomialNullGenerator().generate(100, 3, seed=7)
        b = BinomialNullGenerator().generate(100, 3, seed=7)
        np.testing.assert_array_equal(a, b)

    def test_different_seed_different_output(self) -> None:
        a = BinomialNullGenerator().generate(100, 3, seed=7)
        b = BinomialNullGenerator().generate(100, 3, seed=8)
        assert not np.array_equal(a, b)

    def test_default_seed_is_rng_seed(self) -> None:
        a = BinomialNullGenerator().generate(50, 2)
        b = BinomialNullGenerator().generate(50, 2, seed=RNG_SEED)
        np.testing.assert_array_equal(a, b)

    def test_invalid_shape_raises(self) -> None:
        gen = BinomialNullGenerator()
        with pytest.raises(ValueError, match="n_seconds"):
            gen.generate(0, 2)
        with pytest.raises(ValueError, match="n_eggs"):
            gen.generate(2, 0)


# ---------------------------------------------------------------------------
# MeanShiftGenerator
# ---------------------------------------------------------------------------


class TestMeanShiftGenerator:
    def test_zero_shift_matches_null(self) -> None:
        a = MeanShiftGenerator(delta_sigma=0.0).generate(500, 3, seed=99)
        b = BinomialNullGenerator().generate(500, 3, seed=99)
        # Same p=0.5 → same Binomial draws under same seed.
        np.testing.assert_array_equal(a, b)

    def test_marginal_mean_shifted_by_delta_sigma(self) -> None:
        delta = 0.5
        x = MeanShiftGenerator(delta_sigma=delta).generate(200_000, 1, seed=42).astype(np.float64)
        expected_mean = TRIAL_THEORETICAL_MEAN + delta * math.sqrt(TRIAL_THEORETICAL_VARIANCE)
        # SE on the mean ~ sqrt(50/200000) ≈ 0.0158; 6σ tolerance ≈ 0.095.
        assert abs(x.mean() - expected_mean) < 0.1

    def test_documented_conversion_for_delta_0_1(self) -> None:
        # δ=0.1 σ corresponds to p_offset = 0.1·√50/200 ≈ 0.003536
        delta = 0.1
        x = MeanShiftGenerator(delta_sigma=delta).generate(500_000, 1, seed=2).astype(np.float64)
        expected_p = 0.5 + delta * math.sqrt(50.0) / 200.0
        # Empirical p = mean / 200; SE ≈ sqrt(p(1-p)/(200·n)) = 5.0e-5 at n = 500,000. The shift is
        # 3.5e-3, 71 SE, and 1e-3 let a 25 % error in the conversion pass (lens 7, V8); 2.5e-4 is
        # 5 SE.
        assert abs(x.mean() / 200.0 - expected_p) < 2.5e-4

    def test_negative_shift_supported(self) -> None:
        x = MeanShiftGenerator(delta_sigma=-0.3).generate(200_000, 1, seed=42).astype(np.float64)
        expected_mean = TRIAL_THEORETICAL_MEAN - 0.3 * math.sqrt(TRIAL_THEORETICAL_VARIANCE)
        assert abs(x.mean() - expected_mean) < 0.1

    def test_out_of_range_delta_rejected(self) -> None:
        with pytest.raises(ValueError, match="out-of-range"):
            MeanShiftGenerator(delta_sigma=100.0)

    def test_the_rate_bound_sits_exactly_where_p_leaves_zero_one(self) -> None:
        """``delta_sigma = 100`` proves the guard fires but not where it is.

        The guard is ``-0.5 <= p_offset <= 0.5``, i.e. ``p = 0.5 + p_offset`` must stay
        in ``[0, 1]``; a bound loosened to ``-0.55`` still rejects 100. The error
        message states the implied limit ``|delta_sigma| <= 0.5·200/√50``, so that limit
        is the independent oracle: at it, ``p`` is exactly 0 or 1 and the draw is
        degenerate but well defined; one ulp past it, the offset leaves ``[-0.5, 0.5]`` and is
        refused on both sides, though on the ``+`` side ``0.5 + offset`` still rounds to 1.0
        (lens 8, L6).
        """
        limit = 0.5 * 200.0 / math.sqrt(50.0)
        for sign in (+1.0, -1.0):
            edge = sign * limit
            assert abs(edge * math.sqrt(50.0) / 200.0) == 0.5, "the edge must land on the bound"
            assert MeanShiftGenerator(delta_sigma=edge).delta_sigma == edge
            beyond = math.nextafter(edge, sign * math.inf)
            # Checked on the offset, not on ``0.5 + offset``: the sum rounds the last
            # ulp away and would report a fixture sitting on the bound as inside it.
            assert abs(beyond * math.sqrt(50.0) / 200.0) > 0.5, "fixture must clear the bound"
            with pytest.raises(ValueError, match="out-of-range"):
                MeanShiftGenerator(delta_sigma=beyond)

    def test_reproducibility(self) -> None:
        a = MeanShiftGenerator(delta_sigma=0.2).generate(80, 2, seed=11)
        b = MeanShiftGenerator(delta_sigma=0.2).generate(80, 2, seed=11)
        np.testing.assert_array_equal(a, b)


# ---------------------------------------------------------------------------
# MarginalBiasGenerator
# ---------------------------------------------------------------------------


class TestMarginalBiasGenerator:
    def test_marginal_mean_shifted_by_p_offset(self) -> None:
        offset = 0.05
        x = MarginalBiasGenerator(p_offset=offset).generate(100_000, 1, seed=42).astype(np.float64)
        expected_mean = 200.0 * (0.5 + offset)  # = 110
        # SE on mean ≈ sqrt(200·p(1-p)/n) ≈ 0.022; 6σ ≈ 0.13.
        assert abs(x.mean() - expected_mean) < 0.15

    def test_no_temporal_correlation(self) -> None:
        x = MarginalBiasGenerator(p_offset=0.05).generate(20_000, 1, seed=42).astype(np.float64)
        assert abs(_lag1_autocorr(x)) < 0.04

    def test_equivalence_to_meanshift_under_conversion(self) -> None:
        # Δp = δ·√50/200 should make the two generators produce identical samples
        # under the same seed (same Bernoulli rate).
        delta = 0.3
        offset = delta * math.sqrt(50.0) / 200.0
        a = MeanShiftGenerator(delta_sigma=delta).generate(500, 3, seed=5)
        b = MarginalBiasGenerator(p_offset=offset).generate(500, 3, seed=5)
        np.testing.assert_array_equal(a, b)

    def test_out_of_range_offset_rejected(self) -> None:
        with pytest.raises(ValueError, match=r"\[-0\.5, 0\.5\]"):
            MarginalBiasGenerator(p_offset=0.6)
        with pytest.raises(ValueError, match=r"\[-0\.5, 0\.5\]"):
            MarginalBiasGenerator(p_offset=-0.6)

    def test_the_offset_bound_sits_at_exactly_plus_minus_one_half(self) -> None:
        """Locate ±0.5, rather than merely rejecting something well past it.

        ``±0.6`` is rejected by any bound between 0.5 and 0.6, so the case above
        does not pin where the interval ends. The value is not arbitrary: the
        Bernoulli rate is ``0.5 + p_offset``, so ±0.5 is exactly where the rate
        leaves ``[0, 1]``. Past it ``rng.binomial`` raises its own error, and a
        control substrate that fails inside numpy instead of at construction gives
        a much worse diagnostic.
        """
        with pytest.raises(ValueError, match=r"\[-0\.5, 0\.5\]"):
            MarginalBiasGenerator(p_offset=0.51)
        with pytest.raises(ValueError, match=r"\[-0\.5, 0\.5\]"):
            MarginalBiasGenerator(p_offset=-0.51)
        # The endpoints themselves are legal: rate 1.0 and rate 0.0 are degenerate
        # but well-defined, and the guard is inclusive.
        assert (MarginalBiasGenerator(p_offset=0.5).generate(4, 2, seed=1) == 200.0).all()
        assert (MarginalBiasGenerator(p_offset=-0.5).generate(4, 2, seed=1) == 0.0).all()


# ---------------------------------------------------------------------------
# TemporalCorrelationGenerator
# ---------------------------------------------------------------------------


class TestTemporalCorrelationGenerator:
    @pytest.mark.parametrize("rho", [0.0, 0.3, 0.5, 0.7, 0.9, -0.4])
    def test_marginal_moments_and_lag1_recovered(self, rho: float) -> None:
        x = TemporalCorrelationGenerator(rho=rho).generate(50_000, 1, seed=42).astype(np.float64)
        # Marginal mean and variance match Binomial(200, 0.5)'s first two moments.
        assert abs(x.mean() - TRIAL_THEORETICAL_MEAN) < 0.5
        assert abs(x.var() - TRIAL_THEORETICAL_VARIANCE) < 2.0
        # Lag-1 autocorrelation recovered within 0.02 (≈4σ for n=50000, ρ ≤ 0.9).
        assert abs(_lag1_autocorr(x) - rho) < 0.02

    def test_lag_k_decay_geometric(self) -> None:
        rho = 0.5
        x = (
            TemporalCorrelationGenerator(rho=rho)
            .generate(50_000, 1, seed=42)
            .astype(np.float64)
            .ravel()
        )
        # ACF(k) = ρᵏ for AR(1); check k=2 and k=3.
        centred = x - x.mean()
        var0 = float((centred * centred).mean())
        for k, expected in [(2, rho**2), (3, rho**3)]:
            num = float((centred[:-k] * centred[k:]).mean())
            r = num / var0
            assert abs(r - expected) < 0.03, f"lag {k}: r={r:.4f}, expected {expected:.4f}"

    def test_eggs_independent(self) -> None:
        x = TemporalCorrelationGenerator(rho=0.5).generate(20_000, 4, seed=42).astype(np.float64)
        for i in range(4):
            for j in range(i + 1, 4):
                r = np.corrcoef(x[:, i], x[:, j])[0, 1]
                assert abs(r) < 0.05, f"egg pair ({i},{j}) corr {r:.4f}"

    @pytest.mark.parametrize("rho", [0.0, 0.5, 0.9])
    def test_the_initial_value_is_drawn_from_the_stationary_marginal(self, rho: float) -> None:
        """``Y₀ ~ N(0, 50)``, so the variance is already 50 at ``t = 0``.

        The AR(1) is stationary only if the initial draw uses the stationary
        *standard deviation* ``√50``; passing the variance instead gives ``Y₀`` a
        variance of 2500 and the substrate is no longer the null-marginal process
        §6.8.4 case (ii) requires. Every other test here averages over 20,000-50,000
        seconds, where one bad row moves the pooled variance by ~0.05 against a
        tolerance of 2.0 — structurally invisible.

        Reading it needs replication *across* realisations rather than along time,
        so this samples 40,000 independent eggs and compares row 0 with rows 1-2.
        Monte-Carlo SE on each row variance is ``50·√(2/40000) ≈ 0.35``.
        """
        x = TemporalCorrelationGenerator(rho=rho).generate(3, 40_000, seed=11).astype(np.float64)
        for t in range(3):
            row_var = float(x[t].var())
            assert abs(row_var - TRIAL_THEORETICAL_VARIANCE) < 2.0, (
                f"row {t} variance {row_var:.2f} is not the stationary {TRIAL_THEORETICAL_VARIANCE}"
            )
            assert abs(float(x[t].mean()) - TRIAL_THEORETICAL_MEAN) < 0.5

    def test_rho_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="rho"):
            TemporalCorrelationGenerator(rho=1.0)
        with pytest.raises(ValueError, match="rho"):
            TemporalCorrelationGenerator(rho=-1.0)

    def test_reproducibility(self) -> None:
        a = TemporalCorrelationGenerator(rho=0.4).generate(100, 2, seed=13)
        b = TemporalCorrelationGenerator(rho=0.4).generate(100, 2, seed=13)
        np.testing.assert_array_equal(a, b)

    @pytest.mark.parametrize("n_seconds", [1, 2, 3])
    def test_the_series_is_a_prefix_of_every_longer_one(self, n_seconds: int) -> None:
        """The ``n_seconds > 1`` guard skips the recursion; at ``n_seconds = 2`` it is free.

        ``y`` is allocated with ``np.empty``, so the guard is not merely an
        optimisation: every row it skips is returned uninitialised. Only
        ``n_seconds = 1`` may skip it, and no test ran a series shorter than 3, so
        tightening it to ``> 2`` would hand a two-second window whatever happened to
        be in that memory — silently, since the marginal-moment tests all average over
        tens of thousands of seconds.

        The oracle is internal consistency rather than a recorded array: the draws are
        causal in ``t`` and the innovation block is filled row-major from the same
        stream, so a length-n series must equal the first n rows of a longer one at the
        same seed.
        """
        short = TemporalCorrelationGenerator(rho=0.4).generate(n_seconds, 3, seed=13)
        long = TemporalCorrelationGenerator(rho=0.4).generate(5, 3, seed=13)
        assert short.shape == (n_seconds, 3)
        np.testing.assert_array_equal(short, long[:n_seconds])


# ---------------------------------------------------------------------------
# Cross-egg / nonlinear injection generators (§6.8 (ii), (iii), (iv))
# ---------------------------------------------------------------------------


def _mean_offdiag_corr(x: np.ndarray) -> float:
    """Mean off-diagonal Pearson correlation across egg columns."""
    c = np.corrcoef(x, rowvar=False)
    n = c.shape[0]
    return float((c.sum() - np.trace(c)) / (n * (n - 1)))


class TestInterEggCorrelationGenerator:
    def test_shape_and_dtype(self) -> None:
        x = InterEggCorrelationGenerator(rho=0.3).generate(500, 4, seed=1)
        assert x.shape == (500, 4)
        assert x.dtype == np.float32

    @pytest.mark.parametrize("rho", [0.0, 0.2, 0.5, 0.8])
    def test_pairwise_correlation_recovered(self, rho: float) -> None:
        x = InterEggCorrelationGenerator(rho=rho).generate(100_000, 6, seed=42).astype(np.float64)
        # Off-diagonal correlations share the common factor, so the mean
        # estimate's SE ~ (1-rho^2)/sqrt(n) <= 0.0032; 0.02 is a wide margin.
        assert abs(_mean_offdiag_corr(x) - rho) < 0.02

    def test_marginal_moments_match_null(self) -> None:
        x = InterEggCorrelationGenerator(rho=0.5).generate(100_000, 6, seed=7).astype(np.float64)
        assert abs(x.mean() - TRIAL_THEORETICAL_MEAN) < 0.1
        # Per-egg variance is 50 regardless of rho (rho + (1-rho) = 1 in z-units).
        assert abs(x.var(axis=0).mean() - TRIAL_THEORETICAL_VARIANCE) < 1.0

    def test_no_temporal_correlation(self) -> None:
        x = InterEggCorrelationGenerator(rho=0.5).generate(20_000, 5, seed=3).astype(np.float64)
        assert abs(_lag1_autocorr(x)) < 0.04

    def test_rho_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="rho"):
            InterEggCorrelationGenerator(rho=1.0)
        with pytest.raises(ValueError, match="rho"):
            InterEggCorrelationGenerator(rho=-0.1)

    def test_reproducibility_and_default_seed(self) -> None:
        a = InterEggCorrelationGenerator(rho=0.4).generate(100, 3, seed=5)
        b = InterEggCorrelationGenerator(rho=0.4).generate(100, 3, seed=5)
        np.testing.assert_array_equal(a, b)
        c = InterEggCorrelationGenerator(rho=0.4).generate(50, 2)
        d = InterEggCorrelationGenerator(rho=0.4).generate(50, 2, seed=RNG_SEED)
        np.testing.assert_array_equal(c, d)
        assert not np.array_equal(
            InterEggCorrelationGenerator(rho=0.4).generate(100, 3, seed=5),
            InterEggCorrelationGenerator(rho=0.4).generate(100, 3, seed=6),
        )


class TestSharedCoinInterEggGenerator:
    """Oracles: the Binomial(200, ½) pmf for the marginal, and ρ for the pairwise correlation."""

    def test_shape_dtype_and_integer_counts_in_range(self) -> None:
        x = SharedCoinInterEggGenerator(rho=0.3).generate(5_000, 4, seed=1)
        assert x.shape == (5_000, 4) and x.dtype == np.float32
        assert np.array_equal(x, np.round(x)) and x.min() >= 0 and x.max() <= 200

    @pytest.mark.parametrize("rho", [0.0, 0.3, 0.8])
    def test_each_egg_is_exactly_binomial(self, rho: float) -> None:
        """Chi-square of one egg's counts against Binomial(200, ½), tails pooled below 5 expected."""
        from scipy.stats import binom, chisquare

        n = 200_000
        x = SharedCoinInterEggGenerator(rho=rho).generate(n, 3, seed=11)[:, 0].astype(np.int64)
        k = np.arange(201)
        expected = binom.pmf(k, 200, 0.5) * n
        observed = np.bincount(x, minlength=201).astype(float)
        keep = expected >= 5
        obs = np.concatenate([observed[keep], [observed[~keep].sum()]])
        exp = np.concatenate([expected[keep], [expected[~keep].sum()]])
        assert chisquare(obs, exp * obs.sum() / exp.sum()).pvalue > 1e-3

    def test_a_broken_shared_coin_at_the_right_mean_fails_the_same_check(self) -> None:
        """The check above has power against a wrong marginal with the null's mean and support.

        The broken draw shares coins in pairs, each pair counted twice: integer counts in 0–200
        with mean 100, and variance 50 + (number of pairs)/2, about 52.5 at a pair rate of 0.05
        (5 % too wide); p ≈ 3e-44 at this n. What the check cannot do is tell a rounded Gaussian
        N(100, 50) from Binomial(200, ½) at this n (p ≈ 0.4, over 20 seeds never below 0.05):
        integer support is pinned by ``test_shape_dtype_and_integer_counts_in_range``. *(This
        test used generator (ii)'s Gaussian draws, floored, and said that "rounded" they fail
        the check; they failed only by the floor's half-unit mean shift, until 2026-10-30: the
        ``controls/`` round, chunk 1, lens 2, C2.)*
        """
        from scipy.stats import binom, chisquare

        n = 200_000
        rng = np.random.default_rng(11)
        pairs = rng.binomial(100, 0.05, size=n)
        x = 2 * rng.binomial(pairs, 0.5) + rng.binomial(200 - 2 * pairs, 0.5)
        assert abs(x.mean() - 100) < 0.05 and x.min() >= 0 and x.max() <= 200
        counts = np.bincount(x.astype(np.int64), minlength=201)
        expected = binom.pmf(np.arange(201), 200, 0.5) * n
        keep = expected >= 5
        obs = np.concatenate([counts[keep], [counts[~keep].sum()]]).astype(float)
        exp = np.concatenate([expected[keep], [expected[~keep].sum()]])
        assert chisquare(obs, exp * obs.sum() / exp.sum()).pvalue < 1e-6

    @pytest.mark.parametrize("rho", [0.0, 0.2, 0.5, 0.8])
    def test_pairwise_correlation_recovered(self, rho: float) -> None:
        x = SharedCoinInterEggGenerator(rho=rho).generate(100_000, 6, seed=42).astype(np.float64)
        assert abs(_mean_offdiag_corr(x) - rho) < 0.02

    def test_no_temporal_correlation(self) -> None:
        x = SharedCoinInterEggGenerator(rho=0.5).generate(20_000, 5, seed=3).astype(np.float64)
        assert abs(_lag1_autocorr(x)) < 0.04

    @pytest.mark.parametrize("rho", [1.0, -0.1])
    def test_rho_out_of_range_rejected(self, rho: float) -> None:
        with pytest.raises(ValueError):
            SharedCoinInterEggGenerator(rho=rho)

    def test_reproducible_by_seed(self) -> None:
        gen = SharedCoinInterEggGenerator(rho=0.4)
        np.testing.assert_array_equal(gen.generate(100, 3, seed=5), gen.generate(100, 3, seed=5))
        np.testing.assert_array_equal(gen.generate(50, 2), gen.generate(50, 2, seed=RNG_SEED))
        assert not np.array_equal(gen.generate(100, 3, seed=5), gen.generate(100, 3, seed=6))


def _z_units(x: np.ndarray) -> np.ndarray:
    """Trial sums → unit-variance z-increments ``(x − 100) / √50``."""
    return (x.astype(np.float64) - TRIAL_THEORETICAL_MEAN) / math.sqrt(TRIAL_THEORETICAL_VARIANCE)


@pytest.mark.parametrize("generator", [InterEggCorrelationGenerator, SharedCoinInterEggGenerator])
def test_generator_ii_carries_no_persistence_of_the_correlation_statistic(
    generator: type[InterEggCorrelationGenerator] | type[SharedCoinInterEggGenerator],
) -> None:
    """Generator (ii)'s seconds are independent, so Bancel's Test 3 statistic is ρ² (F1).

    Bancel 2015's Test 3 is the lag-1 autocorrelation of the pair correlations, ξ_ij(t)ξ_ij(t+1)
    (pp. 12–13), and on the event data it is about 11,600 ξ₀². §6.8.7 now discloses that every
    power figure is measured on injections uniform in time; this pins that premise, for both
    forms of (ii). Oracle: with independent seconds E[ξ_t ξ_{t+1}] = ρ². Its SE counts the
    overlap of adjacent products: Var = (1 + 2ρ²)² − ρ⁴, Cov = ρ² + ρ⁴. A factor persistent at
    lag-1 correlation φ gives ρ²(1 + 2φ²), 22 SEs away at φ = 0.5.
    """
    rho, n = 0.3, 400_000
    z = _z_units(generator(rho=rho).generate(n, 2, seed=RNG_SEED))
    xi = z[:, 0] * z[:, 1]
    se = math.sqrt(((1 + 2 * rho**2) ** 2 - rho**4 + 2 * (rho**2 + rho**4)) / (n - 1))
    assert abs(np.mean(xi[:-1] * xi[1:]) - rho**2) < 4 * se


class TestBalancedSignVector:
    """``Σ sᵢ = 0`` exactly — the property generator (v) exists to have.

    Why this class exists. Generator (v) is the §6.8 Outcome-8
    positive-detection control, and its whole point is that the common factor
    **cancels** in the network aggregate. That cancellation is ``Σ sᵢ = 0`` and
    nothing else. Yet ``_balanced_sign_vector`` had no direct test: the property
    was probed only through the distributional assertions below, whose
    tolerances were wide enough to absorb a broken generator. The audit
    rescaled the positive loadings ×1.1 and ×1.25 — giving Σlᵢ = +0.22 and
    +0.55, so the factor demonstrably no longer cancels — and **all four
    assertions still passed**. See ``docs/test_provenance_audit.md`` §3.6.

    These assertions are exact. A sign vector is integers-and-zero; there is no
    Monte-Carlo noise to hide behind and therefore no tolerance to widen.
    """

    @pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 8, 12, 13, 37, 64])
    def test_sum_is_exactly_zero(self, n: int) -> None:
        assert _balanced_sign_vector(n).sum() == 0.0, (
            f"Σsᵢ ≠ 0 at n={n}: the common factor would not cancel and generator "
            f"(v) would be an amplifying generator (ii), not the Outcome-8 control."
        )

    @pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 8, 12, 13, 37, 64])
    def test_entries_are_plus_one_minus_one_and_at_most_one_zero(self, n: int) -> None:
        signs = _balanced_sign_vector(n)
        assert signs.shape == (n,)
        assert set(np.unique(signs)) <= {-1.0, 0.0, 1.0}
        n_pos = int((signs == 1.0).sum())
        n_neg = int((signs == -1.0).sum())
        n_zero = int((signs == 0.0).sum())
        assert n_pos == n_neg, f"unequal ±1 counts at n={n}: {n_pos} vs {n_neg}"
        # Exactly one zero-loading egg iff the count is odd; that egg is why the
        # odd-N case keeps unit marginal variance rather than 1−ρ.
        assert n_zero == (n % 2), f"expected {n % 2} zero entries at n={n}, got {n_zero}"
        assert n_pos + n_neg + n_zero == n

    def test_the_generator_actually_uses_a_balanced_vector(self) -> None:
        """The property must reach the generator, not merely exist in a helper.

        Recovers the loadings from the realised covariance: for
        ``z = l·common + √(1−l²)·ε`` the cross-covariance of egg *i* with the
        aggregate is dominated by ``lᵢ·Σlⱼ``, so a balanced vector drives the
        summed loading to zero. Asserting on the *aggregate variance identity*
        with a tolerance derived from Monte-Carlo SE (see below) is the
        observable form of ``Σlᵢ = 0``.
        """
        rho, n, n_seconds = 0.4, 10, 200_000
        z = _z_units(SignBalancedInterEggGenerator(rho=rho).generate(n_seconds, n, seed=17))
        # Balanced: aggregate variance per egg is (1−ρ). Any net loading adds
        # (Σlᵢ)²/n on top, so this is a direct read on the cancellation.
        observed = z.sum(axis=1).var() / n
        se = (1.0 - rho) * math.sqrt(2.0 / n_seconds)
        assert abs(observed - (1.0 - rho)) < 6.0 * se, (
            f"aggregate variance {observed:.4f} is more than 6 MC SE ({se:.5f}) from "
            f"the cancelled value {1.0 - rho}; the loadings do not sum to zero."
        )


class TestSignBalancedInterEggGenerator:
    """Generator (v) — the §6.8 Outcome-8 positive-detection control (amendment 2026-06-24)."""

    def test_shape_and_dtype(self) -> None:
        x = SignBalancedInterEggGenerator(rho=0.3).generate(500, 4, seed=1)
        assert x.shape == (500, 4)
        assert x.dtype == np.float32

    @pytest.mark.parametrize("n", [6, 5])  # even, and odd (one zero-loading egg)
    def test_unit_marginal_variance_every_egg(self, n: int) -> None:
        # The per-egg √(1−lᵢ²) idiosyncratic scale keeps EVERY egg at unit
        # variance, including the odd-N zero-loading egg (variance 1, not 1−ρ).
        z = _z_units(SignBalancedInterEggGenerator(rho=0.4).generate(120_000, n, seed=7))
        assert abs(z.mean()) < 0.02
        np.testing.assert_allclose(z.var(axis=0), 1.0, atol=0.04)

    @pytest.mark.parametrize("rho,n", [(0.3, 8), (0.5, 12)])
    def test_sign_balanced_offdiag_and_aggregate_deflation(self, rho: float, n: int) -> None:
        z = _z_units(SignBalancedInterEggGenerator(rho=rho).generate(200_000, n, seed=11))
        corr = np.corrcoef(z, rowvar=False)
        offdiag = corr[~np.eye(n, dtype=bool)]
        # Sign-balanced: both +ρ and −ρ pairs present.
        assert offdiag.max() > 0.8 * rho
        assert offdiag.min() < -0.8 * rho
        # Off-diagonal MEAN is the small negative −ρ/(N−1) (the cancellation).
        assert abs(offdiag.mean() - (-rho / (n - 1))) < 0.02
        # The factor cancels in the network sum → aggregate variance (1−ρ)·null
        # (deflated), NOT amplified as for the all-positive (ii) generator.
        #
        # Tolerance derived, not chosen. At N = 200,000 the Monte-Carlo SE of a
        # variance estimate is (1−ρ)·√(2/N) ≈ 0.0022 (ρ=0.3) / 0.0016 (ρ=0.5),
        # and the balanced generator lands within 0.0008 of the target. The old
        # 0.05 was 23–32 SE wide, and that is exactly how much room it left: the
        # audit rescaled the positive loadings by ×1.25 (Σlᵢ = +1.0, so the
        # common factor no longer cancels) and measured a deviation of 0.0483 —
        # inside 0.05 by 3%, so the assertion passed on a generator whose
        # defining property was broken. 0.01 is ~5 SE, safe against noise, and
        # catches a ×1.1 imbalance (measured deviation 0.027).
        assert abs(z.sum(axis=1).var() / n - (1.0 - rho)) < 0.01

    @pytest.mark.parametrize("rho,n", [(0.3, 8), (0.5, 16)])
    def test_spectral_identity_with_inter_egg(self, rho: float, n: int) -> None:
        # (v) and (ii) share the correlation-matrix spectrum: λ_max = 1 + (N−1)ρ.
        lam_v = np.linalg.eigvalsh(
            np.corrcoef(
                _z_units(SignBalancedInterEggGenerator(rho=rho).generate(200_000, n, seed=3)),
                rowvar=False,
            )
        ).max()
        lam_ii = np.linalg.eigvalsh(
            np.corrcoef(
                _z_units(InterEggCorrelationGenerator(rho=rho).generate(200_000, n, seed=3)),
                rowvar=False,
            )
        ).max()
        predicted = 1.0 + (n - 1) * rho
        # The top eigenvalue's SE is about λ·√(2/n), 0.0098 and 0.027 here; the realised gaps are
        # under 0.006. 10 % of λ was 32 SE, wider than the odd-N spectrum 1 + ρ(N − 2), which sits
        # ρ lower (lens 7, V7). 5 SE catches it.
        tol = 5.0 * predicted * math.sqrt(2.0 / 200_000)
        assert abs(lam_v - predicted) < tol
        assert abs(lam_v - lam_ii) < tol  # the spectral identity

    def test_no_temporal_correlation(self) -> None:
        x = SignBalancedInterEggGenerator(rho=0.5).generate(20_000, 6, seed=3).astype(np.float64)
        assert abs(_lag1_autocorr(x)) < 0.04

    def test_rho_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="rho"):
            SignBalancedInterEggGenerator(rho=1.0)
        with pytest.raises(ValueError, match="rho"):
            SignBalancedInterEggGenerator(rho=-0.1)

    def test_reproducibility_and_default_seed(self) -> None:
        a = SignBalancedInterEggGenerator(rho=0.4).generate(100, 4, seed=5)
        b = SignBalancedInterEggGenerator(rho=0.4).generate(100, 4, seed=5)
        np.testing.assert_array_equal(a, b)
        c = SignBalancedInterEggGenerator(rho=0.4).generate(50, 4)
        d = SignBalancedInterEggGenerator(rho=0.4).generate(50, 4, seed=RNG_SEED)
        np.testing.assert_array_equal(c, d)

    def test_invalid_shape_raises(self) -> None:
        with pytest.raises(ValueError, match="n_seconds"):
            SignBalancedInterEggGenerator(rho=0.3).generate(0, 2)


class TestVarianceInflationGenerator:
    def test_shape_and_dtype(self) -> None:
        x = VarianceInflationGenerator(variance_scale=2.0).generate(500, 4, seed=1)
        assert x.shape == (500, 4)
        assert x.dtype == np.float32

    @pytest.mark.parametrize("scale", [1.0, 2.0, 4.0])
    def test_diagonal_variance_lift_offdiagonal_null(self, scale: float) -> None:
        x = (
            VarianceInflationGenerator(variance_scale=scale)
            .generate(100_000, 6, seed=42)
            .astype(np.float64)
        )
        expected_var = TRIAL_THEORETICAL_VARIANCE * scale
        assert abs(x.var(axis=0).mean() - expected_var) < 0.03 * expected_var
        # The variance lift carries no inter-egg structure.
        assert abs(_mean_offdiag_corr(x)) < 0.02
        assert abs(x.mean() - TRIAL_THEORETICAL_MEAN) < 0.2

    def test_scale_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="variance_scale"):
            VarianceInflationGenerator(variance_scale=0.0)
        with pytest.raises(ValueError, match="variance_scale"):
            VarianceInflationGenerator(variance_scale=-1.0)

    def test_reproducibility_and_default_seed(self) -> None:
        a = VarianceInflationGenerator(variance_scale=3.0).generate(100, 3, seed=5)
        b = VarianceInflationGenerator(variance_scale=3.0).generate(100, 3, seed=5)
        np.testing.assert_array_equal(a, b)
        c = VarianceInflationGenerator(variance_scale=3.0).generate(50, 2)
        d = VarianceInflationGenerator(variance_scale=3.0).generate(50, 2, seed=RNG_SEED)
        np.testing.assert_array_equal(c, d)

    def test_invalid_shape_raises(self) -> None:
        with pytest.raises(ValueError, match="n_eggs"):
            VarianceInflationGenerator(variance_scale=2.0).generate(10, 0)

    def test_an_infinite_scale_is_refused(self) -> None:
        """It was accepted and drew ±inf (the ``controls/`` round, chunk 1, lens 3, I7)."""
        with pytest.raises(ValueError):
            VarianceInflationGenerator(variance_scale=math.inf)


class TestSharedVolatilityGenerator:
    def test_shape_and_dtype(self) -> None:
        x = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(500, 4, seed=1)
        assert x.shape == (500, 4)
        assert x.dtype == np.float32

    def test_an_infinite_omega_is_refused(self) -> None:
        """It was accepted and drew NaN (the ``controls/`` round, chunk 1, lens 3, I7)."""
        with pytest.raises(ValueError):
            SharedVolatilityGenerator(sigma_log_sd=math.inf)

    def test_zero_linear_correlation_positive_squared_correlation(self) -> None:
        omega = 0.6
        x = (
            SharedVolatilityGenerator(sigma_log_sd=omega)
            .generate(200_000, 6, seed=42)
            .astype(np.float64)
        )
        # Linear inter-egg correlation is zero by construction.
        assert abs(_mean_offdiag_corr(x)) < 0.02
        # Squared (variance) correlation is positive and co-moving:
        #   Corr(z_i^2, z_j^2) = (e^{ω²} - 1) / (3 e^{ω²} - 1).
        sq_corr = _mean_offdiag_corr((x - TRIAL_THEORETICAL_MEAN) ** 2)
        expected = (math.exp(omega**2) - 1.0) / (3.0 * math.exp(omega**2) - 1.0)
        assert sq_corr > 0.05
        assert abs(sq_corr - expected) < 0.04

    def test_marginal_moments_match_null(self) -> None:
        x = (
            SharedVolatilityGenerator(sigma_log_sd=0.6)
            .generate(200_000, 6, seed=7)
            .astype(np.float64)
        )
        assert abs(x.mean() - TRIAL_THEORETICAL_MEAN) < 0.2
        assert abs(x.var(axis=0).mean() - TRIAL_THEORETICAL_VARIANCE) < 1.5

    @pytest.mark.parametrize("omega", [0.6, 1.2])
    def test_the_log_normal_centring_holds_the_marginal_variance_at_the_null(
        self, omega: float
    ) -> None:
        """``σ(t)² = exp(η − ω²/2)`` so ``E[σ²] = 1`` — the whole point of generator (iv).

        The §6.8 (iv) substrate must inject *nonlinear* coupling with **null
        marginals**; if the centring is wrong the marginal variance drifts off 50
        and the control stops separating (iv) from (iii), the variance-inflation
        generator, which is exactly the Outcome-1-vs-6 discrimination §6.8 asks
        Phase 5 to demonstrate.

        The existing moment test runs at ``ω = 0.6`` with a ±1.5 tolerance, and a
        10 % slip in either exponent moves the variance by only 1.0 / 0.9 there —
        inside the tolerance. The defect scales as ``exp(κ·ω²)`` while the
        Monte-Carlo SE grows far more slowly, so the second dispersion is what
        separates a mis-centred σ from noise: at ``ω = 1.2`` the same slips give
        54.1 and 46.5 against an SE of ≈ 0.4.
        """
        x = (
            SharedVolatilityGenerator(sigma_log_sd=omega)
            .generate(200_000, 6, seed=7)
            .astype(np.float64)
        )
        observed = float(x.var(axis=0).mean())
        assert abs(observed - TRIAL_THEORETICAL_VARIANCE) < 1.5, (
            f"omega={omega}: marginal variance {observed:.3f} is off the null "
            f"{TRIAL_THEORETICAL_VARIANCE}; E[sigma^2] is not 1"
        )

    def test_zero_dispersion_has_no_coupling(self) -> None:
        x = (
            SharedVolatilityGenerator(sigma_log_sd=0.0)
            .generate(200_000, 6, seed=9)
            .astype(np.float64)
        )
        assert abs(_mean_offdiag_corr(x)) < 0.02
        assert abs(_mean_offdiag_corr((x - TRIAL_THEORETICAL_MEAN) ** 2)) < 0.02

    def test_sigma_log_sd_out_of_range_rejected(self) -> None:
        with pytest.raises(ValueError, match="sigma_log_sd"):
            SharedVolatilityGenerator(sigma_log_sd=-0.1)

    def test_reproducibility_and_default_seed(self) -> None:
        a = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(100, 3, seed=5)
        b = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(100, 3, seed=5)
        np.testing.assert_array_equal(a, b)
        c = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(50, 2)
        d = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(50, 2, seed=RNG_SEED)
        np.testing.assert_array_equal(c, d)

    def test_invalid_shape_raises(self) -> None:
        with pytest.raises(ValueError, match="n_seconds"):
            SharedVolatilityGenerator(sigma_log_sd=0.5).generate(0, 2)

    def test_zero_dispersion_is_exactly_the_independent_null(self) -> None:
        """σ-dispersion 0 must *be* the null, not merely look like it.

        ``test_zero_dispersion_has_no_coupling`` averages correlations over
        200,000 seconds, so it cannot see whether the ``omega > 0.0`` branch was
        taken: drawing ``normal(0, 0)`` produces an all-zero ``eta`` too, and the
        only trace is that it consumes a block of the seeded stream before the
        innovations are drawn. Every coupling statistic is invariant to that
        shift; the realised array is not.

        At ``sigma_log_sd = 0`` the construction reduces to ``σ(t) ≡ 1``, i.e.
        ``X = 100 + √50 · ε`` with ``ε`` the first block of standard normals —
        which is exactly what generator (iii) emits at ``variance_scale = 1``,
        the case its own docstring calls "the independent null". Two generators
        that both document a reduction to the same null, at the same seed, must
        land on the same array; if either quietly burns entropy first, they do
        not.
        """
        shared = SharedVolatilityGenerator(sigma_log_sd=0.0).generate(64, 4, seed=99)
        inflation = VarianceInflationGenerator(variance_scale=1.0).generate(64, 4, seed=99)
        np.testing.assert_array_equal(shared, inflation)
        # Not vacuous: a non-zero dispersion does move off the null.
        dispersed = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(64, 4, seed=99)
        assert not np.array_equal(dispersed, inflation)

    def test_common_random_numbers_hold_across_omega(self) -> None:
        """The other half of the same design, and the two constrain each other.

        A sweep over ``omega`` at a fixed seed wants **common random numbers**: two arms
        that differ only in ``omega`` must differ only by the volatility effect, not by a
        re-randomisation. ``omega = 0`` and ``omega = 1e-12`` are mathematically
        indistinguishable — ``sigma`` is 1 to ~12 decimals — so their realised arrays must
        agree to float noise.

        This was **not** true, and the test above is why it was easy to miss. Guarding the
        ``eta`` draw with ``if omega > 0.0`` bought the null-alignment that test pins,
        because ``rng.normal(scale=0.0)`` returns zeros but still advances the stream. It
        cost this: measured 27.4 trial-sum units between the two arms above. Deleting the
        guard — the fix the 2026-08-25 review proposed — restores this property and breaks
        the one above; only drawing the innovations first satisfies both. Neither test alone
        pins the construction, which is the point of having both
        (``docs/phase6_diagnostics.md`` 2026-08-25).
        """
        a = SharedVolatilityGenerator(sigma_log_sd=0.0).generate(64, 4, seed=42)
        b = SharedVolatilityGenerator(sigma_log_sd=1e-12).generate(64, 4, seed=42)
        assert np.abs(a.astype(np.float64) - b.astype(np.float64)).max() < 1e-6, (
            "omega = 0 and omega = 1e-12 produced different samples — the eta draw is "
            "consuming stream entropy before the innovations again"
        )

    def test_a_real_omega_still_changes_the_sample(self) -> None:
        """Guard the guard: a generator ignoring ``omega`` entirely would pass the above."""
        a = SharedVolatilityGenerator(sigma_log_sd=0.0).generate(64, 4, seed=42)
        c = SharedVolatilityGenerator(sigma_log_sd=0.5).generate(64, 4, seed=42)
        assert np.abs(a.astype(np.float64) - c.astype(np.float64)).max() > 1.0


# ---------------------------------------------------------------------------
# PseudoArchiveEmitter
# ---------------------------------------------------------------------------


class TestPseudoArchiveEmitter:
    def test_construction_validates_egg_ids(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="positive"):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(0, 1))
        with pytest.raises(ValueError, match="unique"):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 1, 2))
        with pytest.raises(ValueError, match="ascending"):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(2, 1, 3))
        with pytest.raises(ValueError, match="at least one egg"):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=())

    def test_emit_one_day_schema_byte_compatible(self, tmp_path: Path) -> None:
        """Schema-conformance: synthetic parquet matches PARQUET_SCHEMA exactly."""
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 28, 100))
        report = emitter.emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 1),
            generator=BinomialNullGenerator(),
            seed=123,
        )
        assert len(report.years) == 1
        year = report.years[0]
        assert year.year == 2001
        assert year.parquet_path.exists()
        assert year.metadata_path.exists()

        schema = pq.read_schema(year.parquet_path)
        assert schema.equals(PARQUET_SCHEMA, check_metadata=False)

    def test_emit_one_day_row_count_and_sort_order(self, tmp_path: Path) -> None:
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2, 3))
        report = emitter.emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 1),
            generator=BinomialNullGenerator(),
            seed=42,
        )
        df = pq.read_table(report.years[0].parquet_path).to_pandas()
        # 86400 seconds × 3 eggs = 259200 rows
        assert len(df) == SECONDS_PER_DAY * 3
        # Sorted on (timestamp, egg_id)
        assert df.equals(df.sort_values(["timestamp", "egg_id"]).reset_index(drop=True))
        # No nulls, no rotten
        assert not df["trial_sum"].isna().any()
        assert not df["rotten"].any()
        # All trial sums are integer-valued and within [0, 200]
        sums = df["trial_sum"].to_numpy()
        assert (sums >= 0).all() and (sums <= 200).all()
        np.testing.assert_array_equal(sums, np.round(sums))

    def test_the_sidecar_counts_the_unsynchronised_eggs_trials(self, tmp_path: Path) -> None:
        """Egg 100 is among the seven `errors.html` names, and egg 1 is not: one day of one egg."""
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 100))
        report = emitter.emit(date(2001, 6, 1), date(2001, 6, 1), BinomialNullGenerator(), seed=1)
        meta = json.loads(report.years[0].metadata_path.read_text())
        assert meta["unsynchronised_egg_seconds"] == SECONDS_PER_DAY

    def test_an_offline_second_is_not_counted(self, tmp_path: Path) -> None:
        """The record omits an offline cell, so the count cannot include it."""
        offline = np.zeros((SECONDS_PER_DAY, 2), dtype=bool)
        offline[:10, 1] = True
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 100), offline=offline)
        report = emitter.emit(date(2001, 6, 1), date(2001, 6, 1), BinomialNullGenerator(), seed=1)
        meta = json.loads(report.years[0].metadata_path.read_text())
        assert meta["unsynchronised_egg_seconds"] == SECONDS_PER_DAY - 10

    def test_metadata_sidecar_keys_match_clean_module(self, tmp_path: Path) -> None:
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2))
        report = emitter.emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 1),
            generator=BinomialNullGenerator(),
            seed=42,
        )
        meta = json.loads(report.years[0].metadata_path.read_text())
        # DERIVED from clean.YearSummary, not restated. This was a hardcoded literal
        # under the comment "Must match the keys in clean.YearSummary.to_metadata_dict"
        # until 2026-09-08 — so the claim was made in prose and enforced nowhere, and
        # adding a key to the real cleaner diverged the two sidecars with this green.
        from gcpsig.acquisition.clean import YearSummary

        reference = YearSummary(
            year=0,
            days_processed=0,
            days_removed=0,
            days_short=0,
            total_seconds=0,
            total_egg_seconds=0,
            null_trials=0,
            out_of_bound_trials=0,
            out_of_bound_retained_trials=0,
            rotten_egg_seconds=0,
            out_of_support=(),
            leap_seconds_dropped=0,
            rotten_egg_spec=None,
            bad_days_spec=None,
            unsynchronised_egg_seconds=0,
            active_eggs=(),
            parquet_path=Path("x"),
            metadata_path=Path("x"),
        )
        assert set(meta.keys()) == set(reference.to_metadata_dict())
        assert meta["year"] == 2001
        assert meta["days_processed"] == 1
        assert meta["days_removed"] == 0
        assert meta["null_trials"] == 0
        assert meta["rotten_egg_seconds"] == 0
        assert meta["active_eggs"] == [1, 2]
        assert meta["total_seconds"] == SECONDS_PER_DAY
        assert meta["total_egg_seconds"] == SECONDS_PER_DAY * 2

    def test_out_of_bound_flag_uses_clean_thresholds(self, tmp_path: Path) -> None:
        # Simple stub generator that emits 0, 55, 56, 144, 145, 200, ...
        # cycled across the day to exercise the threshold.
        boundary_values = np.array([0, 55, 56, 144, 145, 200], dtype=np.float32)

        class _BoundaryGenerator:
            def generate(self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED) -> np.ndarray:
                col = np.tile(boundary_values, n_seconds // 6 + 1)[:n_seconds]
                return np.broadcast_to(col[:, None], (n_seconds, n_eggs)).astype(
                    np.float32, copy=True
                )

        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1,))
        report = emitter.emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 1),
            generator=_BoundaryGenerator(),
            seed=42,
        )
        df = pq.read_table(report.years[0].parquet_path).to_pandas()
        sums = df["trial_sum"].to_numpy()
        oob = df["out_of_bound"].to_numpy()
        # Expected: oob iff value <=55 or >=145
        expected_oob = (sums <= OUT_OF_BOUND_LOW) | (sums >= OUT_OF_BOUND_HIGH)
        np.testing.assert_array_equal(oob, expected_oob)
        # Counter in metadata matches
        meta = json.loads(report.years[0].metadata_path.read_text())
        assert meta["out_of_bound_trials"] == int(expected_oob.sum())
        # §4.1's second count: the emitter removes no trial by an error list, so it retains them all.
        assert meta["out_of_bound_retained_trials"] == int(expected_oob.sum())

    def test_emit_multi_year_one_parquet_per_year(self, tmp_path: Path) -> None:
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2))
        report = emitter.emit(
            start_date=date(2001, 12, 30),
            end_date=date(2002, 1, 2),
            generator=BinomialNullGenerator(),
            seed=42,
        )
        years = sorted(y.year for y in report.years)
        assert years == [2001, 2002]
        assert (tmp_path / "2001.parquet").exists()
        assert (tmp_path / "2002.parquet").exists()
        assert (tmp_path / "2001.metadata.json").exists()
        assert (tmp_path / "2002.metadata.json").exists()
        # 2001 has 2 days (Dec 30, 31); 2002 has 2 days (Jan 1, 2)
        meta_2001 = json.loads((tmp_path / "2001.metadata.json").read_text())
        meta_2002 = json.loads((tmp_path / "2002.metadata.json").read_text())
        assert meta_2001["days_processed"] == 2
        assert meta_2002["days_processed"] == 2

    def test_reproducibility_same_seed_byte_identical(self, tmp_path: Path) -> None:
        out_a = tmp_path / "a"
        out_b = tmp_path / "b"
        for out in (out_a, out_b):
            PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2)).emit(
                start_date=date(2001, 6, 1),
                end_date=date(2001, 6, 2),
                generator=BinomialNullGenerator(),
                seed=2026,
            )
        # Every column and the sidecar, not the trial sums alone (lens 7, V3). Byte identity holds
        # in one environment (one pyarrow), the determinism CLAUDE.md claims.
        for name in ("2001.parquet", "2001.metadata.json"):
            assert (out_a / name).read_bytes() == (out_b / name).read_bytes()

    def test_invalid_date_range_rejected(self, tmp_path: Path) -> None:
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1,))
        with pytest.raises(ValueError, match="precedes"):
            emitter.emit(
                start_date=date(2001, 6, 2),
                end_date=date(2001, 6, 1),
                generator=BinomialNullGenerator(),
            )

    def test_generator_shape_mismatch_caught(self, tmp_path: Path) -> None:
        """A one-column base draw beside an overlay is refused by the emitter's own check.

        Any other wrong shape also meets the day table's check, which raises the same type, so it
        could not tell whether this guard ran. Beside an overlay, ``np.where`` broadcasts one
        column to every egg, a ρ = 1 injection, and nothing downstream refuses it (lens 7, V1).
        """

        class _OneColumn:
            def generate(self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED) -> np.ndarray:
                return np.full((n_seconds, 1), 100.0, dtype=np.float32)

        day = date(2001, 6, 1)
        mask = np.zeros(SECONDS_PER_DAY, dtype=bool)
        mask[:900] = True
        with pytest.raises(ValueError):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2)).emit(
                start_date=day,
                end_date=day,
                generator=_OneColumn(),
                overlays=(SecondOverlay(BinomialNullGenerator(), {day: mask}),),
            )

    @pytest.mark.parametrize("bad", [201.0, -1.0, math.nan])
    @pytest.mark.parametrize("through_overlay", [False, True])
    def test_a_trial_sum_out_of_support_is_refused(
        self, tmp_path: Path, bad: float, through_overlay: bool
    ) -> None:
        """§4.2 nulls and counts these; the record writes ``out_of_support: []``, so it refuses.

        Both producers of a day's sums are checked: the base generator and an overlay planted on
        one second. ``0`` and ``200`` stay in support (``test_out_of_bound_flag_uses_clean_
        thresholds``), and so do the overlay tests' non-whole plants (``TestSecondOverlay``). The
        ``controls/`` round, chunk 1, lens 1, K7.
        """

        class _OneBadSecond:
            def generate(self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED) -> np.ndarray:
                sums = np.full((n_seconds, n_eggs), 100.0, dtype=np.float32)
                sums[7, 0] = bad
                return sums

        mask = np.zeros(SECONDS_PER_DAY, dtype=bool)
        mask[7] = True
        day = date(2001, 6, 1)
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2))
        with pytest.raises(ValueError):
            emitter.emit(
                start_date=day,
                end_date=day,
                generator=BinomialNullGenerator() if through_overlay else _OneBadSecond(),
                overlays=(SecondOverlay(generator=_OneBadSecond(), seconds={day: mask}),)
                if through_overlay
                else (),
            )
        assert not list(tmp_path.glob("*.parquet*"))

    def test_per_day_seeds_differ_within_one_emit(self, tmp_path: Path) -> None:
        """Two consecutive days should not be byte-identical."""
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1,))
        emitter.emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 2),
            generator=BinomialNullGenerator(),
            seed=42,
        )
        df = pq.read_table(tmp_path / "2001.parquet").to_pandas()
        # Sort by timestamp, take first day vs second day
        day1 = df.iloc[:SECONDS_PER_DAY]["trial_sum"].to_numpy()
        day2 = df.iloc[SECONDS_PER_DAY:]["trial_sum"].to_numpy()
        assert not np.array_equal(day1, day2)

    @pytest.mark.parametrize(
        ("egg_ids", "offline_dtype"),
        [((1, 2, 3), np.int8), ((1, 2, 3), np.float64), ((1.0, 2.0, 3.0), None), ((True, 2), None)],
    )
    def test_a_mask_or_egg_id_of_the_wrong_type_is_refused(
        self, tmp_path: Path, egg_ids: tuple[object, ...], offline_dtype: type | None
    ) -> None:
        """An int8 mask's ``~`` is −1/−2, read as row indices, and an egg id is an int32 column.

        Both wrote a corrupt archive silently (the ``controls/`` round, chunk 1, lens 3, I2): the
        int8 mask wrote every row at 23:59:59.
        """
        offline: np.ndarray | None = (
            None
            if offline_dtype is None
            else np.zeros((SECONDS_PER_DAY, len(egg_ids)), dtype=offline_dtype)
        )
        with pytest.raises(ValueError):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=egg_ids, offline=offline)  # type: ignore[arg-type]

    def test_a_plant_of_the_wrong_shape_is_refused(self, tmp_path: Path) -> None:
        """A plant of shape ``(n, 1)`` broadcast to every egg, ρ = 1 (lens 3, I3)."""

        class _OneColumn:
            def generate(self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED) -> np.ndarray:
                return np.full((n_seconds, 1), 100.0, dtype=np.float32)

        day = date(2001, 6, 1)
        mask = np.zeros(SECONDS_PER_DAY, dtype=bool)
        mask[:900] = True
        with pytest.raises(ValueError):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2, 3)).emit(
                start_date=day,
                end_date=day,
                generator=BinomialNullGenerator(),
                overlays=(SecondOverlay(generator=_OneColumn(), seconds={day: mask}),),
            )
        assert not list(tmp_path.glob("*.parquet*"))

    @pytest.mark.parametrize("offline_at_the_cell", [True, False])
    def test_the_support_check_reads_only_the_cells_written(
        self, tmp_path: Path, offline_at_the_cell: bool
    ) -> None:
        """A draw outside 0–200 in an offline cell is never recorded, so it is not refused (I6)."""

        class _OneBadCell:
            def generate(self, n_seconds: int, n_eggs: int, *, seed: int = RNG_SEED) -> np.ndarray:
                sums = np.full((n_seconds, n_eggs), 100.0, dtype=np.float32)
                sums[4_000, 1] = 250.0
                return sums

        offline = np.zeros((SECONDS_PER_DAY, 3), dtype=bool)
        offline[3_600:7_200, 1] = offline_at_the_cell
        offline[3_600:7_200, 2] = not offline_at_the_cell
        day = date(2001, 6, 1)
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2, 3), offline=offline)
        if offline_at_the_cell:
            emitter.emit(start_date=day, end_date=day, generator=_OneBadCell())
            assert (
                pq.read_table(tmp_path / "2001.parquet").column("trial_sum").to_numpy().max() == 100
            )
        else:
            with pytest.raises(ValueError):
                emitter.emit(start_date=day, end_date=day, generator=_OneBadCell())


class TestDiurnalComposition:
    """The emitter's offline mask and §6.8.5's diurnal-composition builder (2026-09-26)."""

    def test_offline_cells_are_omitted_and_uncounted(self, tmp_path: Path) -> None:
        offline = np.zeros((SECONDS_PER_DAY, 3), dtype=bool)
        offline[3_600:7_200, 1] = True  # egg 2 offline 01:00-02:00
        report = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2, 3), offline=offline).emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 2),
            generator=BinomialNullGenerator(),
            seed=5,
        )
        table = pq.read_table(report.years[0].parquet_path).to_pandas()
        assert len(table) == 2 * (3 * SECONDS_PER_DAY - 3_600) == report.total_egg_seconds
        hour = table["timestamp"].dt.hour
        assert not ((table["egg_id"] == 2) & (hour == 1)).any()
        assert ((table["egg_id"] == 2) & (hour == 2)).sum() == 2 * 3_600

    def test_the_window_builder_sees_the_egg_inactive(self, tmp_path: Path) -> None:
        """Through the real reader: a window inside the outage has one egg fewer."""
        from gcpsig.paths.window import build_window

        offline = np.zeros((SECONDS_PER_DAY, 3), dtype=bool)
        offline[3_600:7_200, 1] = True
        PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2, 3), offline=offline).emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 1),
            generator=BinomialNullGenerator(),
            seed=5,
        )
        at = datetime(2001, 6, 1, tzinfo=timezone.utc)
        inside = build_window(tmp_path, at + timedelta(hours=1, minutes=10), 900)
        outside = build_window(tmp_path, at + timedelta(hours=3), 900)
        assert inside.egg_ids == (1, 3) and outside.egg_ids == (1, 2, 3)

    @pytest.mark.parametrize(
        "offline",
        [
            np.zeros((SECONDS_PER_DAY, 2), dtype=bool),
            np.zeros((100, 3), dtype=bool),
            np.ones((SECONDS_PER_DAY, 3), dtype=bool),
        ],
    )
    def test_guards(self, tmp_path: Path, offline: np.ndarray) -> None:
        with pytest.raises(ValueError):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2, 3), offline=offline)

    def test_three_non_overlapping_nights_of_a_third(self) -> None:
        """Oracle: local 02:00-06:00 at UTC-5, +1 and +8 is 07-11, 01-05 and 18-22 UTC."""
        from gcpsig.controls.phase4_fields import diurnal_offline_mask

        mask = diurnal_offline_mask(30)
        hour = np.arange(SECONDS_PER_DAY) // 3600
        by_hour = {h: int(mask[hour == h].sum(axis=1).max()) for h in range(24)}
        nights = {h for h, n in by_hour.items() if n}
        assert nights == set(range(7, 11)) | set(range(1, 5)) | set(range(18, 22))
        assert {by_hour[h] for h in nights} == {10}
        assert mask.sum(axis=1).max() < 30
        with pytest.raises(ValueError):
            diurnal_offline_mask(2)


class TestSecondOverlay:
    """The emitter's second-overlay option, for §6.8.5's scan-recall replicate (2026-09-26).

    Oracles: the overlay-free emission of the same seed (every unmarked second must equal it), and
    the overlay generator's own signature — an ``InterEggCorrelationGenerator`` draws continuous,
    cross-correlated values where the binomial null draws independent integers.
    """

    @staticmethod
    def _emit(
        out: Path, overlay: SecondOverlay | None, offline: np.ndarray | None = None
    ) -> np.ndarray:
        return TestSecondOverlay._emit_all(out, () if overlay is None else (overlay,), offline)

    @staticmethod
    def _emit_all(
        out: Path, overlays: tuple[SecondOverlay, ...], offline: np.ndarray | None = None
    ) -> np.ndarray:
        PseudoArchiveEmitter(out_dir=out, egg_ids=(1, 2, 3, 4), offline=offline).emit(
            start_date=date(2001, 6, 1),
            end_date=date(2001, 6, 2),
            generator=BinomialNullGenerator(),
            seed=11,
            overlays=overlays,
        )
        frame = pq.read_table(out / "2001.parquet").to_pandas()
        return frame.pivot(index="timestamp", columns="egg_id", values="trial_sum").to_numpy()

    @staticmethod
    def _mask(lo: int, hi: int) -> np.ndarray:
        mask = np.zeros(SECONDS_PER_DAY, dtype=bool)
        mask[lo:hi] = True
        return mask

    def test_unmarked_seconds_equal_the_plain_archive_and_marked_ones_carry_the_plant(
        self, tmp_path: Path
    ) -> None:
        plain = self._emit(tmp_path / "plain", None)
        overlay = SecondOverlay(
            InterEggCorrelationGenerator(rho=0.9), {date(2001, 6, 2): self._mask(3_600, 7_200)}
        )
        planted = self._emit(tmp_path / "planted", overlay)
        marked = np.zeros(2 * SECONDS_PER_DAY, dtype=bool)
        marked[SECONDS_PER_DAY + 3_600 : SECONDS_PER_DAY + 7_200] = True
        np.testing.assert_array_equal(planted[~marked], plain[~marked])
        inside = planted[marked]
        assert not np.array_equal(inside, np.round(inside))  # continuous, not binomial
        assert _mean_offdiag_corr(inside) == pytest.approx(0.9, abs=0.02)
        assert abs(_mean_offdiag_corr(plain[marked])) < 0.05

    def test_a_day_s_plant_does_not_depend_on_other_days_marks(self, tmp_path: Path) -> None:
        june_2 = self._mask(0, 900)
        alone = self._emit(
            tmp_path / "a",
            SecondOverlay(InterEggCorrelationGenerator(rho=0.5), {date(2001, 6, 2): june_2}),
        )
        both = self._emit(
            tmp_path / "b",
            SecondOverlay(
                InterEggCorrelationGenerator(rho=0.5),
                {date(2001, 6, 1): self._mask(0, 900), date(2001, 6, 2): june_2},
            ),
        )
        np.testing.assert_array_equal(alone[SECONDS_PER_DAY:], both[SECONDS_PER_DAY:])
        assert not np.array_equal(alone[:900], both[:900])

    def test_two_days_marked_alike_get_different_plants(self, tmp_path: Path) -> None:
        mask = self._mask(0, 900)
        values = self._emit(
            tmp_path,
            SecondOverlay(
                InterEggCorrelationGenerator(rho=0.5),
                {date(2001, 6, 1): mask, date(2001, 6, 2): mask},
            ),
        )
        assert not np.array_equal(values[:900], values[SECONDS_PER_DAY : SECONDS_PER_DAY + 900])

    def test_two_overlays_draw_apart_and_may_not_overlap(self, tmp_path: Path) -> None:
        """Two overlays of one generator on adjacent seconds get different draws; overlap raises."""
        gen = InterEggCorrelationGenerator(rho=0.5)
        values = self._emit_all(
            tmp_path / "a",
            (
                SecondOverlay(gen, {date(2001, 6, 1): self._mask(0, 900)}),
                SecondOverlay(gen, {date(2001, 6, 1): self._mask(900, 1_800)}),
            ),
        )
        single = self._emit(
            tmp_path / "b", SecondOverlay(gen, {date(2001, 6, 1): self._mask(0, 1_800)})
        )
        np.testing.assert_array_equal(values[:900], single[:900])
        assert not np.array_equal(values[900:1_800], single[900:1_800])
        with pytest.raises(ValueError):
            self._emit_all(
                tmp_path / "c",
                (
                    SecondOverlay(gen, {date(2001, 6, 1): self._mask(0, 900)}),
                    SecondOverlay(gen, {date(2001, 6, 1): self._mask(899, 1_000)}),
                ),
            )

    def test_the_offline_mask_still_applies_to_planted_seconds(self, tmp_path: Path) -> None:
        offline = np.zeros((SECONDS_PER_DAY, 4), dtype=bool)
        offline[3_600:7_200, 2] = True
        overlay = SecondOverlay(
            InterEggCorrelationGenerator(rho=0.9), {date(2001, 6, 1): self._mask(3_000, 4_000)}
        )
        values = self._emit(tmp_path, overlay, offline)
        assert np.isnan(values[3_600:4_000, 2]).all() and not np.isnan(values[3_000:3_600, 2]).any()

    def test_a_plant_outside_the_range_is_refused(self, tmp_path: Path) -> None:
        overlay = SecondOverlay(
            InterEggCorrelationGenerator(rho=0.5), {date(2001, 6, 3): self._mask(0, 900)}
        )
        with pytest.raises(ValueError):
            self._emit(tmp_path, overlay)
        assert not (tmp_path / "2001.parquet").exists()

    @pytest.mark.parametrize(
        "mask",
        [np.zeros(SECONDS_PER_DAY - 1, dtype=bool), np.zeros(SECONDS_PER_DAY, dtype=np.int8)],
    )
    def test_a_mask_that_is_not_one_bool_per_second_is_refused(self, mask: np.ndarray) -> None:
        with pytest.raises(ValueError):
            SecondOverlay(InterEggCorrelationGenerator(rho=0.5), {date(2001, 6, 1): mask})


#: The design note's table of the burst measurement's arms at ρ_w (2026-10-30), its closed forms.
_RHO_W = 5.429279653248434e-4
_T_WINDOW = 900
_N_EGGS = 30


def _lag_1_statistic(path: npt.NDArray[np.float64]) -> float:
    return float(np.mean(path[:-1] * path[1:]))


class TestBurstInterEggCorrelationGenerator:
    @pytest.mark.parametrize("seed", [0, 1, 20261030])
    @pytest.mark.parametrize("rho", [_RHO_W, 0.2])
    def test_arm_u_is_generator_ii_bit_for_bit(self, rho: float, seed: int) -> None:
        """Oracle: :class:`InterEggCorrelationGenerator` at the seed (the design note's check)."""
        u = BurstInterEggCorrelationGenerator(rho=rho, burst_seconds=_T_WINDOW)
        ii = InterEggCorrelationGenerator(rho=rho)
        np.testing.assert_array_equal(
            u.generate(_T_WINDOW, _N_EGGS, seed=seed), ii.generate(_T_WINDOW, _N_EGGS, seed=seed)
        )

    @pytest.mark.parametrize("seed", [0, 1])
    def test_the_arms_share_generator_ii_s_draws(self, seed: int) -> None:
        """Oracle: at ρ = 0 only the draws are left, so the arms pair with U draw for draw."""
        ii = InterEggCorrelationGenerator(rho=0.0).generate(_T_WINDOW, _N_EGGS, seed=seed)
        for burst in (600, 60, 3):
            arm = BurstInterEggCorrelationGenerator(rho=0.0, burst_seconds=burst)
            np.testing.assert_array_equal(arm.generate(_T_WINDOW, _N_EGGS, seed=seed), ii)

    @pytest.mark.parametrize("burst", [600, 60, 3])
    @pytest.mark.parametrize("seed", [0, 7])
    def test_every_window_holds_mean_rho_exactly_in_one_run(self, burst: int, seed: int) -> None:
        """Oracle: the design's table, "per-window mean: ρ exactly", in one contiguous run."""
        arm = BurstInterEggCorrelationGenerator(rho=_RHO_W, burst_seconds=burst)
        path = arm.rho_path(_T_WINDOW, _N_EGGS, seed=seed)
        assert float(path.mean()) == pytest.approx(_RHO_W, rel=1e-12)
        on = np.flatnonzero(path)
        assert on.size == burst and on[-1] - on[0] == burst - 1
        assert set(path[on].tolist()) == {_RHO_W * _T_WINDOW / burst}

    @pytest.mark.parametrize(
        ("burst", "amplitude", "statistic"),
        [
            (900, 5.43e-4, 2.95e-7),
            (600, 8.14e-4, 4.42e-7),
            (60, 8.14e-3, 4.35e-6),
            (3, 0.163, 5.90e-5),
        ],
    )
    def test_each_arm_is_the_table_s(self, burst: int, amplitude: float, statistic: float) -> None:
        """Oracle: the closed form (ρ/f)²·(b − 1)/(T − 1), and the design note's table at ρ_w.

        Read on the true path: at ρ_w the statistic's SE from the data is about 5×10⁻⁵ at 10⁶ s,
        so the output is tied to the path by :meth:`test_the_output_carries_the_path`.
        """
        arm = BurstInterEggCorrelationGenerator(rho=_RHO_W, burst_seconds=burst)
        path = arm.rho_path(_T_WINDOW, _N_EGGS, seed=3)
        height = _RHO_W * _T_WINDOW / burst
        assert _lag_1_statistic(path) == pytest.approx(
            height**2 * (burst - 1) / (_T_WINDOW - 1), rel=1e-12
        )
        assert float(path.max()) == pytest.approx(amplitude, rel=2e-3)
        assert _lag_1_statistic(path) == pytest.approx(statistic, rel=2e-3)

    def test_the_output_carries_the_path(self) -> None:
        """Oracle: the path. Pair products average ρ(t), at a ρ strong enough to resolve, and the
        marginal stays the null's on and off the burst, each read apart: a pooled variance of 1
        passed a draw at 1.29 on the burst and 0.85 off it (lens 8, L5). The per-second mean of
        z² has SE about 0.008 on the burst (ρ(t) = 0.6) and 0.0017 off it, so 0.04 and 0.01 are
        about 5 SE."""
        arm = BurstInterEggCorrelationGenerator(rho=0.2, burst_seconds=300)
        inside, outside, var_on, var_off = [], [], [], []
        for seed in range(40):
            path = arm.rho_path(_T_WINDOW, _N_EGGS, seed=seed)
            sums = arm.generate(_T_WINDOW, _N_EGGS, seed=seed).astype(np.float64)
            z = (sums - 100.0) / np.sqrt(50.0)
            pairs = ((z.sum(axis=1) ** 2 - (z**2).sum(axis=1)) / (_N_EGGS * (_N_EGGS - 1))).ravel()
            inside.append(pairs[path > 0.0].mean())
            outside.append(pairs[path == 0.0].mean())
            var_on.append((z[path > 0.0] ** 2).mean())
            var_off.append((z[path == 0.0] ** 2).mean())
        assert float(np.mean(inside)) == pytest.approx(0.6, abs=0.03)
        assert float(np.mean(outside)) == pytest.approx(0.0, abs=0.01)
        assert float(np.mean(var_on)) == pytest.approx(1.0, abs=0.04)
        assert float(np.mean(var_off)) == pytest.approx(1.0, abs=0.01)

    def test_the_start_is_uniform_over_the_positions_that_fit(self) -> None:
        """Oracle: three positions fit, and each is drawn about a third of the time."""
        arm = BurstInterEggCorrelationGenerator(rho=0.1, burst_seconds=8)
        starts = [int(np.flatnonzero(arm.rho_path(10, 2, seed=seed))[0]) for seed in range(600)]
        counts = np.bincount(starts, minlength=3)
        assert counts.size == 3
        assert counts.min() > 150

    @pytest.mark.parametrize(
        ("rho", "burst"), [(-0.1, 3), (1.0, 3), (math.nan, 3), (0.1, 0), (0.1, -3)]
    )
    def test_a_bad_parameter_is_refused(self, rho: float, burst: int) -> None:
        with pytest.raises(ValueError):
            BurstInterEggCorrelationGenerator(rho=rho, burst_seconds=burst)

    def test_a_burst_that_does_not_fit_is_refused(self) -> None:
        with pytest.raises(ValueError):
            BurstInterEggCorrelationGenerator(rho=0.1, burst_seconds=11).generate(10, 2)

    def test_a_correlation_the_burst_cannot_carry_is_refused(self) -> None:
        """Oracle: ρ/f must lie below 1; ρ = 0.01 in 9 s of 900 asks for exactly 1."""
        with pytest.raises(ValueError):
            BurstInterEggCorrelationGenerator(rho=0.01, burst_seconds=9).generate(900, 2)


class TestFluctuatingInterEggCorrelationGenerator:
    ARM = FluctuatingInterEggCorrelationGenerator(
        rho=_RHO_W, sigma=FLUCTUATION_SIGMA, phi=FLUCTUATION_PHI
    )

    def test_the_arm_reproduces_test_3_at_the_cheapest_phi(self) -> None:
        """Oracle: the design note's item 2, φσ² = 2.1×10⁻⁵ at φ = √2 − 1, σ = 7.12×10⁻³."""
        assert FLUCTUATION_PHI == pytest.approx(0.414, abs=5e-4)
        assert FLUCTUATION_SIGMA == pytest.approx(7.12e-3, abs=5e-6)
        assert FLUCTUATION_PHI * FLUCTUATION_SIGMA**2 == pytest.approx(TEST_3_LAG_1, rel=1e-12)

    def test_the_path_has_its_moments_over_a_million_seconds(self) -> None:
        """Oracle: the design note's check. Mean ρ̄, SD σ, lag-1 φ, and the statistic ρ̄² + φσ²."""
        path = self.ARM.rho_path(1_000_000, _N_EGGS, seed=11)
        eta = path - _RHO_W
        assert float(path.mean()) == pytest.approx(_RHO_W, abs=3.5e-5)
        assert float(eta.std()) == pytest.approx(FLUCTUATION_SIGMA, rel=5e-3)
        assert float(np.corrcoef(eta[:-1], eta[1:])[0, 1]) == pytest.approx(
            FLUCTUATION_PHI, abs=5e-3
        )
        assert _lag_1_statistic(path) == pytest.approx(_RHO_W**2 + TEST_3_LAG_1, rel=0.03)

    def test_it_is_stationary_from_the_first_second(self) -> None:
        """Oracle: σ and φ at the first two seconds. A process started at 0 reads 0 at its first
        second, and one whose filter starts empty loses its first lag."""
        paths = np.stack([self.ARM.rho_path(2, _N_EGGS, seed=seed) for seed in range(4_000)])
        assert float(paths[:, 0].std()) == pytest.approx(FLUCTUATION_SIGMA, rel=0.05)
        assert float(paths[:, 1].std()) == pytest.approx(FLUCTUATION_SIGMA, rel=0.05)
        lag_1 = float(np.corrcoef(paths[:, 0], paths[:, 1])[0, 1])
        assert lag_1 == pytest.approx(FLUCTUATION_PHI, abs=0.05)

    def test_the_output_is_the_null_s_marginal_at_the_mean_correlation(self) -> None:
        """Oracle: the construction's algebra. Unit variance, and pairwise ρ̄, at a strong ρ̄."""
        arm = FluctuatingInterEggCorrelationGenerator(rho=0.2, sigma=0.05, phi=0.4)
        sums = arm.generate(200_000, _N_EGGS, seed=5).astype(np.float64)
        z = (sums - 100.0) / np.sqrt(50.0)
        assert float(z.mean()) == pytest.approx(0.0, abs=0.01)
        assert float((z**2).mean()) == pytest.approx(1.0, abs=0.01)
        pairs = (z.sum(axis=1) ** 2 - (z**2).sum(axis=1)) / (_N_EGGS * (_N_EGGS - 1))
        assert float(pairs.mean()) == pytest.approx(0.2, abs=0.005)

    def test_a_negative_correlation_is_carried(self) -> None:
        """Oracle: the reason for the construction: a one-factor loading needs ρ(t) ≥ 0. The
        seconds whose ρ(t) is negative carry it, and the seconds above zero carry theirs."""
        arm = FluctuatingInterEggCorrelationGenerator(rho=0.0, sigma=0.02, phi=0.4)
        path = arm.rho_path(400_000, _N_EGGS, seed=9)
        sums = arm.generate(400_000, _N_EGGS, seed=9).astype(np.float64)
        z = (sums - 100.0) / np.sqrt(50.0)
        pairs = (z.sum(axis=1) ** 2 - (z**2).sum(axis=1)) / (_N_EGGS * (_N_EGGS - 1))
        low, high = pairs[path < 0.0].mean(), pairs[path > 0.0].mean()
        assert float(low) == pytest.approx(float(path[path < 0.0].mean()), abs=2e-3)
        assert float(high) == pytest.approx(float(path[path > 0.0].mean()), abs=2e-3)
        assert low < 0.0 < high

    def test_the_clip_is_the_construction_s_bound_and_is_counted(self) -> None:
        """Oracle: −1/(N − 1). At σ far above it the path sits on the bound, and the count is the
        seconds there."""
        arm = FluctuatingInterEggCorrelationGenerator(rho=0.0, sigma=0.1, phi=0.0)
        path = arm.rho_path(10_000, _N_EGGS, seed=2)
        assert float(path.min()) == -1.0 / (_N_EGGS - 1)
        n_clipped = arm.clipped_seconds(10_000, _N_EGGS, seed=2)
        assert n_clipped == int((path == -1.0 / (_N_EGGS - 1)).sum())
        expected = 10_000 * stats.norm.cdf(-(1.0 / 29.0) / 0.1)
        assert n_clipped == pytest.approx(expected, rel=0.1)
        assert np.isfinite(arm.generate(10_000, _N_EGGS, seed=2)).all()

    def test_the_arm_clips_about_a_fifth_of_a_second_a_replicate(self) -> None:
        """Oracle: the design note: the bound 4.9σ below, an expected 0.2 across 450 windows.

        The distance is read off the arm's own bound and σ, so a change to either moves it.
        """
        lower, _ = self.ARM._bounds(_N_EGGS)
        distance = (self.ARM.rho - lower) / self.ARM.sigma
        assert distance == pytest.approx(4.9, abs=0.05)
        assert 450 * _T_WINDOW * stats.norm.cdf(-distance) == pytest.approx(0.2, abs=0.05)

    @pytest.mark.parametrize(
        ("rho", "sigma", "phi"),
        [
            (-0.1, 0.01, 0.4),
            (1.0, 0.01, 0.4),
            (0.1, 0.0, 0.4),
            (0.1, -0.01, 0.4),
            (0.1, math.inf, 0.4),
            (0.1, 0.01, 1.0),
            (0.1, 0.01, -1.0),
            (0.1, 0.01, math.nan),
        ],
    )
    def test_a_bad_parameter_is_refused(self, rho: float, sigma: float, phi: float) -> None:
        with pytest.raises(ValueError):
            FluctuatingInterEggCorrelationGenerator(rho=rho, sigma=sigma, phi=phi)

    def test_one_egg_has_no_correlation(self) -> None:
        with pytest.raises(ValueError):
            self.ARM.generate(10, 1)


class TestTheInjectionKinds:
    """The arms through the entry point the set-level simulator draws windows from."""

    @pytest.mark.parametrize(
        ("kind", "burst"), [("burst_600", 600), ("burst_60", 60), ("burst_3", 3)]
    )
    def test_a_burst_kind_draws_its_generator_per_window(self, kind: Any, burst: int) -> None:
        """Oracle: the generator at each window's own seed, the rule every relational kind keeps."""
        seq = np.random.SeedSequence(4)
        got = _generate_window_trial_sums(
            injection=kind,
            magnitude=_RHO_W,
            n_paths=3,
            T_seconds=_T_WINDOW,
            n_eggs_per_window=_N_EGGS,
            seed_seq=seq,
        )
        arm = BurstInterEggCorrelationGenerator(rho=_RHO_W, burst_seconds=burst)
        for i, child in enumerate(np.random.SeedSequence(4).spawn(3)):
            seed = int(child.generate_state(1, dtype=np.uint32)[0])
            np.testing.assert_array_equal(got[:, i, :], arm.generate(_T_WINDOW, _N_EGGS, seed=seed))

    def test_the_fluctuation_kind_draws_arm_f(self) -> None:
        """Oracle: the generator at the registered σ and φ, at the window's seed."""
        got = _generate_window_trial_sums(
            injection="fluctuation",
            magnitude=_RHO_W,
            n_paths=1,
            T_seconds=_T_WINDOW,
            n_eggs_per_window=_N_EGGS,
            seed_seq=np.random.SeedSequence(4),
        )
        child = np.random.SeedSequence(4).spawn(1)[0]
        seed = int(child.generate_state(1, dtype=np.uint32)[0])
        arm = TestFluctuatingInterEggCorrelationGenerator.ARM
        np.testing.assert_array_equal(got[:, 0, :], arm.generate(_T_WINDOW, _N_EGGS, seed=seed))

    def test_arm_u_is_the_uniform_curve_s_own_kind(self) -> None:
        """Oracle: generator (ii) at ρ, so U needs no kind of its own and its curve is the
        recorded one's construction. The uniform kind is drawn through the entry point, at each
        window's seed, against generator (ii) and against arm U, a burst the whole window long."""
        assert set(BURST_SECONDS) == {"burst_600", "burst_60", "burst_3"}
        got = _generate_window_trial_sums(
            injection="inter_egg_correlation",
            magnitude=_RHO_W,
            n_paths=3,
            T_seconds=_T_WINDOW,
            n_eggs_per_window=_N_EGGS,
            seed_seq=np.random.SeedSequence(4),
        )
        arm_u = BurstInterEggCorrelationGenerator(rho=_RHO_W, burst_seconds=_T_WINDOW)
        for i, child in enumerate(np.random.SeedSequence(4).spawn(3)):
            seed = int(child.generate_state(1, dtype=np.uint32)[0])
            expected = InterEggCorrelationGenerator(rho=_RHO_W).generate(
                _T_WINDOW, _N_EGGS, seed=seed
            )
            np.testing.assert_array_equal(got[:, i, :], expected)
            np.testing.assert_array_equal(arm_u.generate(_T_WINDOW, _N_EGGS, seed=seed), expected)


# ---------------------------------------------------------------------------
# The mutation campaign's survivors (the controls/ round, 2026-11-03): each a rule some test
# should have read
# ---------------------------------------------------------------------------

_GENERATORS = [
    BinomialNullGenerator(),
    MeanShiftGenerator(delta_sigma=0.1),
    MarginalBiasGenerator(p_offset=0.01),
    TemporalCorrelationGenerator(rho=0.3),
    InterEggCorrelationGenerator(rho=0.1),
    BurstInterEggCorrelationGenerator(rho=0.001, burst_seconds=10),
    FluctuatingInterEggCorrelationGenerator(rho=0.001, sigma=0.001, phi=0.4),
    SharedCoinInterEggGenerator(rho=0.1),
    SignBalancedInterEggGenerator(rho=0.1),
    VarianceInflationGenerator(variance_scale=1.5),
    SharedVolatilityGenerator(sigma_log_sd=0.2),
]


class TestEveryGeneratorRefusesAnEmptyShape:
    """Oracle: ``_validate_shape``'s rule, read by each generator itself. Without it, eight of
    the eleven return an empty array at both shapes, where a draw of nothing is a caller's error,
    and the other three fail at ``(0, 4)`` with an unrelated error. *(This said "Seven returned
    an empty array" until 2026-11-05: lens 8, L7.)*"""

    @pytest.mark.parametrize("generator", _GENERATORS, ids=lambda g: type(g).__name__)
    @pytest.mark.parametrize(("n_seconds", "n_eggs"), [(0, 4), (20, 0)])
    def test_generate(self, generator: Any, n_seconds: int, n_eggs: int) -> None:
        with pytest.raises(ValueError):
            generator.generate(n_seconds, n_eggs, seed=1)

    @pytest.mark.parametrize("method", ["rho_path", "clipped_seconds"])
    def test_the_fluctuation_s_path_and_clip_count(self, method: str) -> None:
        generator = FluctuatingInterEggCorrelationGenerator(rho=0.001, sigma=0.001, phi=0.4)
        with pytest.raises(ValueError):
            getattr(generator, method)(0, 4, seed=1)


class TestTheBoundsTheyState:
    def test_a_one_second_burst_is_a_burst(self) -> None:
        """Oracle: "a burst shorter than a second" is refused; one second is not."""
        out = BurstInterEggCorrelationGenerator(rho=0.0005, burst_seconds=1).generate(10, 4, seed=2)
        assert out.shape == (10, 4)

    def test_two_eggs_are_enough_for_a_correlation(self) -> None:
        generator = FluctuatingInterEggCorrelationGenerator(rho=0.01, sigma=0.01, phi=0.4)
        assert generator.generate(50, 2, seed=3).shape == (50, 2)
        assert generator.rho_path(50, 2, seed=3).min() >= -1.0

    def test_the_fluctuation_is_clipped_at_one(self) -> None:
        """Oracle: the valid range's top, a correlation of 1; a path pushed past it reads 1."""
        generator = FluctuatingInterEggCorrelationGenerator(rho=0.9, sigma=0.5, phi=0.4)
        path = generator.rho_path(2000, 4, seed=4)
        assert path.max() == 1.0
        at_a_bound = (path == 1.0) | (path == -1.0 / 3.0)
        assert generator.clipped_seconds(2000, 4, seed=4) == int(at_a_bound.sum())
        assert int((path == 1.0).sum()) > 0


class TestTheEmitterCampaignCells:
    def test_an_egg_id_past_int32_is_refused_among_small_ones(self, tmp_path: Path) -> None:
        """Oracle: the schema's int32 egg_id. The largest id decides, not the first."""
        with pytest.raises(ValueError):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2**31))
        assert PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(2**31 - 1,)).egg_ids == (2**31 - 1,)

    def test_a_second_with_no_egg_is_refused(self, tmp_path: Path) -> None:
        offline = np.zeros((SECONDS_PER_DAY, 2), dtype=bool)
        offline[100] = True
        with pytest.raises(ValueError):
            PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2), offline=offline)

    def test_an_egg_offline_all_day_is_not_a_second_with_no_egg(self, tmp_path: Path) -> None:
        offline = np.zeros((SECONDS_PER_DAY, 2), dtype=bool)
        offline[:, 1] = True
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1, 2), offline=offline)
        assert emitter.offline is offline

    def test_it_writes_into_a_directory_that_exists(self, tmp_path: Path) -> None:
        """Two spans into one archive directory, as a multi-year emission does."""
        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1,))
        for year in (2001, 2002):
            emitter.emit(date(year, 6, 1), date(year, 6, 1), BinomialNullGenerator(), seed=year)
        assert (tmp_path / "2001.parquet").exists() and (tmp_path / "2002.parquet").exists()

    def test_it_makes_an_archive_directory_whose_parent_is_missing(self, tmp_path: Path) -> None:
        out = tmp_path / "control" / "archive"
        PseudoArchiveEmitter(out_dir=out, egg_ids=(1,)).emit(
            date(2001, 6, 1), date(2001, 6, 1), BinomialNullGenerator(), seed=1
        )
        assert (out / "2001.parquet").exists()

    def test_the_metadata_says_no_day_was_short_and_no_leap_second_dropped(
        self, tmp_path: Path
    ) -> None:
        """Oracle: the emitter writes whole days and no leap second (§4.1, §4.2)."""
        report = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1,)).emit(
            date(2001, 6, 1), date(2001, 6, 2), BinomialNullGenerator(), seed=5
        )
        meta = json.loads(report.years[0].metadata_path.read_text())
        assert meta["days_short"] == 0 and meta["leap_seconds_dropped"] == 0

    def test_a_failed_year_leaves_no_partial_file(self, tmp_path: Path) -> None:
        """Oracle: the writer's rule, whole or not at all. Day 2 fails after day 1 was written."""

        class _SecondDayOutOfSupport(BinomialNullGenerator):
            calls = 0

            def generate(self, n_seconds: int, n_eggs: int, *, seed: int = 0) -> Any:
                type(self).calls += 1
                value = 300.0 if type(self).calls == 2 else 100.0
                return np.full((n_seconds, n_eggs), value, dtype=np.float32)

        emitter = PseudoArchiveEmitter(out_dir=tmp_path, egg_ids=(1,))
        with pytest.raises(ValueError):
            emitter.emit(date(2001, 6, 1), date(2001, 6, 2), _SecondDayOutOfSupport(), seed=6)
        assert not list(tmp_path.glob("2001.parquet*"))

    @pytest.mark.parametrize("shape", [(SECONDS_PER_DAY - 1, 2), (SECONDS_PER_DAY, 3)])
    def test_a_day_table_of_the_wrong_shape_is_refused(self, shape: tuple[int, int]) -> None:
        """Oracle: one day of every egg. Either dimension alone is wrong.

        A ``present`` mask of the right shape is given, so without the check its indexing raises
        ``IndexError``. With ``present=None``, pandas refuses a wrong egg count with the same
        ``ValueError`` either way (lens 7, V2).
        """
        with pytest.raises(ValueError):
            _build_synthetic_day_table(
                day=date(2001, 6, 1),
                egg_ids=(1, 2),
                trial_sums=np.full(shape, 100.0, dtype=np.float32),
                present=np.ones((SECONDS_PER_DAY, 2), dtype=bool),
            )
