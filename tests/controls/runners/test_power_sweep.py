"""Tests for :mod:`gcpsig.controls.runners.power_sweep`."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

import pytest

from gcpsig.controls.runners.power_sweep import (
    DEFAULT_C_GRID,
    DEFAULT_INJECTION,
    DEFAULT_MAGNITUDE_GRID,
    PowerSweepResult,
    _check_synthetic_injection,
    _compute_effect_size_threshold,
    _interp_threshold_crossing,
    _run_cell,
    _run_phase5_cell,
    _se_of_difference,
    _select_c_with_tie_break,
    run_power_sweep,
    write_power_sweep_verdict,
)

# ---------------------------------------------------------------------------
# §9.1 selection logic on constructed deterministic grids
# ---------------------------------------------------------------------------


class TestStandardErrorOfTheDifference:
    """The width of the §9.1 tie band, checked against its closed form.

    `_se_of_difference` had no test of its own. It is not an internal detail: it sets
    how wide the 2-SE band around the argmax is, and therefore which ``c`` values count
    as tied — and the tie rule returns the *smallest* tied ``c``, so the band's width
    decides the selected φ-scaling parameter that gets locked into
    ``configs/registered.yaml``. All three of its square roots could be deleted without
    a single test failing.

    The expected values here are computed from the binomial form in the docstring, not
    recorded from a run.
    """

    def test_matches_the_binomial_closed_form(self) -> None:
        # p = 0.5, n = 100: each SE is sqrt(0.25/100) = 0.05, well above the floor.
        assert _se_of_difference(0.5, 0.5, 100) == pytest.approx(0.05 * math.sqrt(2.0))
        # Asymmetric: sqrt(0.25/100) = 0.05 against sqrt(0.16/100) = 0.04.
        assert _se_of_difference(0.5, 0.8, 100) == pytest.approx(math.hypot(0.05, 0.04))

    def test_the_floor_is_one_rejection_at_n(self) -> None:
        """At p̂ ∈ {0, 1} the binomial SE is zero and the floor must take over.

        The floor is written ``sqrt(1 / n²)`` rather than ``1 / n`` — the same value, but
        the square root is what the mutation deletes, turning a floor of 1/100 into one
        of 1/10000 and making two saturated estimates look a hundred times more
        distinguishable than the harness can actually resolve.
        """
        assert _se_of_difference(1.0, 1.0, 100) == pytest.approx((1.0 / 100.0) * math.sqrt(2.0))
        assert _se_of_difference(0.0, 1.0, 50) == pytest.approx((1.0 / 50.0) * math.sqrt(2.0))

    def test_the_band_width_decides_the_tie_set(self) -> None:
        """The consequence: a wrong SE selects a different pre-registered ``c``.

        At n = 200 with the argmax at 0.80, the analytic 2-SE band reaches to roughly
        0.717 — so 0.75 is inside it and 0.65 is not. Without the square roots the band
        collapses to the floor and both drop out, changing the selected ``c`` from 1.0
        to 2.0.
        """
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.04, 2.0: 0.04},
            power_at_selection_delta={1.0: 0.75, 1.5: 0.65, 2.0: 0.80},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert reason is None
        assert tie_set == (1.0, 2.0), "0.75 is within 2 SE of 0.80; 0.65 is not"
        assert selected == 1.0


class TestSelectionLogic:
    def test_unambiguous_argmax(self) -> None:
        # c=2.0 has power 0.90 well above the others. Type-I OK for all.
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0, 3.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.05, 2.0: 0.04, 3.0: 0.03},
            power_at_selection_delta={1.0: 0.40, 1.5: 0.50, 2.0: 0.90, 3.0: 0.55},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert selected == 2.0
        assert reason is None
        assert tie_set == (2.0,)

    def test_all_fail_type_i(self) -> None:
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 2.0),
            type_i_by_c={1.0: 0.08, 2.0: 0.12},
            power_at_selection_delta={1.0: 0.90, 2.0: 0.95},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert selected is None
        assert reason is not None
        assert "Type-I" in reason
        assert tie_set == ()

    def test_tie_break_picks_smallest_c(self) -> None:
        # c=1.0 and c=2.0 effectively tied at 0.80 (within MC noise at n=200,
        # SE ≈ 0.028; 2 SE ≈ 0.057). c=1.5 sits between but is more central.
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0, 3.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.05, 2.0: 0.04, 3.0: 0.04},
            power_at_selection_delta={1.0: 0.80, 1.5: 0.78, 2.0: 0.81, 3.0: 0.40},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert reason is None
        # The argmax is 2.0 (0.81). 1.0 (0.80) and 1.5 (0.78) are within
        # 2 SE of it; 3.0 (0.40) is not. Tied set is {1.0, 1.5, 2.0}.
        assert selected == 1.0
        assert tie_set == (1.0, 1.5, 2.0)

    def test_some_c_fail_type_i(self) -> None:
        # c=3.0 has the highest power but violates Type-I; selection
        # must drop it and pick the next-best surviving c.
        selected, reason, tie_set = _select_c_with_tie_break(
            c_grid=(1.0, 1.5, 2.0, 3.0),
            type_i_by_c={1.0: 0.04, 1.5: 0.05, 2.0: 0.04, 3.0: 0.10},
            power_at_selection_delta={1.0: 0.40, 1.5: 0.55, 2.0: 0.85, 3.0: 0.99},
            n_simulations_per_cell=200,
            alpha_type_i=0.05,
        )
        assert reason is None
        assert selected == 2.0
        assert 3.0 not in tie_set


# ---------------------------------------------------------------------------
# §9.2 effect-size threshold
# ---------------------------------------------------------------------------


class TestEffectSizeThreshold:
    def test_threshold_interpolated_between_grid_points(self) -> None:
        # Power crosses 0.80 between δ=0.1 (power 0.50) and δ=0.3 (power 0.95).
        # Linear interp: fraction = (0.80 - 0.50) / (0.95 - 0.50) = 0.667.
        # MMD² at δ=0.1 = 0.05, at δ=0.3 = 0.30 → threshold ≈ 0.05 + 0.667*0.25.
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.05, 0.20, 0.50, 0.95, 0.99],
            mean_mmds_at_c=[0.001, 0.01, 0.05, 0.30, 0.80],
            target_power=0.80,
        )
        assert threshold is not None
        assert reason is None
        expected = 0.05 + ((0.80 - 0.50) / (0.95 - 0.50)) * (0.30 - 0.05)
        assert math.isclose(threshold, expected, rel_tol=1e-9)

    def test_threshold_extrapolation_guard(self) -> None:
        # Power never reaches 0.80 in the grid.
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.04, 0.10, 0.30, 0.60, 0.70],
            mean_mmds_at_c=[0.001, 0.01, 0.05, 0.30, 0.80],
            target_power=0.80,
        )
        assert threshold is None
        assert reason is not None
        assert "never reaches" in reason

    def test_threshold_at_smallest_delta(self) -> None:
        # First grid point already above 0.80 — no interpolation.
        threshold, reason = _compute_effect_size_threshold(
            sorted_deltas=[0.1, 0.3],
            powers_at_c=[0.95, 0.99],
            mean_mmds_at_c=[0.05, 0.30],
            target_power=0.80,
        )
        assert threshold == 0.05
        assert reason is None


class TestInterpThresholdCrossing:
    """The interpolation itself, reached only through the callers above until now.

    `_compute_effect_size_threshold` exercises this indirectly on grids whose crossing
    sits comfortably between two points, so the endpoint conventions — what happens at
    a value *exactly* on target, and at the first grid point — were unconstrained.
    Expected values are computed by hand from the linear form, not recorded.
    """

    def test_interpolates_linearly_between_the_bracketing_points(self) -> None:
        # Crossing 0.25 between (1.0, 0.0) and (2.0, 1.0) sits a quarter of the way.
        assert _interp_threshold_crossing([1.0, 2.0], [0.0, 1.0], 0.25) == pytest.approx(1.25)
        # Asymmetric spacing: (10, 0.2) to (30, 0.6), target 0.5 → 3/4 of the way.
        assert _interp_threshold_crossing([10.0, 30.0], [0.2, 0.6], 0.5) == pytest.approx(25.0)

    def test_a_value_exactly_on_target_counts_as_reaching_it(self) -> None:
        # `y >= target`, so the second point lands the crossing exactly on its own x.
        assert _interp_threshold_crossing([1.0, 2.0], [0.0, 0.5], 0.5) == pytest.approx(2.0)

    def test_the_first_grid_point_is_returned_without_extrapolating(self) -> None:
        """Already above target at the floor: report the floor, never extrapolate below."""
        assert _interp_threshold_crossing([4.0, 8.0], [0.9, 0.95], 0.5) == 4.0

    def test_never_reaching_target_returns_none(self) -> None:
        assert _interp_threshold_crossing([1.0, 2.0, 3.0], [0.1, 0.2, 0.3], 0.9) is None

    # The `y == y_prev` guard can never fire: the loop returns at the *first* index
    # where `y >= target`, so every earlier point is strictly below it, giving
    # `y_prev < target <= y`. That also proves the division below it is never by zero.
    # The branch is dead, but the *condition* is still live — inverting it to `!=` makes
    # it always true and returns `x_prev` instead of interpolating, which the cases above
    # catch. Dead code and an untestable mutant are not the same thing.


# ---------------------------------------------------------------------------
# §6.8.3 synthetic-injection verdict
# ---------------------------------------------------------------------------


class TestSyntheticInjection:
    def test_passes_when_monotonic_and_powerful(self) -> None:
        passed, reason, monotonic, p_at = _check_synthetic_injection(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.05, 0.20, 0.50, 0.95, 0.99],
            monotonic_tolerance=0.05,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert passed is True
        assert reason is None
        assert monotonic is True
        assert p_at == 0.99

    def test_fails_when_not_monotonic(self) -> None:
        passed, reason, monotonic, _ = _check_synthetic_injection(
            sorted_deltas=[0.01, 0.05, 0.1, 0.3, 0.5],
            powers_at_c=[0.05, 0.60, 0.40, 0.30, 0.99],
            monotonic_tolerance=0.05,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert passed is False
        assert monotonic is False
        assert reason is not None
        assert "monotonic" in reason

    def test_fails_when_power_at_target_too_low(self) -> None:
        passed, reason, monotonic, p_at = _check_synthetic_injection(
            sorted_deltas=[0.01, 0.5],
            powers_at_c=[0.05, 0.60],
            monotonic_tolerance=0.05,
            target_delta_sigma=0.5,
            target_power=0.80,
        )
        assert passed is False
        assert monotonic is True
        assert reason is not None
        assert "target_power" in reason
        assert p_at == 0.60


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------


class TestRunPowerSweepValidation:
    def test_selection_magnitude_must_be_in_grid(self) -> None:
        with pytest.raises(ValueError, match="selection_magnitude"):
            run_power_sweep(
                c_grid=(1.0,),
                magnitude_grid=(0.05, 0.5),
                selection_magnitude=0.1,
                target_magnitude=0.5,
            )

    def test_empty_c_grid_rejected(self) -> None:
        with pytest.raises(ValueError, match="c_grid is empty"):
            run_power_sweep(c_grid=())

    def test_empty_magnitude_grid_rejected(self) -> None:
        with pytest.raises(ValueError, match="magnitude_grid is empty"):
            run_power_sweep(magnitude_grid=())

    def test_small_sample_sizes_rejected(self) -> None:
        with pytest.raises(ValueError, match=">= 2"):
            run_power_sweep(n_event_paths=1)

    def test_rho_out_of_range_rejected(self) -> None:
        # Under the default generator (ii), magnitudes are inter-egg ρ ∈ [0, 1).
        with pytest.raises(ValueError, match=r"\[0, 1\)"):
            run_power_sweep(
                c_grid=(1.0,),
                magnitude_grid=(0.1, 1.5),
                selection_magnitude=0.1,
                target_magnitude=0.1,
            )

    def test_invalid_injection_rejected(self) -> None:
        with pytest.raises(ValueError, match="injection must be"):
            run_power_sweep(injection="bogus")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# End-to-end small sweep (slow)
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestEndToEndSmallSweep:
    """A real run of the joint runner on a small grid.

    Marked slow: even with B=500 and 20 simulations per cell, each
    Test A call runs B+1 unbiased MMD² evaluations. To keep the test
    under a minute we additionally reduce ``T_seconds`` to the
    shortest locked window (60 s) and ``depth`` to 4 (smallest locked
    depth). The runner's logic does not depend on these choices.
    """

    def test_runs_end_to_end_and_rates_look_sensible(self) -> None:
        # Default injection is generator (ii) — inter-egg correlation. ρ = 0.7
        # inflates the network variance ~3.8× at N=5, which the network-path
        # Test A detects strongly (matching the ρ used in the Phase-5 battery).
        result = run_power_sweep(
            depth=4,
            T_seconds=60,
            c_grid=(1.0, 2.0),
            magnitude_grid=(0.0, 0.7),
            n_simulations_per_cell=12,
            B=400,
            n_event_paths=20,
            n_baseline_paths=20,
            selection_magnitude=0.7,
            target_magnitude=0.7,
            # The §9.1 Type-I constraint is unresolvable at the pre-reg 0.05 with
            # only 12 sims (1/12 ≈ 0.083 > 0.05 is well within MC noise of a
            # 0.05 true rate). Relax it here so selection succeeds — this test
            # validates wiring, not the production Type-I calibration.
            alpha_type_i=0.20,
            seed=20_260_513,
        )
        assert result.injection == "inter_egg_correlation"
        # Shape / coverage of the Phase-3 simulation grid.
        assert set(result.simulation_grid.keys()) == {
            (1.0, 0.0),
            (1.0, 0.7),
            (2.0, 0.0),
            (2.0, 0.7),
        }
        assert set(result.type_i_by_c.keys()) == {1.0, 2.0}
        for c in (1.0, 2.0):
            # ρ = 0 → null rejection rate (≤ 2× alpha target).
            assert result.simulation_grid[(c, 0.0)] <= 0.20, (
                f"c={c}: rho=0 rejection rate {result.simulation_grid[(c, 0.0)]} "
                "should be near alpha=0.05"
            )
            assert result.type_i_by_c[c] <= 0.25
            # ρ = 0.7 on n=20-vs-20 paths should reject most of the time.
            assert result.simulation_grid[(c, 0.7)] >= 0.50, (
                f"c={c}: rho=0.7 rejection rate {result.simulation_grid[(c, 0.7)]} should be high"
            )
        # §9.1 selection must succeed (Type-I is fine, power is high).
        assert result.selection_failed is False
        assert result.selected_c in (1.0, 2.0)
        assert set(result.mean_mmd_grid.keys()) == set(result.simulation_grid.keys())
        # --- Phase-5 arm (M_b primary, no c dimension) ---
        assert set(result.phase5_simulation_grid.keys()) == {0.0, 0.7}
        assert isinstance(result.phase5_injection_passed, bool)
        # ρ = 0.7 lifts the M_b off-diagonal, so the Phase-5 rejection rate
        # at ρ=0.7 should exceed the null cell at ρ=0.
        assert result.phase5_simulation_grid[0.7] >= result.phase5_simulation_grid[0.0]
        # Realistic-ρ power is recorded (not gated) for both arms.
        assert result.power_at_realistic_rho is not None
        assert 0.0 <= result.power_at_realistic_rho <= 1.0
        assert 0.0 <= result.phase5_power_at_realistic_rho <= 1.0
        # Echo round-trip.
        assert result.B == 400
        assert result.n_simulations_per_cell == 12


# ---------------------------------------------------------------------------
# The per-cell counting rules (the numbers every grid above is made of)
# ---------------------------------------------------------------------------


class TestCellRejectionCounting:
    """``_run_cell`` and ``_run_phase5_cell`` turn p-values into the rejection rates
    that every power grid, every Type-I column and every threshold crossing in this
    module is built from — and nothing read either rule back. The sweeps above assert
    that a strong injection has high power and a null has low power, which is true
    whatever the counter starts at and whichever way the comparison at ``alpha`` falls.

    Both rules are pinned here against a hand-computed answer rather than a recorded
    one, by choosing ``alpha`` so the outcome is forced: below every attainable
    p-value the rate must be exactly 0, above 1 it must be exactly 1.
    """

    CELL: ClassVar[dict[str, Any]] = {
        "injection": "inter_egg_correlation",
        "depth": 4,
        "T_seconds": 40,
        "B": 20,
        "n_event_paths": 6,
        "n_baseline_paths": 6,
        "n_eggs_per_window": 8,
        "n_simulations": 1,
        "master_seed": 5,
    }

    def test_rejection_is_strict_at_alpha(self) -> None:
        """``p < alpha``, at a p-value that sits exactly on alpha.

        No fixed alpha lands on the Phipson–Smyth lattice ``(1 + k) / (B + 1)`` by
        accident, but its *floor* is knowable without running anything: ``k >= 0``, so
        the smallest p-value any permutation test here can return is ``1 / (B + 1)``,
        reached when no draw matches the observed. A well-separated injection reaches
        it, and the run at ``2 / (B + 1)`` below proves this one does — otherwise the
        strict case would be vacuous. At ``alpha = 1 / (B + 1)`` the two spellings
        disagree, and ``<=`` is the anti-conservative direction.
        """
        floor = 1.0 / (20 + 1.0)
        strong: dict[str, Any] = dict(self.CELL, c=1.0, magnitude_event=0.9, magnitude_baseline=0.0)
        assert _run_cell(alpha_rejection=2.0 * floor, **strong).rejection_rate == 1.0, (
            "fixture must actually sit on the lattice floor, or the next case is vacuous"
        )
        assert _run_cell(alpha_rejection=floor, **strong).rejection_rate == 0.0

    def test_the_rate_is_the_fraction_of_rejections(self) -> None:
        """The counter's zero point: ``n_reject`` starts empty and ends at n.

        With ``alpha`` above 1 every simulation rejects and the rate is exactly 1.0;
        with ``alpha`` below the lattice floor none does and it is exactly 0.0. Any
        offset in the count shows up immediately at both ends.
        """
        cell: dict[str, Any] = dict(
            self.CELL, c=1.0, magnitude_event=0.2, magnitude_baseline=0.0, n_simulations=3
        )
        assert _run_cell(alpha_rejection=1.5, **cell).rejection_rate == 1.0
        assert _run_cell(alpha_rejection=1e-9, **cell).rejection_rate == 0.0

    def test_every_phase5_summary_counter_starts_at_zero(self) -> None:
        """Four independent counters, and only the aggregate behaviour was ever checked.

        ``_run_phase5_cell`` returns one rate per M_b summary plus the joint, and the
        Outcome-8 discrimination reads the per-summary entries individually. Each is
        seeded from its own literal ``0`` in the counts dict, so one of them can carry a
        constant offset while the other three and the joint stay right — and a rate of
        ``1/n`` under a null reads as an ordinary Monte-Carlo fluctuation, not a bug.
        """
        cell: dict[str, Any] = {
            "injection": "inter_egg_correlation",
            "magnitude": 0.0,
            "depth": 4,
            "T_seconds": 40,
            "B": 20,
            "n_event_paths": 4,
            "n_baseline_paths": 4,
            "n_eggs_per_window": 4,
            "n_simulations": 2,
            "master_seed": 5,
        }
        keys = {"offdiagonal_mean", "spectral_radius", "participation_ratio", "joint"}
        none_reject = _run_phase5_cell(alpha_rejection=1e-9, **cell)
        assert set(none_reject) == keys
        assert all(rate == 0.0 for rate in none_reject.values())
        all_reject = _run_phase5_cell(alpha_rejection=1.5, **cell)
        assert all(rate == 1.0 for rate in all_reject.values())


# ---------------------------------------------------------------------------
# Reproducibility
# ---------------------------------------------------------------------------


@pytest.mark.slow
class TestReproducibility:
    def test_same_seed_same_grid(self) -> None:
        kwargs: dict[str, object] = {
            "depth": 4,
            "T_seconds": 60,
            "c_grid": (1.0,),
            "magnitude_grid": (0.0, 0.5),
            "n_simulations_per_cell": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "selection_magnitude": 0.5,
            "target_magnitude": 0.5,
            "seed": 42,
        }
        a = run_power_sweep(**kwargs)  # type: ignore[arg-type]
        b = run_power_sweep(**kwargs)  # type: ignore[arg-type]
        assert a.simulation_grid == b.simulation_grid
        assert a.type_i_by_c == b.type_i_by_c
        assert a.mean_mmd_grid == b.mean_mmd_grid
        # The Phase-5 arm is deterministic under the same seed too.
        assert a.phase5_simulation_grid == b.phase5_simulation_grid
        assert a.phase5_power_at_realistic_rho == b.phase5_power_at_realistic_rho


# ---------------------------------------------------------------------------
# Verdict integration
# ---------------------------------------------------------------------------


def _toy_result() -> PowerSweepResult:
    """A constructed PowerSweepResult — no simulations run."""
    sim_grid = {(1.0, 0.1): 0.30, (1.0, 0.5): 0.85, (2.0, 0.1): 0.80, (2.0, 0.5): 0.95}
    mmd_grid = {(1.0, 0.1): 0.05, (1.0, 0.5): 0.40, (2.0, 0.1): 0.08, (2.0, 0.5): 0.60}
    type_i = {1.0: 0.04, 2.0: 0.06}
    criterion = {
        "name": "§9.1+§9.2+§6.8.3 joint power sweep",
        "simulation_grid": {f"c={c},delta={d}": v for (c, d), v in sim_grid.items()},
        "type_i_by_c": {f"c={c}": v for c, v in type_i.items()},
    }
    return PowerSweepResult(
        simulation_grid=sim_grid,
        mean_mmd_grid=mmd_grid,
        type_i_by_c=type_i,
        selected_c=1.0,
        selection_failed=False,
        selection_failure_reason=None,
        tie_set=(1.0,),
        phi_scaling_passed=True,
        effect_size_threshold_for_clean_rejection=0.12,
        effect_size_threshold_passed=True,
        effect_size_failure_reason=None,
        synthetic_injection_passed=True,
        synthetic_injection_failure_reason=None,
        phase5_simulation_grid={0.1: 0.30, 0.5: 0.85},
        phase5_injection_passed=True,
        phase5_injection_failure_reason=None,
        power_at_realistic_rho=0.42,
        phase5_power_at_realistic_rho=0.18,
        injection="inter_egg_correlation",
        criterion=criterion,
        n_simulations_per_cell=20,
        B=500,
        config_echo={"placeholder": True},
    )


class TestVerdictIntegration:
    def test_writes_verdict_with_tuple_keys_stringified(self, tmp_path: Path) -> None:
        path = tmp_path / "power_sweep.json"
        payload = write_power_sweep_verdict(
            _toy_result(),
            path,
            git_commit="deadbeef",
            timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
            notes="toy run",
        )
        assert payload.control_id == "§9.1+§9.2+§6.8.3"
        loaded = json.loads(path.read_text())
        # Tuple-keyed fields stringified by _verdict._json_sanitise.
        sim_grid_keys = loaded["result"]["simulation_grid"].keys()
        assert "(1.0, 0.1)" in sim_grid_keys
        assert "(2.0, 0.5)" in sim_grid_keys
        # The type_i_by_c top-level field has float keys; those round to
        # repr-form strings (e.g. "1.0").
        type_i_keys = loaded["result"]["type_i_by_c"].keys()
        assert "1.0" in type_i_keys
        assert "2.0" in type_i_keys

    def test_overwrite_refusal_through_convenience_wrapper(self, tmp_path: Path) -> None:
        path = tmp_path / "v.json"
        write_power_sweep_verdict(
            _toy_result(),
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
        )
        with pytest.raises(FileExistsError):
            write_power_sweep_verdict(
                _toy_result(),
                path,
                git_commit="abc",
                timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
            )

    def test_failure_state_serialises(self, tmp_path: Path) -> None:
        # §9.1 failure: encode that into a result and verify the verdict
        # output carries enough information for a downstream aggregator to
        # apply §10's demotion logic.
        failing = PowerSweepResult(
            simulation_grid={(1.0, 0.1): 0.90, (1.0, 0.5): 0.99},
            mean_mmd_grid={(1.0, 0.1): 0.10, (1.0, 0.5): 0.50},
            type_i_by_c={1.0: 0.20},  # violates Type-I
            selected_c=None,
            selection_failed=True,
            selection_failure_reason="no c satisfies Type-I <= 0.050; observed 0.200",
            tie_set=(),
            phi_scaling_passed=False,
            effect_size_threshold_for_clean_rejection=None,
            effect_size_threshold_passed=False,
            effect_size_failure_reason="no c selected (§9.1 failure)",
            synthetic_injection_passed=False,
            synthetic_injection_failure_reason="no c selected (§9.1 failure)",
            phase5_simulation_grid={0.1: 0.05, 0.5: 0.07},
            phase5_injection_passed=False,
            phase5_injection_failure_reason="Phase-5 power below target",
            power_at_realistic_rho=None,
            phase5_power_at_realistic_rho=0.05,
            injection="inter_egg_correlation",
            criterion={"name": "§9.1+§9.2+§6.8.3"},
            n_simulations_per_cell=20,
            B=500,
            config_echo={},
        )
        path = tmp_path / "fail.json"
        write_power_sweep_verdict(
            failing,
            path,
            git_commit="abc",
            timestamp=datetime(2026, 5, 13, tzinfo=timezone.utc),
            notes="all c values violated Type-I",
        )
        loaded = json.loads(path.read_text())
        # All §10-relevant booleans must be present and False, including the
        # new Phase-5 power gate the aggregator's ".phase5" key reads.
        assert loaded["result"]["phi_scaling_passed"] is False
        assert loaded["result"]["effect_size_threshold_passed"] is False
        assert loaded["result"]["synthetic_injection_passed"] is False
        assert loaded["result"]["phase5_injection_passed"] is False
        # The failure reason is visible to the aggregator.
        assert loaded["result"]["selected_c"] is None
        assert "Type-I" in loaded["result"]["selection_failure_reason"]


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestPreRegDefaults:
    def test_grids_match_pre_registration(self) -> None:
        # Pre-reg §9.1 / §6.8.3: locked grids. The magnitude grid is
        # inter-egg ρ under the default generator (ii) (amendment item 4).
        assert DEFAULT_C_GRID == (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
        assert DEFAULT_MAGNITUDE_GRID == (0.05, 0.1, 0.2, 0.35, 0.5)
        assert DEFAULT_INJECTION == "inter_egg_correlation"
