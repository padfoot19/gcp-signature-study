"""Tests for the §6.8.7/§9.1/§9.2 event-set calibration engine.

The load-bearing tests are the **exact-equality** checks of the fast
permutation paths against the reference implementations
(:func:`gcpsig.mmd.permutation_test` with
:func:`gcpsig.mmd.linear_mmd_squared` / :func:`gcpsig.mmd.rbf_mmd_squared`,
and :func:`gcpsig.network.phase5.run_phase5`): the fast paths draw the
identical permutation index streams, so their permutation distributions
must match draw-by-draw, not merely statistically.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import numpy.typing as npt
import pytest

from gcpsig.controls.runners.event_set_calibration import (
    LevelPermResult,
    fast_linear_level_permutation_test,
    fast_rbf_permutation_test,
    interpolate_crossing,
    run_bracket_curve,
    run_c_selection,
    run_event_set_calibration,
    run_test_c_auc_floor,
    run_threshold_batch,
    scale_levels,
    wilson_ci,
)
from gcpsig.controls.runners.power_sweep import _generate_windows
from gcpsig.mmd import linear_mmd_squared, permutation_test, rbf_mmd_squared
from gcpsig.network.phase5 import run_phase5
from gcpsig.network.statistics import correlation_matrix, matrix_summary_triple
from gcpsig.paths.signature import _level_offsets, phi_scaled_signature, truncated_signature
from gcpsig.paths.transforms import z_score

_RNG = np.random.default_rng(20260710)


def _assert_p_equal_up_to_ties(
    fast_p: float,
    ref_p: float,
    fast_dist: npt.NDArray[np.float64],
    fast_obs: float,
    B: int,
) -> None:
    """Assert p-value equality, tolerating boundary-tie float noise.

    When a permutation draw reproduces the original partition (probability
    ≈ B / C(n+m, n) — non-negligible only at unit-test sizes, impossible at
    the production geometry), its statistic ties the observed value up to
    summation-order float noise, and the ``≥`` comparison can differ
    between the fast sufficient-sums arithmetic and the reference Gram
    arithmetic by exactly that tie's count. With zero boundary ties the
    p-values must match exactly.
    """
    n_tie = int(np.sum(np.abs(fast_dist - fast_obs) <= 1e-9 * max(abs(fast_obs), 1e-300)))
    assert abs(fast_p - ref_p) <= n_tie / (B + 1.0) + 1e-15


def _random_paths(n: int, points: int = 40, channels: int = 4) -> list[npt.NDArray[np.float64]]:
    return [_RNG.standard_normal((points, channels)).cumsum(axis=0) for _ in range(n)]


def _stack_raw(paths: list[npt.NDArray[np.float64]], depth: int) -> npt.NDArray[np.float64]:
    return np.vstack([truncated_signature(p, depth)[None, :] for p in paths])


class TestScaleLevels:
    @pytest.mark.parametrize("c", [1.0, 1.5, 3.0])
    def test_matches_phi_scaled_signature(self, c: float) -> None:
        paths = _random_paths(3)
        raw = _stack_raw(paths, depth=4)
        scaled = scale_levels(raw, c, d=4, depth=4)
        for i, p in enumerate(paths):
            np.testing.assert_allclose(
                scaled[i], phi_scaled_signature(p, 4, c), rtol=1e-12, atol=0.0
            )


class TestFastLinearLevelPermutation:
    def test_matches_reference_single_block(self) -> None:
        X = _RNG.standard_normal((6, 7)) + 0.4
        Y = _RNG.standard_normal((9, 7))
        seed, B = 1234, 300
        fast = fast_linear_level_permutation_test(X, Y, offsets=[(0, 7)], B=B, seed=seed)
        ref = permutation_test(X, Y, linear_mmd_squared, B=B, seed=seed)
        packaged = fast.as_permutation_result(1.0)
        np.testing.assert_allclose(
            packaged.permutation_distribution,
            ref.permutation_distribution,
            rtol=1e-9,
            atol=1e-12,
        )
        _assert_p_equal_up_to_ties(
            packaged.p_value, ref.p_value, packaged.permutation_distribution, packaged.observed, B
        )
        assert packaged.observed == pytest.approx(ref.observed, rel=1e-9)

    @pytest.mark.parametrize("c", [1.0, 2.0])
    def test_matches_reference_on_scaled_signatures(self, c: float) -> None:
        depth = 4
        ev = _random_paths(5)
        bl = _random_paths(7)
        X_raw = _stack_raw(ev, depth)
        Y_raw = _stack_raw(bl, depth)
        offsets = _level_offsets(4, depth)
        seed, B = 77, 250
        fast = fast_linear_level_permutation_test(X_raw, Y_raw, offsets=offsets, B=B, seed=seed)
        ref = permutation_test(
            scale_levels(X_raw, c, d=4, depth=depth),
            scale_levels(Y_raw, c, d=4, depth=depth),
            linear_mmd_squared,
            B=B,
            seed=seed,
        )
        packaged = fast.as_permutation_result(c)
        np.testing.assert_allclose(
            packaged.permutation_distribution,
            ref.permutation_distribution,
            rtol=1e-9,
            atol=1e-12,
        )
        _assert_p_equal_up_to_ties(
            packaged.p_value, ref.p_value, packaged.permutation_distribution, packaged.observed, B
        )

    def test_level_additivity(self) -> None:
        depth = 5
        X_raw = _stack_raw(_random_paths(4), depth)
        Y_raw = _stack_raw(_random_paths(6), depth)
        offsets = _level_offsets(4, depth)
        fast = fast_linear_level_permutation_test(X_raw, Y_raw, offsets=offsets, B=5, seed=0)
        assert float(fast.level_observed.sum()) == pytest.approx(
            linear_mmd_squared(X_raw, Y_raw), rel=1e-9
        )

    def test_rejects_bad_offsets(self) -> None:
        X = _RNG.standard_normal((4, 6))
        Y = _RNG.standard_normal((4, 6))
        with pytest.raises(ValueError):
            fast_linear_level_permutation_test(X, Y, offsets=[(0, 5)], B=10, seed=0)


class TestFastRbfPermutation:
    def test_matches_reference(self) -> None:
        X = _RNG.standard_normal((6, 3)) + 0.6
        Y = _RNG.standard_normal((9, 3))
        seed, B = 4321, 300

        def _ref_stat(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
            return rbf_mmd_squared(x, y)

        fast = fast_rbf_permutation_test(X, Y, B=B, seed=seed, perm_chunk=64)
        ref = permutation_test(X, Y, _ref_stat, B=B, seed=seed)
        np.testing.assert_allclose(
            fast.permutation_distribution,
            ref.permutation_distribution,
            rtol=1e-9,
            atol=1e-12,
        )
        _assert_p_equal_up_to_ties(
            fast.p_value, ref.p_value, fast.permutation_distribution, fast.observed, B
        )
        assert fast.observed == pytest.approx(ref.observed, rel=1e-9)


class TestPhase5SetLevelEquality:
    def test_joint_and_summaries_match_run_phase5(self) -> None:
        """The replicate's Phase-5 fast paths reproduce run_phase5 exactly."""
        from gcpsig.network.phase5 import _child_seeds, _standardise_pooled

        seed_seq = np.random.SeedSequence([9, 9, 9])
        ev_windows = _generate_windows(
            injection="inter_egg_correlation",
            magnitude=0.5,
            n_paths=5,
            T_seconds=60,
            n_eggs_per_window=4,
            seed_seq=seed_seq.spawn(1)[0],
        )
        bl_windows = _generate_windows(
            injection="inter_egg_correlation",
            magnitude=0.0,
            n_paths=6,
            T_seconds=60,
            n_eggs_per_window=4,
            seed_seq=seed_seq.spawn(1)[0],
        )
        B, p5_seed = 200, 3131
        ref = run_phase5(ev_windows, bl_windows, B=B, seed=p5_seed)

        ev_triples = np.vstack(
            [
                np.asarray(
                    matrix_summary_triple(correlation_matrix(z_score(w.trial_sums).T)),
                    dtype=np.float64,
                )
                for w in ev_windows
            ]
        )
        bl_triples = np.vstack(
            [
                np.asarray(
                    matrix_summary_triple(correlation_matrix(z_score(w.trial_sums).T)),
                    dtype=np.float64,
                )
                for w in bl_windows
            ]
        )
        seeds = _child_seeds(p5_seed, 5)
        for col, ref_test in enumerate(
            (ref.offdiagonal_mean, ref.spectral_radius, ref.participation_ratio)
        ):
            fast = fast_linear_level_permutation_test(
                ev_triples[:, col : col + 1],
                bl_triples[:, col : col + 1],
                offsets=[(0, 1)],
                B=B,
                seed=seeds[col],
            )
            packaged = fast.as_permutation_result(1.0)
            _assert_p_equal_up_to_ties(
                packaged.p_value,
                ref_test.headline.p_value,
                packaged.permutation_distribution,
                packaged.observed,
                B,
            )
        ev_std, bl_std = _standardise_pooled(ev_triples, bl_triples)
        fast_joint = fast_rbf_permutation_test(ev_std, bl_std, B=B, seed=seeds[3])
        _assert_p_equal_up_to_ties(
            fast_joint.p_value,
            ref.joint_headline.p_value,
            fast_joint.permutation_distribution,
            fast_joint.observed,
            B,
        )
        assert fast_joint.observed == pytest.approx(ref.joint_headline.observed, rel=1e-9)


class TestHelpers:
    def test_wilson_ci_contains_point_estimate(self) -> None:
        lo, hi = wilson_ci(8, 10)
        assert lo < 0.8 < hi
        assert wilson_ci(0, 10)[0] == pytest.approx(0.0, abs=1e-12)
        assert wilson_ci(10, 10)[1] == pytest.approx(1.0, abs=1e-12)

    def test_interpolate_crossing_midpoint(self) -> None:
        rho, at_floor = interpolate_crossing([1e-4, 1e-2], [0.3, 0.9], target=0.6)
        assert not at_floor
        assert rho == pytest.approx(10 ** (-4 + 0.5 * 2), rel=1e-9)  # log-linear midpoint

    def test_interpolate_crossing_never(self) -> None:
        assert interpolate_crossing([1e-4, 1e-3], [0.1, 0.2], target=0.8) == (None, False)

    def test_interpolate_crossing_at_floor(self) -> None:
        rho, at_floor = interpolate_crossing([1e-4, 1e-3], [0.9, 0.95], target=0.8)
        assert at_floor
        assert rho == pytest.approx(1e-4)


_TINY: dict[str, Any] = {
    "m_events": 4,
    "n_baseline_per_event": 2,
    "T_seconds": 60,
    "n_eggs": 4,
    "depth": 4,
    "B": 100,
    "chunk_size": 3,
}


class TestBracketCurve:
    def test_deterministic_and_worker_invariant(self) -> None:
        kwargs: dict[str, object] = {
            "grid": [1e-4, 0.8],
            "n_replicates": 3,
            "with_phase5": True,
            "seed": 5,
            **_TINY,
        }
        a = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        b = run_bracket_curve(n_workers=2, **kwargs)  # type: ignore[arg-type]
        assert a == b

    def test_power_separates_null_from_strong_injection(self) -> None:
        result = run_bracket_curve(
            grid=[1e-4, 0.8],
            n_replicates=4,
            with_phase5=True,
            seed=11,
            n_workers=1,
            **_TINY,
        )
        weak, strong = result.points
        assert strong.test_a_power >= weak.test_a_power
        assert strong.test_a_power == 1.0  # ρ=0.8 at N=4/T=60 is a huge effect
        # Routing counts partition the replicates.
        assert (
            strong.n_both_reject is not None
            and strong.n_test_a_only is not None
            and strong.n_phase5_only is not None
            and strong.n_neither is not None
        )
        assert (
            strong.n_both_reject + strong.n_test_a_only + strong.n_phase5_only + strong.n_neither
            == strong.n_replicates
        )


class TestSelectionAndThreshold:
    def test_selection_runs_and_reports_all_cs(self) -> None:
        sel = run_c_selection(
            rho_selection=0.5,
            c_grid=[1.0, 2.0],
            n_replicates=4,
            alpha_type_i=0.6,
            seed=7,
            n_workers=1,
            **_TINY,
        )
        assert set(sel.power_by_c) == {1.0, 2.0}
        assert set(sel.type_i_by_c) == {1.0, 2.0}
        assert not sel.selection_failed
        assert sel.selected_c in (1.0, 2.0)

    def test_threshold_batch_reports_shares_both_ways(self) -> None:
        batch = run_threshold_batch(
            rho=0.6,
            c_phi=2.0,
            n_replicates=4,
            seed=13,
            n_workers=1,
            **_TINY,
        )
        assert batch.median_mmd > 0.0
        assert len(batch.median_level_shares_scaled) == 4
        assert len(batch.median_level_shares_unscaled) == 4
        # Scaled and unscaled shares differ when c ≠ 1 (c-dependence made visible).
        assert batch.median_level_shares_scaled != batch.median_level_shares_unscaled
        assert batch.mmd_iqr[0] <= batch.median_mmd <= batch.mmd_iqr[1]


class TestOrchestrator:
    def test_end_to_end_tiny(self) -> None:
        result = run_event_set_calibration(
            grid=[1e-4, 0.8],
            c_grid=[1.0, 2.0],
            n_replicates_curve=3,
            n_replicates_selection=3,
            n_replicates_threshold=3,
            alpha=0.2,
            alpha_type_i=0.6,
            target_power=0.5,
            seed=3,
            n_workers=1,
            **_TINY,
        )
        assert result.pass1_curve.rho_star is not None
        assert result.selection.selected_c is not None
        assert result.rho_star_final is not None
        assert result.threshold is not None
        # ρ_w(4, 60) is not a grid point in this tiny grid → gate is None.
        assert result.power_at_rho_w is None
        assert result.gate_power_at_rho_w_passed is None


class TestTestCFloor:
    def test_reports_median_auc(self) -> None:
        floor = run_test_c_auc_floor(
            rho=0.6,
            c_phi=1.0,
            n_replicates=2,
            m_events=8,
            n_baseline_per_event=1,
            T_seconds=60,
            n_eggs=4,
            depth=4,
            seed=17,
            chunk_size=4,
        )
        assert len(floor.aucs) == 2
        assert 0.0 <= floor.median_auc <= 1.0


class TestLevelPermResultApi:
    def test_statistic_at_c_consistency(self) -> None:
        obs = np.asarray([1.0, 2.0, 3.0])
        perm = np.ones((4, 3))
        res = LevelPermResult(level_observed=obs, level_permuted=perm, n=4, m=4, B=4)
        # c = 1 → plain sum; c = 2 → 4·1 + 16·2 + 64·3.
        assert res.statistic_at_c(1.0) == pytest.approx(6.0)
        assert res.statistic_at_c(2.0) == pytest.approx(4 + 32 + 192)


class TestSubpathFeatureIntegration:
    """Construction unit tests live in tests/paths/test_features.py; this
    class covers the engine's τ_s plumbing (the canonical function is
    gcpsig.paths.features.subpath_expected_signature)."""

    def test_curve_runs_with_tau_and_is_deterministic(self) -> None:
        kwargs: dict[str, object] = {
            "grid": [1e-4, 0.8],
            "n_replicates": 3,
            "with_phase5": False,
            "seed": 21,
            "sub_window_tau": 15,
            **_TINY,
        }
        a = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        b = run_bracket_curve(n_workers=2, **kwargs)  # type: ignore[arg-type]
        assert a == b
        assert a.config_echo["sub_window_tau"] == 15
        weak, strong = a.points
        assert strong.test_a_power >= weak.test_a_power


class TestOutcome8VerdictArm:
    """§6.8(v) verdict-level control (Pass-3 finding 9 re-pointing).

    Power/routing assertions at production geometry belong to the
    calibration run (results checkpoint + docs/phase6_diagnostics.md);
    these tests cover the injection plumbing and the wrapper's
    window-bound logic at tiny geometry.
    """

    def test_sign_balanced_injection_threads_and_is_deterministic(self) -> None:
        kwargs: dict[str, object] = {
            "grid": [1e-4, 0.8],
            "n_replicates": 3,
            "with_phase5": True,
            "seed": 31,
            "injection": "sign_balanced",
            "sub_window_tau": 15,
            **_TINY,
        }
        a = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        b = run_bracket_curve(n_workers=2, **kwargs)  # type: ignore[arg-type]
        assert a == b
        assert a.config_echo["injection"] == "sign_balanced"
        weak, strong = a.points
        # (v) at ρ = 0.8, N = 4: the factor cancels in the aggregate but the
        # M_b spectrum carries λ_max = 1 + ρ(N−1); Phase 5 must outrun Test A.
        assert strong.phase5_joint_power is not None and weak.phase5_joint_power is not None
        assert strong.phase5_joint_power >= weak.phase5_joint_power
        counts = (
            strong.n_both_reject,
            strong.n_test_a_only,
            strong.n_phase5_only,
            strong.n_neither,
        )
        assert all(c is not None for c in counts)
        assert sum(c for c in counts if c is not None) == strong.n_replicates

    def test_default_injection_is_generator_ii(self) -> None:
        # The injection field must default to (ii) so every pre-existing arm
        # (curve/selection/threshold/floors) is byte-identical to the
        # pre-extension engine.
        kwargs: dict[str, object] = {
            "grid": [0.8],
            "n_replicates": 2,
            "with_phase5": False,
            "seed": 5,
            **_TINY,
        }
        default = run_bracket_curve(n_workers=1, **kwargs)  # type: ignore[arg-type]
        explicit = run_bracket_curve(
            n_workers=1,
            injection="inter_egg_correlation",
            **kwargs,  # type: ignore[arg-type]
        )
        assert default.points == explicit.points
        assert default.config_echo["injection"] == "inter_egg_correlation"

    def test_wrapper_reports_bounds_and_routing_schema(self) -> None:
        from gcpsig.controls.runners.event_set_calibration import (
            run_outcome8_verdict_discrimination,
        )

        result = run_outcome8_verdict_discrimination(
            c_phi=0.5,
            grid=[1e-4, 0.8],
            dual_c1_grid=[0.8],
            n_replicates=2,
            m_events=4,
            n_baseline_per_event=2,
            T_seconds=60,
            n_eggs=4,
            depth=4,
            B=100,
            chunk_size=3,
            seed=17,
            n_workers=1,
            sub_window_tau=15,
        )
        assert result.curve.config_echo["injection"] == "sign_balanced"
        assert result.curve.c_phi == 0.5
        assert result.dual_c1 is not None and result.dual_c1.c_phi == 1.0
        # Bounds are either absent or drawn from within the grid span.
        for bound in (result.detection_rho, result.deflation_rho):
            assert bound is None or 1e-4 <= bound <= 0.8
        # clean_window_exists is consistent with its definition.
        expected = result.detection_rho is not None and (
            result.deflation_rho is None or result.deflation_rho > result.detection_rho
        )
        assert result.clean_window_exists == expected
        # ρ_w(4, 60 s) is not a grid member here → no routing tuple.
        assert result.routing_at_rho_w is None
        assert result.config_echo["c_phi"] == 0.5
