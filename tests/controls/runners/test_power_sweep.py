"""Tests for :mod:`gcpsig.controls.runners.power_sweep`."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pytest

from gcpsig.controls.runners.power_sweep import (
    DEFAULT_C_GRID,
    DEFAULT_DELTA_GRID,
    PowerSweepResult,
    _check_synthetic_injection,
    _compute_effect_size_threshold,
    _select_c_with_tie_break,
    run_power_sweep,
    write_power_sweep_verdict,
)

# ---------------------------------------------------------------------------
# §9.1 selection logic on constructed deterministic grids
# ---------------------------------------------------------------------------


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
    def test_selection_delta_must_be_in_grid(self) -> None:
        with pytest.raises(ValueError, match="selection_delta_sigma"):
            run_power_sweep(
                c_grid=(1.0,),
                delta_grid=(0.05, 0.5),
                selection_delta_sigma=0.1,
                target_delta_sigma=0.5,
            )

    def test_empty_c_grid_rejected(self) -> None:
        with pytest.raises(ValueError, match="c_grid is empty"):
            run_power_sweep(c_grid=())

    def test_empty_delta_grid_rejected(self) -> None:
        with pytest.raises(ValueError, match="delta_grid is empty"):
            run_power_sweep(delta_grid=())

    def test_small_sample_sizes_rejected(self) -> None:
        with pytest.raises(ValueError, match=">= 2"):
            run_power_sweep(n_event_paths=1)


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
        result = run_power_sweep(
            depth=4,
            T_seconds=60,
            c_grid=(1.0, 2.0),
            delta_grid=(0.0, 0.5),
            n_simulations_per_cell=20,
            B=500,
            n_event_paths=20,
            n_baseline_paths=20,
            selection_delta_sigma=0.5,
            target_delta_sigma=0.5,
            seed=20_260_513,
        )
        # Shape / coverage of the simulation grid.
        assert set(result.simulation_grid.keys()) == {
            (1.0, 0.0),
            (1.0, 0.5),
            (2.0, 0.0),
            (2.0, 0.5),
        }
        assert set(result.type_i_by_c.keys()) == {1.0, 2.0}
        # δ = 0 → near-null rejection rate (≤ 2× alpha target).
        for c in (1.0, 2.0):
            assert result.simulation_grid[(c, 0.0)] <= 0.20, (
                f"c={c}: δ=0 rejection rate {result.simulation_grid[(c, 0.0)]} "
                "should be near alpha=0.05"
            )
            # Type-I should also sit near alpha=0.05 on a properly calibrated
            # permutation test; allow generous tolerance for n=20 MC noise.
            assert result.type_i_by_c[c] <= 0.25
        # δ = 0.5σ on n=20-vs-20 paths should reject most of the time.
        for c in (1.0, 2.0):
            assert result.simulation_grid[(c, 0.5)] >= 0.50, (
                f"c={c}: δ=0.5 rejection rate {result.simulation_grid[(c, 0.5)]} should be high"
            )
        # §9.1 selection must succeed (Type-I is fine, power is high).
        assert result.selection_failed is False
        assert result.selected_c in (1.0, 2.0)
        # MMD² grid is recorded for every cell.
        assert set(result.mean_mmd_grid.keys()) == set(result.simulation_grid.keys())
        # Echo round-trip.
        assert result.B == 500
        assert result.n_simulations_per_cell == 20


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
            "delta_grid": (0.0, 0.5),
            "n_simulations_per_cell": 10,
            "B": 200,
            "n_event_paths": 10,
            "n_baseline_paths": 10,
            "selection_delta_sigma": 0.5,
            "target_delta_sigma": 0.5,
            "seed": 42,
        }
        a = run_power_sweep(**kwargs)  # type: ignore[arg-type]
        b = run_power_sweep(**kwargs)  # type: ignore[arg-type]
        assert a.simulation_grid == b.simulation_grid
        assert a.type_i_by_c == b.type_i_by_c
        assert a.mean_mmd_grid == b.mean_mmd_grid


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
        # All three §10-relevant booleans must be present and False.
        assert loaded["result"]["phi_scaling_passed"] is False
        assert loaded["result"]["effect_size_threshold_passed"] is False
        assert loaded["result"]["synthetic_injection_passed"] is False
        # The failure reason is visible to the aggregator.
        assert loaded["result"]["selected_c"] is None
        assert "Type-I" in loaded["result"]["selection_failure_reason"]


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


class TestPreRegDefaults:
    def test_grids_match_pre_registration(self) -> None:
        # Pre-reg §9.1 / §6.8.3: locked grids.
        assert DEFAULT_C_GRID == (1.0, 1.5, 2.0, 3.0)
        assert DEFAULT_DELTA_GRID == (0.01, 0.05, 0.1, 0.3, 0.5)
