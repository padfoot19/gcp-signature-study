"""Tests for ``gcpsig.network.phase5`` — the Phase 5 runner and its battery.

Two layers:

* **Structure / determinism / validation** — fast, small windows, low ``B``.
* **Discrimination battery** (``@pytest.mark.slow``) — pushes the §6.8
  generators through the runner on faithful in-memory windows and asserts the
  §6.7 behaviour on the M_b primary (per-second cross-egg correlation matrix,
  amendment 2026-06-24): (ii) inter-egg correlation REJECTS the primary
  (Outcome 1), (iii) individual-variance inflation leaves the primary NULL and
  the D⁽²⁾ second-moment NULL (Outcome 6 + the (iv)-vs-(iii) discrimination),
  (iv) shared volatility leaves the primary NULL but D⁽²⁾ REJECTS (Outcome 8's
  nonlinear branch), and a null-vs-null control does not reject.
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pytest

from gcpsig.controls.synthetic import (
    BinomialNullGenerator,
    InterEggCorrelationGenerator,
    SharedVolatilityGenerator,
    TrialSumGenerator,
    VarianceInflationGenerator,
)
from gcpsig.network.phase5 import Phase5Result, SummaryTest, run_phase5
from gcpsig.paths.window import Window

_DT = datetime(2000, 1, 1, tzinfo=timezone.utc)


def _windows(
    generator: TrialSumGenerator,
    n_windows: int,
    *,
    seed0: int,
    n_seconds: int,
    n_eggs: int = 6,
) -> list[Window]:
    """Build ``n_windows`` in-memory windows from a generator (distinct seeds)."""
    out: list[Window] = []
    for k in range(n_windows):
        trial_sums = generator.generate(n_seconds, n_eggs, seed=seed0 + k)
        out.append(
            Window(
                t_start=_DT,
                duration_seconds=n_seconds,
                egg_ids=tuple(range(1, n_eggs + 1)),
                trial_sums=trial_sums,
                valid_mask=np.ones((n_seconds, n_eggs), dtype=bool),
            )
        )
    return out


# ---------------------------------------------------------------------------
# Structure / determinism / validation (fast)
# ---------------------------------------------------------------------------


class TestStructure:
    def test_reports_all_fields(self) -> None:
        events = _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 5, seed0=900, n_seconds=120)
        result = run_phase5(events, baselines, B=200, seed=1)
        assert isinstance(result, Phase5Result)
        assert result.depth == 5
        assert result.B == 200
        assert result.n_event_windows == 4
        assert result.n_baseline_windows == 5
        # Four primary p-values, all valid probabilities.
        pv = result.primary_p_values
        assert set(pv) == {"offdiagonal_mean", "spectral_radius", "participation_ratio", "joint"}
        assert all(0.0 < p <= 1.0 for p in pv.values())
        # Second-moment (iv) test present and valid.
        assert 0.0 < result.second_moment.result.p_value <= 1.0
        # Per-summary tests expose both kernels and the directional means.
        for summary in (
            result.offdiagonal_mean,
            result.spectral_radius,
            result.participation_ratio,
        ):
            assert isinstance(summary, SummaryTest)
            assert summary.headline.B == 200
            assert summary.robustness.B == 200
        # 1/IPR diagnostic in [1, N].
        assert 1.0 <= result.diagnostics.event_inverse_participation <= 6.0

    def test_depth_is_accepted_but_ignored(self) -> None:
        # depth is retained for call-site compatibility but ignored — the M_b
        # primary and D⁽²⁾ are level-free (amendment 2026-06-24); it is echoed.
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        result = run_phase5(events, baselines, depth=4, B=100, seed=1)
        assert result.depth == 4
        assert set(result.primary_p_values) == {
            "offdiagonal_mean",
            "spectral_radius",
            "participation_ratio",
            "joint",
        }

    def test_determinism_under_seed(self) -> None:
        events = _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 4, seed0=900, n_seconds=120)
        a = run_phase5(events, baselines, B=200, seed=7)
        b = run_phase5(events, baselines, B=200, seed=7)
        assert a.primary_p_values == b.primary_p_values
        assert a.second_moment.result.p_value == b.second_moment.result.p_value

    def test_too_few_windows_rejected(self) -> None:
        one = _windows(BinomialNullGenerator(), 1, seed0=10, n_seconds=120)
        many = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ValueError, match="≥2 event and ≥2 baseline"):
            run_phase5(one, many, B=100)

    def test_invalid_b_rejected(self) -> None:
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ValueError, match="B must be"):
            run_phase5(events, baselines, B=0)


# ---------------------------------------------------------------------------
# Discrimination battery (slow): the §6.8 generators through Phase 5
# ---------------------------------------------------------------------------

_T = 600
_N_EV = 16
_N_BL = 20
_B = 1000
_ALPHA = 0.05  # "does not reject" = p > _ALPHA; "rejects" = p < _ALPHA

# The joint RBF on the C⁽¹⁾ triple is the primary verdict; the three per-summary
# coordinates are its decomposition, and any one can marginally fluctuate under
# the null (e.g. (iii)'s off-diagonal coordinate). Assertions are therefore on
# the verdict that each scenario is about: the joint for the relational
# rejection/null, the off-diagonal (correlation) coordinate for (iv)'s
# "no linear correlation", and D⁽²⁾ for the second-moment side.


def _baseline_windows() -> list[Window]:
    return _windows(BinomialNullGenerator(), _N_BL, seed0=500, n_seconds=_T)


@pytest.mark.slow
class TestDiscriminationBattery:
    def test_inter_egg_correlation_rejects_primary(self) -> None:
        # (ii): genuine inter-egg correlation -> C⁽¹⁾ primary rejects (Outcome 1).
        events = _windows(InterEggCorrelationGenerator(rho=0.7), _N_EV, seed0=2000, n_seconds=_T)
        result = run_phase5(events, _baseline_windows(), B=_B, seed=42)
        assert result.offdiagonal_mean.headline.p_value < _ALPHA
        assert result.joint_headline.p_value < _ALPHA
        # The off-diagonal mean rises under correlation (direction read off the means).
        assert result.offdiagonal_mean.event_mean > result.offdiagonal_mean.baseline_mean

    def test_variance_inflation_leaves_primary_and_second_moment_null(self) -> None:
        # (iii): individual-variance inflation -> primary verdict NULL (Outcome 6)
        # AND D⁽²⁾ NULL (the (iv)-vs-(iii) discrimination — D⁽²⁾ is blind to (iii)).
        events = _windows(
            VarianceInflationGenerator(variance_scale=3.0), _N_EV, seed0=3000, n_seconds=_T
        )
        result = run_phase5(events, _baseline_windows(), B=_B, seed=42)
        assert result.joint_headline.p_value > _ALPHA  # primary verdict does not reject
        assert result.second_moment.result.p_value > _ALPHA  # D⁽²⁾ blind to (iii)

    def test_shared_volatility_null_correlation_but_second_moment_rejects(self) -> None:
        # (iv): shared volatility -> no inter-egg CORRELATION (off-diagonal null)
        # but D⁽²⁾ REJECTS (Outcome 8's nonlinear branch). The omnibus joint RBF
        # may itself flag (iv)'s spectral fingerprint (by design — def-3), so the
        # "(iv) has no linear correlation" claim is asserted on the off-diagonal
        # coordinate, and the detection on D⁽²⁾.
        events = _windows(
            SharedVolatilityGenerator(sigma_log_sd=0.8), _N_EV, seed0=4000, n_seconds=_T
        )
        result = run_phase5(events, _baseline_windows(), B=_B, seed=42)
        assert result.offdiagonal_mean.headline.p_value > _ALPHA  # no inter-egg correlation
        assert result.second_moment.result.p_value < _ALPHA  # D⁽²⁾ detects the variance coupling

    def test_null_control_does_not_reject(self) -> None:
        # Null vs null (the pseudorandom / shuffled-event control essence):
        # the primary verdict and the second-moment do not reject.
        events = _windows(BinomialNullGenerator(), _N_EV, seed0=8000, n_seconds=_T)
        result = run_phase5(events, _baseline_windows(), B=_B, seed=42)
        assert result.joint_headline.p_value > _ALPHA
        assert result.second_moment.result.p_value > _ALPHA
