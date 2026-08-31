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
from gcpsig.mmd.permutation import ProtocolViolationError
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


#: Every ``run_phase5`` call here is below the pre-registered ``B_PREREG`` floor, which
#: `require_prereg_permutations` requires be declared rather than passed silently (wired into
#: Phase 5 on 2026-08-27; §6.7 had specified B = 10,000 and nothing enforced it). Unit tests
#: are exactly the legitimate sub-floor case the reason string exists to make visible.
_SUB_FLOOR = "unit test — structure and determinism, not a reported verdict"

#: The battery reads REJECT/NO-REJECT decisions from the §6.8 generators, not p-value
#: magnitudes, and runs at B = _B for wall-clock. Named separately from `_SUB_FLOOR` so the
#: two reasons cannot be conflated by a later edit.
_SUB_FLOOR_BATTERY = "unit test — generator discrimination battery, decisions not magnitudes"


class TestStructure:
    def test_reports_all_fields(self) -> None:
        events = _windows(BinomialNullGenerator(), 4, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 5, seed0=900, n_seconds=120)
        result = run_phase5(events, baselines, B=200, seed=1, exploratory_reason=_SUB_FLOOR)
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
        result = run_phase5(
            events, baselines, depth=4, B=100, seed=1, exploratory_reason=_SUB_FLOOR
        )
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
        a = run_phase5(events, baselines, B=200, seed=7, exploratory_reason=_SUB_FLOOR)
        b = run_phase5(events, baselines, B=200, seed=7, exploratory_reason=_SUB_FLOOR)
        assert a.primary_p_values == b.primary_p_values
        assert a.second_moment.result.p_value == b.second_moment.result.p_value

    def test_too_few_windows_rejected(self) -> None:
        one = _windows(BinomialNullGenerator(), 1, seed0=10, n_seconds=120)
        many = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ValueError, match="≥2 event and ≥2 baseline"):
            run_phase5(one, many, B=100, exploratory_reason=_SUB_FLOOR)

    def test_invalid_b_rejected(self) -> None:
        """``B = 0`` must be rejected by the ``B < 1`` guard, not by the floor guard.

        Two guards now stand in front of this call and ``ProtocolViolationError`` subclasses
        ``ValueError``, so a bare ``pytest.raises(ValueError)`` on ``B=0`` passes whichever
        one fires — ``docs/testing_instructions.md`` §2.6. Declaring the sub-floor reason
        disarms the floor guard so this test reaches the one it is named for, and the
        assertion below pins the type as well as which guard it came from.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ValueError) as excinfo:
            run_phase5(events, baselines, B=0, exploratory_reason=_SUB_FLOOR)
        assert not isinstance(excinfo.value, ProtocolViolationError)

    def test_sub_floor_b_is_rejected_without_a_reason(self) -> None:
        """The §6.7 floor itself: a production-shaped call at B = 200 must not run.

        This is the guard F2 found missing. §6.7 specifies "the same MMD framework
        (B = 10,000 permutations)"; before 2026-08-27 Phase 5 checked only ``B >= 1``, so a
        reported cross-egg verdict could be computed at B = 200 with its achievable p-value
        floored at 1/201 and nothing would object.
        """
        events = _windows(BinomialNullGenerator(), 3, seed0=10, n_seconds=120)
        baselines = _windows(BinomialNullGenerator(), 3, seed0=900, n_seconds=120)
        with pytest.raises(ProtocolViolationError):
            run_phase5(events, baselines, B=200, seed=1)


# ---------------------------------------------------------------------------
# Discrimination battery (slow): the §6.8 generators through Phase 5
# ---------------------------------------------------------------------------

_T = 600
_N_EV = 16
_N_BL = 20
_B = 1000
_ALPHA = 0.05  # "does not reject" = p > _ALPHA; "rejects" = p < _ALPHA

# The joint RBF on the M_b triple is the primary verdict; the three per-summary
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
        # (ii): genuine inter-egg correlation -> M_b primary rejects (Outcome 1).
        events = _windows(InterEggCorrelationGenerator(rho=0.7), _N_EV, seed0=2000, n_seconds=_T)
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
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
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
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
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
        assert result.offdiagonal_mean.headline.p_value > _ALPHA  # no inter-egg correlation
        assert result.second_moment.result.p_value < _ALPHA  # D⁽²⁾ detects the variance coupling

    def test_null_control_does_not_reject(self) -> None:
        # Null vs null (the pseudorandom / shuffled-event control essence):
        # the primary verdict and the second-moment do not reject.
        events = _windows(BinomialNullGenerator(), _N_EV, seed0=8000, n_seconds=_T)
        result = run_phase5(
            events, _baseline_windows(), B=_B, seed=42, exploratory_reason=_SUB_FLOOR_BATTERY
        )
        assert result.joint_headline.p_value > _ALPHA
        assert result.second_moment.result.p_value > _ALPHA
