"""Tests for the §7.8-C2 lag reading (``gcpsig.supervised.lag_structure``).

Oracles. The decision table is checked against contrasts and standard errors computed by hand
from the stated excesses and covariance — each case names its arithmetic. The end-to-end cases
use mechanisms whose lag structure is known in closed form (a window-long offset adds μ² to
every lag; an AR(1) with coefficient φ has lag-k autocovariance φ^k; a pure variance change has
none), run through the real feature map and the real Test-B entry point, with effect sizes whose
expected contrast sits at least 4 standard errors from the threshold. On the seeds used, measured
after the cases were written: contrast z = +8.6 for the push and −5.5 for the AR(0.2); lag-1
z = −0.0 for the variance change, against a gate of 1.96 — whose ratio γ̂_2/γ̂_1 reads 7.1, the
reason the reading never uses the ratio.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.paths.features import subpath_expected_signature
from gcpsig.supervised.lag_structure import (
    LAG_DECAY_THRESHOLD,
    LAG_RESOLUTION_Z,
    LagStructure,
    classify_lag_structure,
    lag_contrast,
)
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features

from .conftest import SUB_FLOOR_TEST


def _result(
    gammas: tuple[float, ...], covariance: npt.NDArray[np.float64] | None = None
) -> TestBResult:
    n = len(gammas)
    cov = 0.01 * np.eye(n) if covariance is None else covariance
    shares = dict.fromkeys(range(1, 6), 0.2)
    return TestBResult(
        level_mmd_squared=shares,
        level_p_values=dict.fromkeys(shares, 1.0),
        level_p_values_unadjusted=dict.fromkeys(shares, 1.0),
        total_mmd_squared=1.0,
        level_share=shares,
        level_share_unscaled=shares,
        level_mmd_squared_odd=dict.fromkeys(shares, 0.0),
        odd_share=0.0,
        odd_share_unscaled=0.0,
        level2_contemporaneous_excess=0.0,
        level2_persistent_excess=0.0,
        persistence_share=0.0,
        lag_excess=dict(enumerate(gammas)),
        lag_excess_covariance=cov,
        lag_decay_ratio=gammas[2] / gammas[1] if n >= 3 and gammas[1] else float("nan"),
        permutation_distribution_max=np.zeros(1),
        B=1,
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        n_event_paths=2,
        n_baseline_paths=2,
    )


class TestDecisionTable:
    """Cases at covariance 0.01·I unless stated: SE(γ̂_1) = 0.1, SE(d) = √(0.01 + 0.25·0.01)."""

    def test_the_constants_are_the_ones_the_design_note_fixes(self) -> None:
        assert (LAG_DECAY_THRESHOLD, LAG_RESOLUTION_Z) == (0.5, 1.96)

    def test_a_flat_persistent_part_reads_flat(self) -> None:
        # γ̂_1/SE = 10; d = 0.9 − 0.5 = 0.4, SE(d) = 0.1118, z = 3.58.
        assert classify_lag_structure(_result((0.0, 1.0, 0.9))) is LagStructure.FLAT

    def test_a_decaying_persistent_part_reads_decaying(self) -> None:
        # d = 0.1 − 0.5 = −0.4, z = −3.58.
        assert classify_lag_structure(_result((0.0, 1.0, 0.1))) is LagStructure.DECAYING

    def test_a_contrast_inside_its_interval_is_unresolved(self) -> None:
        # d = 0.6 − 0.5 = 0.1, z = 0.89.
        assert classify_lag_structure(_result((0.0, 1.0, 0.6))) is LagStructure.UNRESOLVED

    @pytest.mark.parametrize("gamma1", [0.1, 0.0, -1.0])
    def test_no_resolved_lag_one_excess_is_unresolved(self, gamma1: float) -> None:
        # γ̂_1/SE = 1, 0, −10: nothing persists to read, however the contrast falls.
        assert classify_lag_structure(_result((0.0, gamma1, -5.0))) is LagStructure.UNRESOLVED

    def test_both_resolutions_are_strict(self) -> None:
        """At zero covariance both thresholds are exactly 0, so the boundary is exact in floats.

        (A boundary at 1.96·SE with SE ≠ 0 cannot be hit exactly: 1.96·0.1 rounds above 0.196,
        and a test written that way passed with ``>=`` in place of ``>`` — mutation-checked.)
        """
        zero = np.zeros((3, 3))
        # γ̂_1 = 0 = 1.96·0: not resolved, however large the contrast.
        assert classify_lag_structure(_result((0.0, 0.0, 1.0), zero)) is LagStructure.UNRESOLVED
        # γ̂_1 resolved, d = 1.0 − ½·2.0 = 0 = 1.96·0 exactly: not resolved either way.
        assert classify_lag_structure(_result((0.0, 2.0, 1.0), zero)) is LagStructure.UNRESOLVED
        # Just off the boundary on each side, the same zero error resolves it.
        assert classify_lag_structure(_result((0.0, 2.0, 1.5), zero)) is LagStructure.FLAT
        assert classify_lag_structure(_result((0.0, 2.0, 0.5), zero)) is LagStructure.DECAYING

    def test_a_contrast_just_inside_its_interval_is_unresolved(self) -> None:
        se_d = float(np.sqrt(0.01 + 0.25 * 0.01))
        gamma2 = 0.5 * 1.0 + LAG_RESOLUTION_Z * se_d
        contrast, se = lag_contrast(_result((0.0, 1.0, gamma2)))
        assert contrast == pytest.approx(LAG_RESOLUTION_Z * se, rel=1e-12)
        assert classify_lag_structure(_result((0.0, 1.0, gamma2 - 1e-9))) is (
            LagStructure.UNRESOLVED
        )
        assert classify_lag_structure(_result((0.0, 1.0, gamma2 + 1e-9))) is LagStructure.FLAT

    def test_the_contrast_error_uses_the_covariance(self) -> None:
        """Var(d) = V22 + ¼V11 − C12. With C12 = 0.009: SE 0.0592, z = 3.38 → flat. Read off the
        diagonal alone, SE 0.1118, z = 1.79 → unresolved. A push moves every lag together, so
        the covariance is real, and dropping it changes the reading."""
        correlated = np.array([[0.01, 0.0, 0.0], [0.0, 0.01, 0.009], [0.0, 0.009, 0.01]])
        assert classify_lag_structure(_result((0.0, 1.0, 0.7), correlated)) is LagStructure.FLAT
        assert classify_lag_structure(_result((0.0, 1.0, 0.7))) is LagStructure.UNRESOLVED


class TestRefusals:
    """Refused, not read as UNRESOLVED: every comparison against nan is false."""

    def test_no_readout(self) -> None:
        with pytest.raises(ValueError):
            classify_lag_structure(_result((), np.empty((0, 0))))

    def test_too_few_lags(self) -> None:
        with pytest.raises(ValueError):
            classify_lag_structure(_result((0.0, 1.0)))

    @pytest.mark.parametrize("where", ["excess", "covariance"])
    def test_non_finite(self, where: str) -> None:
        gammas = (0.0, 1.0, float("nan") if where == "excess" else 0.5)
        cov = 0.01 * np.eye(3)
        if where == "covariance":
            cov[2, 2] = float("inf")
        with pytest.raises(ValueError):
            classify_lag_structure(_result(gammas, cov))
        with pytest.raises(ValueError):
            lag_contrast(_result(gammas, cov))

    def test_a_covariance_of_the_wrong_shape(self) -> None:
        with pytest.raises(ValueError):
            classify_lag_structure(_result((0.0, 1.0, 0.9), 0.01 * np.eye(2)))

    @pytest.mark.parametrize("lag", [0, 1, 2])
    def test_a_negative_variance_at_any_lag(self, lag: int) -> None:
        """Read as zero until 2026-12-15, so the excess or the contrast was certain. The same
        readout reads ``flat`` on 0.01·I."""
        assert classify_lag_structure(_result((0.0, 1.0, 1.0))) is LagStructure.FLAT
        cov = 0.01 * np.eye(3)
        cov[lag, lag] = -0.01
        for read in (classify_lag_structure, lag_contrast):
            with pytest.raises(ValueError):
                read(_result((0.0, 1.0, 1.0), cov))

    @pytest.mark.parametrize("gamma1", [1.0, 0.0])
    def test_a_covariance_that_gives_the_contrast_a_negative_variance(self, gamma1: float) -> None:
        """No matrix of covariances has |c₁₂| > √(c₁₁c₂₂). By hand at 0.01 on the diagonal and
        c₁₂ = 0.02: Var(d) = 0.01 + 0.25·0.01 − 0.02 = −0.0075. Refused whether or not γ̂₁ is
        resolved, the second case being read before the contrast is."""
        cov = 0.01 * np.eye(3)
        cov[1, 2] = cov[2, 1] = 0.02
        for read in (classify_lag_structure, lag_contrast):
            with pytest.raises(ValueError):
                read(_result((0.0, gamma1, 1.0), cov))

    def test_a_contrast_variance_that_rounds_below_zero_reads_as_zero(self) -> None:
        """Two lags that move together exactly, lag 2 at half lag 1, leave d without variance:
        C = v·vᵀ with v = (0, 2a, a), Var(d) = (a − 2a/2)² = 0. One ulp on c₁₂ puts it just below
        zero, which is rounding and not a refusal. The case is asserted to lie below zero first."""
        a = 0.1
        cov = np.outer([0.0, 2 * a, a], [0.0, 2 * a, a])
        cov[1, 2] = cov[2, 1] = np.nextafter(cov[1, 2], 1.0)
        weights = np.array([0.0, -0.5, 1.0])
        assert -1e-15 < float(weights @ cov @ weights) < 0.0
        contrast, se = lag_contrast(_result((0.0, 1.0, 1.0), cov))
        assert (contrast, se) == (0.5, 0.0)


def _features(series: list[npt.NDArray[np.float64]]) -> npt.NDArray[np.float64]:
    return np.vstack([subpath_expected_signature(z, tau=3, depth=5) for z in series])


def _ar(rng: np.random.Generator, phi: float, n: int) -> npt.NDArray[np.float64]:
    """Unit-variance stationary AR(1)."""
    out = np.empty(n)
    out[0] = rng.standard_normal()
    innovations = np.sqrt(1.0 - phi * phi) * rng.standard_normal(n)
    for t in range(1, n):
        out[t] = phi * out[t - 1] + innovations[t]
    return out


def _read(
    event: list[npt.NDArray[np.float64]], baseline: list[npt.NDArray[np.float64]]
) -> LagStructure:
    res = run_test_b_on_features(
        _features(event),
        _features(baseline),
        depth=5,
        T_seconds=300,
        c_phi=0.5,
        B=1,
        seed=0,
        exploratory_reason=SUB_FLOOR_TEST,
        tau=3,
    )
    return classify_lag_structure(res)


class TestThroughTheEntryPoint:
    """Mechanisms of known lag structure, through the feature map and Test B.

    Window counts and sizes: 100 event and 100 baseline windows of 300 s, so SE(γ̂_1) ≈ 0.010 and
    SE(d) ≈ 0.015 under the null. Expected contrasts: a mixed push of ±0.5 has d = +0.125
    (≈ 8 SE); an AR(0.2) has d = 0.04 − 0.10 = −0.06 (≈ 4 SE); a variance change has γ_1 = 0.
    """

    def test_a_mixed_push_reads_flat(self) -> None:
        rng = np.random.default_rng(20260918)
        event = [rng.standard_normal(300) + (0.5 if i % 2 else -0.5) for i in range(100)]
        baseline = [rng.standard_normal(300) for _ in range(100)]
        assert _read(event, baseline) is LagStructure.FLAT

    def test_temporal_correlation_on_the_second_scale_reads_decaying(self) -> None:
        rng = np.random.default_rng(20260919)
        event = [_ar(rng, 0.2, 300) for _ in range(100)]
        baseline = [rng.standard_normal(300) for _ in range(100)]
        assert _read(event, baseline) is LagStructure.DECAYING

    def test_an_effect_fresh_each_second_has_nothing_to_read(self) -> None:
        rng = np.random.default_rng(20260920)
        event = [1.3 * rng.standard_normal(300) for _ in range(100)]
        baseline = [rng.standard_normal(300) for _ in range(100)]
        assert _read(event, baseline) is LagStructure.UNRESOLVED
