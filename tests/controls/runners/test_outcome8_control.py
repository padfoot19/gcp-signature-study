"""Tests for the §6.8(v) generator-(v) Outcome-8 positive-detection control.

Validates, on the M_b Phase-5 primary (amendments 2026-06-24/25), the Outcome-8
conjunction and the {1, 6, 8} discrimination: the detection pole (Phase 5 detects
(v)), the invisibility pole (Test A null on (v) — a clean window), the measured
discrimination structure (spectral identity (ii)≈(v)≫(iii); off-diagonal sign
+for(ii)/−for(v)), and the routing (ii)→1, (iii)→6, (v)→8.
"""

from __future__ import annotations

from typing import Any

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


class TestOutcome8ControlGuardBoundaries:
    """The geometry guards, from the side that locates them.

    Only ``discrimination_rho`` had a rejection test, and the two runs that exercise
    the rest are ``@pytest.mark.slow`` and pass comfortably legal geometries — so the
    sample-size floors and the ``alpha``/``target_power`` ranges could each move by one
    and nothing would notice. The guards run in declaration order, so a value that is
    legal for the guard under test is shown legal by the call reaching the *next* guard
    and failing there: that separates "this guard accepted it" from "the whole call
    happened to succeed", without paying for a run.
    """

    @staticmethod
    def _run(**over: Any) -> Outcome8ControlResult:
        """A one-rho, one-simulation call with only the guard's operand varied."""
        kwargs: dict[str, Any] = {
            "rho_grid": (0.1,),
            "discrimination_rho": 0.1,
            "depth": 4,
            "T_seconds": 30,
            "B": 10,
            "n_simulations_per_cell": 1,
        }
        kwargs.update(over)
        return run_outcome8_control(**kwargs)

    def test_each_path_count_is_checked_independently(self) -> None:
        """Under ``and`` a singleton sample passes whenever the other side is fine."""
        for ev, bl in ((1, 8), (8, 1)):
            with pytest.raises(ValueError, match="n_event_paths and n_baseline_paths"):
                self._run(n_event_paths=ev, n_baseline_paths=bl, n_eggs_per_window=1)

    def test_two_paths_a_side_is_the_smallest_legal_sample(self) -> None:
        """``>= 2`` tightened to ``> 2`` refuses the minimum the unbiased MMD² needs."""
        with pytest.raises(ValueError, match="n_eggs_per_window"):
            self._run(n_event_paths=2, n_baseline_paths=2, n_eggs_per_window=1)

    def test_one_egg_cannot_carry_inter_egg_structure(self) -> None:
        """``n_eggs_per_window >= 2`` loosened to ``>= 1`` admits a network of one egg,
        for which every inter-egg summary this control measures is undefined."""
        with pytest.raises(ValueError, match="n_eggs_per_window"):
            self._run(n_event_paths=4, n_baseline_paths=4, n_eggs_per_window=1, alpha_rejection=1.5)

    def test_alpha_just_above_one_is_rejected(self) -> None:
        """``alpha_rejection < 1.0``: an out-of-range 1.5 does not locate the bound.

        A ceiling that had loosened to 1.1 still refuses 1.5, so the tightest value on
        the wrong side is the one that has to be tried. ``target_power`` is inclusive at
        1.0 by contrast — "every replicate rejects" is a legal, if strict, target — and
        the two bounds are checked in the same expression, so both are pinned here.
        """
        for out_of_range in ({"alpha_rejection": 1.05}, {"target_power": 1.05}):
            with pytest.raises(ValueError, match="alpha_rejection"):
                self._run(n_event_paths=4, n_baseline_paths=4, n_eggs_per_window=4, **out_of_range)

    def test_a_curve_reaching_the_target_exactly_confirms(self) -> None:
        """``phase5_power[r] >= target_power`` — the confirming rho at equality.

        Power lives on the ``k / n_simulations`` lattice, so equality with the target is
        not a contrived input: at ``target_power = 1.0`` — the strictest legal target,
        "every replicate rejects" — a curve that reaches full power sits exactly on it.
        Under ``>`` no rho could ever confirm at that target, and the invisibility pole,
        the per-summary breakdown and the conjunction verdict are all read *at* the
        confirming rho, so the control would silently stop having one.
        """
        r = run_outcome8_control(
            rho_grid=(0.5,),
            discrimination_rho=0.5,
            n_simulations_per_cell=1,
            B=60,
            n_event_paths=8,
            n_baseline_paths=8,
            n_eggs_per_window=10,
            depth=4,
            T_seconds=60,
            target_power=1.0,
            seed=3,
        )
        assert r.phase5_power_grid[0.5] == 1.0, "fixture must sit exactly on the target"
        assert r.confirming_rho == 0.5
        assert r.per_summary_at_confirming, "the per-summary breakdown is read at that rho"
