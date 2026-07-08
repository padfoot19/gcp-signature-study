"""Tests for :mod:`gcpsig.controls.runners.block_length`."""

from __future__ import annotations

import math

import numpy as np
import pytest

from gcpsig.controls.runners.block_length import (
    DEFAULT_MAX_LAG_SECONDS,
    DEFAULT_THRESHOLD,
    BlockLengthResult,
    calibrate_block_length,
)
from gcpsig.controls.synthetic import TemporalCorrelationGenerator


def _theoretical_first_lag_below(rho: float, threshold: float) -> int:
    """Smallest k >= 1 with |rho|**k < threshold.

    Closed form: ``k* = ceil(log(threshold) / log(|rho|))`` when
    ``|rho| > 0``. Used by the AR(1) calibration test to know the
    expected answer without re-implementing the runner.
    """
    if not 0.0 < abs(rho) < 1.0:
        raise ValueError("rho must satisfy 0 < |rho| < 1")
    return math.ceil(math.log(threshold) / math.log(abs(rho)))


def _ar1_series(rho: float, n: int, *, seed: int) -> np.ndarray:
    """Single-egg AR(1) draw via TemporalCorrelationGenerator, as float64."""
    gen = TemporalCorrelationGenerator(rho=rho)
    arr = gen.generate(n_seconds=n, n_eggs=1, seed=seed)[:, 0]
    return arr.astype(np.float64, copy=False)


def _ar1_plus_periodic_series(
    rho: float, period: int, amp: float, n: int, *, seed: int
) -> np.ndarray:
    """AR(1) short-range structure + a weak sinusoid at ``period``.

    ACF dips below threshold at short lag then re-rises near ``period`` — the
    diurnal signature that must drive the §9.3 sup-window block length to the
    cap (amendment 2026-07-08).
    """
    rng = np.random.default_rng(seed)
    eps = rng.normal(0.0, math.sqrt(1.0 - rho * rho), size=n)
    ar = np.empty(n, dtype=np.float64)
    ar[0] = eps[0]
    for t in range(1, n):
        ar[t] = rho * ar[t - 1] + eps[t]
    ticks = np.arange(n, dtype=np.float64)
    return ar + amp * np.sin(2.0 * np.pi * ticks / period)


# ---------------------------------------------------------------------------
# AR(1) calibration recovers the theoretical first-lag-below-threshold
# ---------------------------------------------------------------------------


class TestAR1Calibration:
    @pytest.mark.parametrize("rho", [0.3, 0.5, 0.7, 0.9])
    def test_recovered_block_length_matches_theory(self, rho: float) -> None:
        series = _ar1_series(rho, n=10_000, seed=20_260_513)
        result = calibrate_block_length(series)
        theoretical = _theoretical_first_lag_below(rho, DEFAULT_THRESHOLD)
        # AR(1) sample ACF is unbiased up to O(1/n) at small lags;
        # finite-sample fluctuation occasionally moves the first crossing
        # by ±1 even at n = 10,000. Tolerate ±2 to absorb that without
        # hiding gross errors.
        assert abs(result.block_length_seconds - theoretical) <= 2, (
            f"rho={rho}: recovered {result.block_length_seconds}, theoretical {theoretical}"
        )
        # ACF at the returned lag must be below threshold (passed=True).
        assert abs(result.autocorrelation_at_block) < DEFAULT_THRESHOLD
        assert result.passed
        assert result.series_length == 10_000
        assert result.value_for_registered_yaml == result.block_length_seconds

    def test_criterion_records_rule_and_inputs(self) -> None:
        series = _ar1_series(0.5, n=5_000, seed=1)
        result = calibrate_block_length(series, threshold=0.1, max_lag_seconds=600)
        crit = result.criterion
        assert crit["name"] == "§9.3 block-bootstrap block length"
        assert crit["threshold"] == 0.1
        assert crit["max_lag_seconds"] == 600
        assert crit["max_lag_evaluated"] == 600
        assert crit["series_length"] == 5_000
        assert crit["selected_block_length_seconds"] == result.block_length_seconds
        assert crit["capped"] is False
        assert "rule" in crit


# ---------------------------------------------------------------------------
# Capping behaviour: persistent AR(1) that does not cross threshold
# ---------------------------------------------------------------------------


class TestCapping:
    def test_persistent_ar1_caps_and_fails(self) -> None:
        # rho = 0.999 → ACF(k) = 0.999**k. First lag below 0.1 is
        # ~ceil(log 0.1 / log 0.999) = 2302. Capping at 100 forces a fail.
        series = _ar1_series(0.999, n=5_000, seed=20_260_513)
        result = calibrate_block_length(series, max_lag_seconds=100)
        assert result.block_length_seconds == 100
        assert result.max_lag_evaluated == 100
        assert not result.passed
        assert abs(result.autocorrelation_at_block) >= DEFAULT_THRESHOLD
        assert result.criterion["capped"] is True

    def test_diurnal_rerise_caps_and_fails(self) -> None:
        # ACF dips below 0.1 by lag ~5 then re-rises above it at the period 24.
        # With the cap at the period, the sup-window rule (§9.3 amendment
        # 2026-07-08) drives the block to the cap and fails calibration — the
        # honest descriptive-only outcome for a diurnal series, where the
        # earlier first-crossing rule would have passed with a short block.
        series = _ar1_plus_periodic_series(0.5, 24, 0.816, n=20_000, seed=20_260_708)
        result = calibrate_block_length(series, max_lag_seconds=24)
        assert result.block_length_seconds == 24
        assert not result.passed
        assert result.criterion["capped"] is True
        assert abs(result.autocorrelation_at_block) >= DEFAULT_THRESHOLD

    def test_short_series_evaluates_only_available_lags(self) -> None:
        # Series of length 20 — max_lag_evaluated is min(86400, 19) = 19.
        # Pure white noise will cross threshold immediately; check that
        # max_lag_evaluated reflects the shorter window.
        rng = np.random.default_rng(0)
        series = rng.standard_normal(20)
        result = calibrate_block_length(series)
        assert result.max_lag_evaluated == 19
        assert result.series_length == 20


# ---------------------------------------------------------------------------
# Input-validation passthrough
# ---------------------------------------------------------------------------


class TestInputValidation:
    def test_too_short_series_raises(self) -> None:
        with pytest.raises(ValueError, match="time_series too short"):
            calibrate_block_length([1.0])

    def test_constant_series_raises(self) -> None:
        with pytest.raises(ValueError, match="zero variance"):
            calibrate_block_length(np.full(100, 7.0))

    def test_non_finite_rejected(self) -> None:
        with pytest.raises(ValueError, match="non-finite"):
            calibrate_block_length([0.1, float("nan"), 0.3, 0.5])


# ---------------------------------------------------------------------------
# Smoke: result is a frozen dataclass with the documented fields
# ---------------------------------------------------------------------------


class TestResultShape:
    def test_fields_present_and_typed(self) -> None:
        series = _ar1_series(0.5, n=1_000, seed=7)
        result = calibrate_block_length(series)
        assert isinstance(result, BlockLengthResult)
        assert isinstance(result.block_length_seconds, int)
        assert isinstance(result.autocorrelation_at_block, float)
        assert isinstance(result.max_lag_evaluated, int)
        assert isinstance(result.series_length, int)
        assert isinstance(result.passed, bool)
        assert isinstance(result.value_for_registered_yaml, int)

    def test_default_max_lag_is_24h(self) -> None:
        assert DEFAULT_MAX_LAG_SECONDS == 86_400
