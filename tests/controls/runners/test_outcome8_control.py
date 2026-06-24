"""Tests for the §6.8(v) generator-(v) Outcome-8 positive-detection control.

Validates, on the M_b Phase-5 primary (amendments 2026-06-24/25), the Outcome-8
conjunction and the {1, 6, 8} discrimination: the detection pole (Phase 5 detects
(v)), the invisibility pole (Test A null on (v) — a clean window), the measured
discrimination structure (spectral identity (ii)≈(v)≫(iii); off-diagonal sign
+for(ii)/−for(v)), and the routing (ii)→1, (iii)→6, (v)→8.
"""

from __future__ import annotations

import pytest

from gcpsig.controls.runners.power_sweep import (
    Outcome8ControlResult,
    run_outcome8_control,
)


@pytest.mark.slow
def test_outcome8_control_conjunction_and_discrimination() -> None:
    r = run_outcome8_control(
        rho_grid=(0.05, 0.1, 0.2),
        discrimination_rho=0.1,
        variance_scale=2.0,
        n_simulations_per_cell=16,
        B=150,
        n_event_paths=16,
        n_baseline_paths=16,
        n_eggs_per_window=12,
        seed=99,
    )
    assert isinstance(r, Outcome8ControlResult)
    # Overall conjunction + discrimination pass on the M_b primary.
    assert r.passed
    assert r.conjunction_passed
    assert r.discrimination_passed
    assert r.failure_reason is None

    # Detection pole: Phase 5 detects (v) (joint power high across the grid).
    assert all(p >= 0.8 for p in r.phase5_power_grid.values())
    # Invisibility pole + a clean detection window.
    assert r.window_nonempty
    assert r.detection_window[0] is not None
    assert r.aggregate_invisible_passed

    # The measured discrimination structure (amendment 2026-06-25): all three
    # M_b summaries detect (v), but the spectral effect is identical for (ii)/(v)
    # and absent for (iii), while the off-diagonal effect is oppositely signed.
    assert r.spectral_identity_passed
    assert r.offdiag_sign_passed
    eff = r.per_summary_effects
    assert eff["sign_balanced"]["spectral_radius"] > 0.3
    assert eff["inter_egg_correlation"]["spectral_radius"] > 0.3
    assert abs(eff["variance_inflation"]["spectral_radius"]) < 0.3
    assert eff["inter_egg_correlation"]["offdiagonal_mean"] > 0.0
    assert eff["sign_balanced"]["offdiagonal_mean"] < 0.0

    # The {1, 6, 8} routing, and the (visibility, structure) signature behind it.
    assert r.discrimination_routes == {
        "inter_egg_correlation": 1,
        "variance_inflation": 6,
        "sign_balanced": 8,
    }
    assert r.discrimination["sign_balanced"]["aggregate_variance_ratio"] < 1.05
    assert r.discrimination["inter_egg_correlation"]["aggregate_variance_ratio"] > 1.5
    assert r.discrimination["variance_inflation"]["aggregate_variance_ratio"] > 1.5


@pytest.mark.slow
def test_outcome8_control_deterministic() -> None:
    a = run_outcome8_control(
        rho_grid=(0.1, 0.2),
        discrimination_rho=0.1,
        n_simulations_per_cell=4,
        B=80,
        n_event_paths=12,
        n_baseline_paths=12,
        n_eggs_per_window=10,
        seed=7,
    )
    b = run_outcome8_control(
        rho_grid=(0.1, 0.2),
        discrimination_rho=0.1,
        n_simulations_per_cell=4,
        B=80,
        n_event_paths=12,
        n_baseline_paths=12,
        n_eggs_per_window=10,
        seed=7,
    )
    assert a.per_summary_effects == b.per_summary_effects
    assert a.discrimination == b.discrimination
    assert a.phase5_power_grid == b.phase5_power_grid
    assert a.aggregate_typeI_grid == b.aggregate_typeI_grid


def test_outcome8_control_rejects_discrimination_rho_outside_grid() -> None:
    with pytest.raises(ValueError, match="discrimination_rho"):
        run_outcome8_control(rho_grid=(0.1, 0.2), discrimination_rho=0.3, B=100)
