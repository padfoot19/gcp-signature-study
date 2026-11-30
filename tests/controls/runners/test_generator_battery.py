"""§6.8 item 3's generators (iii) and (iv) through the set-level battery (the K4 build).

The owner's decisions of 2026-09-27 (amendment 2026-09-27, third entry):
- **both curves:** Test A's and Phase 5's power must each be monotone, by the registered rule;
- **the separation gate:** Phase 5's joint power on (iii) stays at or below 0.10 at every point;
- **the grids:** (iii) matches the §6.8.7 bracket's network variance, s = 1 + (N − 1)ρ, and (iv)
  is ω on {0.8·2⁻ᵏ}.

Oracles are named per class. The runner itself is exercised through a spy on
:func:`run_bracket_curve` where its wiring is the question, and end to end once at a tiny
geometry, where the question is what the generators do.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import gcpsig.controls.runners.event_set_calibration as esc
from gcpsig.controls.anchor import bracket_grid, rho_window_equivalent
from gcpsig.controls.calibration_utils import (
    MONOTONE_TOLERANCE,
    replicates_for_cut,
    replicates_for_step_allowance,
)
from gcpsig.controls.runners.event_set_calibration import (
    GENERATOR_III_CONTROL_ID,
    GENERATOR_III_PHASE5_NULL_BAR,
    GENERATOR_III_REPLICATE_FLOOR,
    GENERATOR_IV_CONTROL_ID,
    GENERATOR_IV_GRID,
    GENERATOR_IV_REPLICATE_FLOOR,
    BracketCurveResult,
    GeneratorBatteryResult,
    GridPointResult,
    derive_generator_battery,
    generator_iii_grid,
    run_generator_battery,
    write_event_set_verdict,
    write_generator_battery_verdict,
    write_outcome8_verdict,
)
from gcpsig.controls.runners.power_sweep import _generate_window_trial_sums
from gcpsig.controls.synthetic import InterEggCorrelationGenerator, VarianceInflationGenerator
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.transforms import network_average, z_score

_ALPHA = 0.05


class TestTheGrids:
    """Oracle: the registered rules (amendment 2026-09-27, third entry) and the network variance."""

    def test_iii_matches_each_bracket_points_network_variance(self) -> None:
        rho = bracket_grid(n_eggs=30, T_w_seconds=900.0)
        assert generator_iii_grid() == tuple(1.0 + 29 * r for r in rho)
        assert len(generator_iii_grid()) == 11

    def test_the_match_is_a_network_variance_match(self) -> None:
        """(ii) at ρ and (iii) at 1 + (N − 1)ρ put the same variance on the network average.

        Measured on the generators themselves at a magnitude large enough to resolve, so the
        grid's premise is checked, not only its arithmetic.
        """
        n_eggs, n_seconds = 12, 40_000
        rho = 0.05
        s = 1.0 + (n_eggs - 1) * rho
        mask = np.ones((n_seconds, n_eggs), dtype=bool)
        var_ii = np.var(
            network_average(
                z_score(InterEggCorrelationGenerator(rho=rho).generate(n_seconds, n_eggs, seed=1)),
                mask,
            )
        )
        var_iii = np.var(
            network_average(
                z_score(
                    VarianceInflationGenerator(variance_scale=s).generate(n_seconds, n_eggs, seed=2)
                ),
                mask,
            )
        )
        assert var_ii == pytest.approx(s, rel=0.03)
        assert var_iii == pytest.approx(s, rel=0.03)

    def test_iv_is_the_anchored_factor_two_grid(self) -> None:
        assert GENERATOR_IV_GRID == (0.00625, 0.0125, 0.025, 0.05, 0.1, 0.2, 0.4, 0.8)

    def test_the_floors_follow_the_one_tenth_rule(self) -> None:
        curve_floor = replicates_for_step_allowance(MONOTONE_TOLERANCE)
        assert GENERATOR_IV_REPLICATE_FLOOR == curve_floor == 800
        assert GENERATOR_III_REPLICATE_FLOOR == replicates_for_cut(0.10) == 900
        assert GENERATOR_III_PHASE5_NULL_BAR == 0.10


class TestTheSharedVolatilityDraw:
    """Oracle: (iv)'s construction — σ(t) is shared by a window's eggs, and by nothing else."""

    def test_sigma_is_shared_within_a_window_and_not_across_windows(self) -> None:
        sums = _generate_window_trial_sums(
            injection="shared_volatility",
            magnitude=0.8,
            n_paths=2,
            T_seconds=20_000,
            n_eggs_per_window=6,
            seed_seq=np.random.SeedSequence(7),
        )
        z2 = ((sums.astype(np.float64) - 100.0) / np.sqrt(50.0)) ** 2
        within = np.corrcoef(z2[:, 0, 0], z2[:, 0, 1])[0, 1]
        across = np.corrcoef(z2[:, 0, :].mean(axis=1), z2[:, 1, :].mean(axis=1))[0, 1]
        # Cov(z_i², z_j²) = exp(ω²) − 1 > 0 within a window; a flat draw would share σ(t) across
        # windows too, and the across-window correlation would be as large.
        assert within > 0.1
        assert abs(across) < 0.03


def _point(power_a: float, power_p5: float, rho: float = 1.0, n: int = 900) -> GridPointResult:
    return GridPointResult(
        rho=rho,
        n_replicates=n,
        test_a_power=power_a,
        test_a_power_ci=(0.0, 1.0),
        median_test_a_mmd=0.0,
        median_level_shares=(0.2,) * 5,
        n_degenerate_shares=0,
        phase5_joint_power=power_p5,
        phase5_joint_power_ci=(0.0, 1.0),
        median_phase5_joint_mmd=0.0,
        phase5_summary_powers=(0.0, 0.0, 0.0),
        n_both_reject=0,
        n_test_a_only=0,
        n_phase5_only=0,
        n_neither=n,
    )


class TestDeriveGeneratorBattery:
    """Oracle: the decided rule, cell by cell — each flag moved alone by its own input."""

    def _derive(self, generator: str, a: list[float], p5: list[float], n: int = 900) -> Any:
        return derive_generator_battery(
            generator,
            a,
            p5,
            alpha=_ALPHA,
            monotonic_tolerance=MONOTONE_TOLERANCE,
            n_replicates=n,
        )

    def test_the_separation_bar_is_inclusive(self) -> None:
        """At or below the bar passes: 90/900 exactly, and one replicate over fails."""
        a = [0.1, 0.5, 1.0]
        assert self._derive("iii", a, [0.0, 0.05, 90 / 900]).separation_passed is True
        assert self._derive("iii", a, [0.0, 0.05, 91 / 900]).separation_passed is False
        assert self._derive("iii", a, [91 / 900, 0.05, 0.0]).separation_passed is False

    def test_iv_has_no_separation(self) -> None:
        assert self._derive("iv", [0.1, 0.5], [0.9, 1.0]).separation_passed is None

    def test_iii_is_live_only_when_test_a_reaches_the_target(self) -> None:
        """K3 (chunk 4, 2026-09-28): "Test A sees (iii)" is Test A reaching 0.80 somewhere.

        A (iii) run whose Test A never sees it cannot show Phase 5 null *while* Test A sees it. "Above
        alpha" read a blind Test A live 0.9989 of the time; a significant but weak Test A (0.50) is
        not live either. The target is inclusive, as §6.8 item 3's "≥ 0.80".
        """
        assert self._derive("iii", [0.1, 720 / 900], [0.0, 0.0]).harness_informative is True
        assert self._derive("iii", [0.1, 719 / 900], [0.0, 0.0]).harness_informative is False
        assert self._derive("iii", [0.05, 0.5], [0.0, 0.0]).harness_informative is False
        assert self._derive("iii", [0.05, 0.04], [0.9, 1.0]).harness_informative is False

    def test_iv_is_live_through_either_curve_bonferroni_over_both(self) -> None:
        """K3 and C2 (2026-09-28): (iv) reads both curves' points as one family.

        On 2 + 2 points of 900 the level is 0.05 / 4, where 61 is the first significant count and 60
        is not. Per curve (0.05 / 2) 59 was live, and a dead (iv) harness then read live 7.9-8.6%
        of the time against the registered "at most 5%" (review, chunk 4, C2).
        """
        assert self._derive("iv", [0.05, 0.04], [0.05, 61 / 900]).harness_informative is True
        assert self._derive("iv", [61 / 900, 0.04], [0.0, 0.0]).harness_informative is True
        assert self._derive("iv", [0.05, 60 / 900], [0.05, 60 / 900]).harness_informative is False
        assert self._derive("iv", [0.05, 59 / 900], [0.05, 0.0]).harness_informative is False

    def test_phase5_detects_is_the_significance_reading_of_phase5(self) -> None:
        """K1: (iv)'s reported "Phase 5 detects (iv)" reads Phase 5's curve alone."""
        assert self._derive("iv", [1.0, 1.0], [0.05, 59 / 900]).phase5_detects is True
        assert self._derive("iv", [1.0, 1.0], [0.05, 58 / 900]).phase5_detects is False
        assert self._derive("iii", [1.0, 1.0], [0.05, 59 / 900]).phase5_detects is True

    @pytest.mark.parametrize("generator", ["iii", "iv"])
    def test_each_curve_is_monotone_on_its_own(self, generator: str) -> None:
        """The registered step allowance is 0.05, exact on the counts: 45/900 passes, 46 fails."""
        rising = [0.1, 0.4, 0.8]
        flags = self._derive(generator, [0.4, 315 / 900, 0.9], rising)
        assert (flags.test_a_monotonic, flags.phase5_monotonic) == (True, True)
        flags = self._derive(generator, [0.4, 314 / 900, 0.9], rising)
        assert (flags.test_a_monotonic, flags.phase5_monotonic) == (False, True)
        flags = self._derive(generator, rising, [0.4, 314 / 900, 0.9])
        assert (flags.test_a_monotonic, flags.phase5_monotonic) == (True, False)

    def test_iii_phase5_is_live_only_when_its_positive_control_reaches_the_target(self) -> None:
        """I4 (amendment 2026-09-28, fourth entry): a dead Phase 5 passed (iii)'s separation bar.

        Oracle: the amended rule — (ii) at ρ_w reaching 0.80, inclusive; unmeasured is not live.
        The separation flag itself does not move with it: the gate reads the two in turn.
        """

        def live(power: float | None) -> Any:
            return derive_generator_battery(
                "iii",
                [0.1, 1.0],
                [0.0, 0.0],
                alpha=_ALPHA,
                monotonic_tolerance=MONOTONE_TOLERANCE,
                n_replicates=900,
                phase5_positive_power=power,
            )

        assert live(720 / 900).phase5_live is True
        assert live(719 / 900).phase5_live is False
        assert live(0.0).phase5_live is False
        assert live(None).phase5_live is False
        assert live(None).separation_passed is True  # the dead Phase 5's reading, unchanged
        assert self._derive("iv", [0.1, 1.0], [0.0, 0.0]).phase5_live is None

    def test_d2_detects_is_the_harness_reading_of_d2_on_iv(self) -> None:
        """S4 (amendment 2026-09-28, sixth entry): D⁽²⁾ on (iv) is read as the harness is.

        Oracle: exact binomial against Binomial(900, 0.05) at 0.05 over the points; on two points
        the level is 0.025, where 59 of 900 is significant (p 0.0228) and 58 is not (p 0.0316).
        Not read for (iii), nor when D⁽²⁾ is missing.
        """

        def d2(powers: list[float] | None, generator: str = "iv") -> Any:
            return derive_generator_battery(
                generator,
                [0.1, 1.0],
                [0.0, 0.0],
                alpha=_ALPHA,
                monotonic_tolerance=MONOTONE_TOLERANCE,
                n_replicates=900,
                phase5_d2_powers=powers,
            ).d2_detects

        assert d2([0.05, 59 / 900]) is True
        assert d2([0.05, 58 / 900]) is False
        assert d2(None) is None
        assert d2([0.05, 1.0], generator="iii") is None

    def test_bad_inputs_are_refused(self) -> None:
        with pytest.raises(ValueError):
            self._derive("v", [0.1], [0.1])
        with pytest.raises(ValueError):
            self._derive("iii", [], [])
        with pytest.raises(ValueError):
            self._derive("iii", [0.1, 0.2], [0.1])


def _fake_curve(**kwargs: Any) -> BracketCurveResult:
    grid = kwargs["grid"]
    n = kwargs["n_replicates"]
    powers = [round(x * n) / n for x in np.linspace(0.05, 1.0, len(grid))]  # counts over n
    return BracketCurveResult(
        c_phi=kwargs["c_phi"],
        points=tuple(
            _point(float(pa), 0.02, rho=float(r), n=kwargs["n_replicates"])
            for r, pa in zip(grid, powers, strict=True)
        ),
        rho_star=None,
        rho_star_at_grid_floor=False,
        monotonic=True,
        phase5_rho_star=None,
        alpha=kwargs["alpha"],
        target_power=kwargs["target_power"],
        B=kwargs["B"],
        config_echo=dict(kwargs),
    )


class TestTheRunnerWiring:
    """Oracle: the decisions, read off the call the runner makes into the shared instrument."""

    @pytest.fixture
    def calls(self, monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
        seen: list[dict[str, Any]] = []

        def spy(**kwargs: Any) -> BracketCurveResult:
            seen.append(kwargs)
            return _fake_curve(**kwargs)

        monkeypatch.setattr(esc, "run_bracket_curve", spy)
        return seen

    @pytest.mark.parametrize(
        ("generator", "injection", "arm", "floor"),
        [
            ("iii", "variance_inflation", 9, 900),
            ("iv", "shared_volatility", 10, 800),
        ],
    )
    def test_each_generator_runs_its_registered_configuration(
        self,
        calls: list[dict[str, Any]],
        generator: str,
        injection: str,
        arm: int,
        floor: int,
    ) -> None:
        result = run_generator_battery(generator=generator, c_phi=0.5)  # type: ignore[arg-type]
        # (iii) also runs its Phase-5 positive control (below); the battery's own curve is first.
        assert len(calls) == (2 if generator == "iii" else 1)
        call = calls[0]
        assert call["injection"] == injection
        assert call["arm"] == arm
        assert call["n_replicates"] == floor
        assert call["with_phase5"] is True
        assert call["c_phi"] == 0.5
        assert call["sub_window_tau"] == SUBPATH_TAU_HEADLINE
        assert call["B"] == 10_000
        # §6.8.7's M = 465 (amendment 2026-11-30, third entry; the nominal 450 until then).
        assert (call["m_events"], call["n_baseline_per_event"], call["n_eggs"]) == (465, 10, 30)
        assert (call["T_seconds"], call["depth"]) == (900, 5)
        expected_grid = generator_iii_grid() if generator == "iii" else GENERATOR_IV_GRID
        assert tuple(call["grid"]) == expected_grid
        assert result.config_echo["grid"] == list(expected_grid)
        assert result.config_echo["injection"] == injection
        # K1 (2026-09-28): D⁽²⁾ runs beside M_b on (iv)'s draws, and only there.
        assert call["with_d2"] is (generator == "iv")
        assert result.config_echo["with_d2"] is (generator == "iv")

    def test_iii_runs_its_phase5_positive_control_on_generator_ii_at_rho_w(
        self, calls: list[dict[str, Any]]
    ) -> None:
        """I4 (amendment 2026-09-28, fourth entry): the (iii) run shows Phase 5 live in itself.

        Oracle: §6.8 item 3 as amended — generator (ii) at ρ_w, the event-set Phase-5 arm's point,
        at (iii)'s count and geometry and the same c, on its own seed arm.
        """
        result = run_generator_battery(generator="iii", c_phi=0.5)
        battery, positive = calls
        rho_w = rho_window_equivalent(30, 900.0)
        assert positive["injection"] == "inter_egg_correlation"
        assert tuple(positive["grid"]) == (rho_w,)
        assert positive["arm"] == 12 and positive["arm"] != battery["arm"]
        assert positive["with_phase5"] is True
        for key in ("n_replicates", "c_phi", "m_events", "n_baseline_per_event", "n_eggs"):
            assert positive[key] == battery[key], key
        for key in ("T_seconds", "depth", "B", "seed", "sub_window_tau", "alpha"):
            assert positive[key] == battery[key], key
        assert result.phase5_positive_control is not None
        assert result.config_echo["phase5_positive_rho"] == rho_w

    def test_iv_runs_no_positive_control(self, calls: list[dict[str, Any]]) -> None:
        result = run_generator_battery(generator="iv", c_phi=0.5)
        assert len(calls) == 1
        assert result.phase5_positive_control is None
        assert result.phase5_live is None
        assert result.config_echo["phase5_positive_rho"] is None

    def test_the_flags_are_the_derive_rules_on_the_curve(self, calls: list[dict[str, Any]]) -> None:
        result = run_generator_battery(generator="iii", c_phi=0.5)
        assert result.phase5_positive_control is not None
        expected = derive_generator_battery(
            "iii",
            [pt.test_a_power for pt in result.curve.points],
            [float(pt.phase5_joint_power or 0.0) for pt in result.curve.points],
            alpha=_ALPHA,
            monotonic_tolerance=MONOTONE_TOLERANCE,
            n_replicates=900,
            phase5_positive_power=result.phase5_positive_control.points[0].phase5_joint_power,
        )
        assert (
            result.harness_informative,
            result.test_a_monotonic,
            result.phase5_monotonic,
            result.phase5_max_power,
            result.separation_passed,
            result.phase5_detects,
            result.phase5_live,
        ) == (
            expected.harness_informative,
            expected.test_a_monotonic,
            expected.phase5_monotonic,
            expected.phase5_max_power,
            expected.separation_passed,
            expected.phase5_detects,
            expected.phase5_live,
        )
        assert result.phase5_null_bar == 0.10

    def test_the_stored_flags_read_a_live_positive_control_and_d2(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """V8 (vacuity, chunk 4): the spy's Phase-5 power is 0.02 everywhere, so ``phase5_live``
        read False whether or not the runner passed the positive control, and (iv)'s ``d2_detects``
        was never compared.

        Oracle: the amended rules — Phase 5 reaching 0.80 on generator (ii) at ρ_w is live
        (amendment 2026-09-28, fourth entry); D⁽²⁾ at 1.0 on every point is significant (sixth).
        """

        def spy(**kwargs: Any) -> BracketCurveResult:
            curve = _fake_curve(**kwargs)
            if kwargs.get("injection") == "inter_egg_correlation":  # (iii)'s positive control
                points = tuple(replace(p, phase5_joint_power=0.9) for p in curve.points)
                return replace(curve, points=points)
            if kwargs.get("with_d2"):
                points = tuple(replace(p, phase5_d2_power=1.0) for p in curve.points)
                return replace(curve, points=points)
            return curve

        monkeypatch.setattr(esc, "run_bracket_curve", spy)
        assert run_generator_battery(generator="iii", c_phi=0.5).phase5_live is True
        assert run_generator_battery(generator="iv", c_phi=0.5).d2_detects is True

    def test_iv_records_no_bar(self, calls: list[dict[str, Any]]) -> None:
        result = run_generator_battery(generator="iv", c_phi=0.5)
        assert result.phase5_null_bar is None
        assert result.config_echo["phase5_null_bar"] is None
        assert result.separation_passed is None

    @pytest.mark.parametrize(
        "bad",
        [
            {"generator": "v"},
            {"grid": (0.0, 0.1)},
            {"grid": (0.2, 0.1)},
            {"grid": (0.1, float("inf"))},
            {"n_eggs": 1},
            {"phase5_null_bar": 0.0},
            {"phase5_null_bar": 1.0},
            {"n_replicates": 0},
        ],
    )
    def test_bad_inputs_are_refused_before_any_replicate(
        self, calls: list[dict[str, Any]], bad: dict[str, Any]
    ) -> None:
        kwargs: dict[str, Any] = {"generator": "iv", "c_phi": 0.5, **bad}
        with pytest.raises(ValueError):
            run_generator_battery(**kwargs)
        assert calls == []


class TestWhatTheGeneratorsDo:
    """Oracle: the generators' constructions, at a tiny geometry through the real instrument.

    (iii) raises every egg's variance with no inter-egg structure: §5.1's nominal z-score keeps the
    inflation, so Test A sees it; the correlation matrix normalises it away, so Phase 5 does not.
    """

    def test_test_a_sees_iii_and_phase5_stays_null(self) -> None:
        result = run_generator_battery(
            generator="iii",
            c_phi=0.5,
            grid=(1.05, 1.3, 2.0),
            n_replicates=20,
            m_events=20,
            n_baseline_per_event=3,
            T_seconds=60,
            n_eggs=6,
            depth=4,
            B=199,
            seed=1,
        )
        a = [pt.test_a_power for pt in result.curve.points]
        p5 = [pt.phase5_joint_power for pt in result.curve.points]
        assert a[-1] == 1.0 and a[0] < 0.5
        assert max(float(p or 0.0) for p in p5) <= GENERATOR_III_PHASE5_NULL_BAR
        assert result.separation_passed is True and result.harness_informative is True
        assert result.curve.config_echo["injection"] == "variance_inflation"


class TestTheReplicatesD2IsPhase5s:
    """K1 (2026-09-28): the (iv) battery's D⁽²⁾ is §6.7's own D⁽²⁾ arm, on the replicate's windows.

    Oracle: :func:`gcpsig.network.phase5.run_phase5` on the same windows, rebuilt from the
    replicate's own seeds, at the replicate's Phase-5 seed. Its D⁽²⁾ test is the reference; so is its
    joint, which pins that D⁽²⁾ took a seed of its own rather than the joint's.
    """

    def test_the_d2_and_joint_p_values_are_run_phase5s(self) -> None:
        from gcpsig.controls.runners.event_set_calibration import (
            _replicate_seed_seq,
            _ReplicateSpec,
            _run_replicate,
        )
        from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
        from gcpsig.network.phase5 import run_phase5

        spec = _ReplicateSpec(
            master_seed=5, arm=10, rho=0.4, c_phi=0.5, replicate=0, m_events=4,
            n_baseline_per_event=2, T_seconds=60, n_eggs=5, depth=4, B=199, chunk_size=3,
            with_phase5=True, sub_window_tau=3, injection="shared_volatility", with_d2=True,
        )  # fmt: skip
        out = _run_replicate(spec)
        ev_seq, bl_seq, _, p5_seq = _replicate_seed_seq(spec).spawn(4)

        def windows(seq: np.random.SeedSequence, magnitude: float, n: int) -> list[Any]:
            sums = np.concatenate(
                [
                    _generate_window_trial_sums(
                        injection="shared_volatility",
                        magnitude=magnitude,
                        n_paths=1,
                        T_seconds=60,
                        n_eggs_per_window=5,
                        seed_seq=child,
                    )
                    for child in seq.spawn(n)
                ],
                axis=1,
            )
            return _windows_from_trial_sums(sums)

        ref = run_phase5(
            windows(ev_seq, 0.4, 4),
            windows(bl_seq, 0.0, 8),
            B=199,
            seed=int(p5_seq.generate_state(1, dtype=np.uint32)[0]),
            exploratory_reason="unit test: reference for the set-level D2 arm, not a verdict",
        )
        assert out.p5_d2_p == pytest.approx(ref.second_moment.result.p_value, abs=1e-12)
        assert out.p5_joint_p == pytest.approx(ref.joint_headline.p_value, abs=1e-12)

    def test_only_a_d2_curve_reports_d2_power(self) -> None:
        geo: dict[str, Any] = {
            "c_phi": 0.5, "n_replicates": 3, "m_events": 4, "n_baseline_per_event": 2,
            "T_seconds": 30, "n_eggs": 4, "depth": 4, "B": 19, "seed": 2,
        }  # fmt: skip
        iv = run_generator_battery(generator="iv", grid=(0.1, 0.8), **geo)
        iii = run_generator_battery(generator="iii", grid=(1.05, 2.0), **geo)
        assert all(pt.phase5_d2_power is not None for pt in iv.curve.points)
        assert all(pt.phase5_d2_power is None for pt in iii.curve.points)


class TestTheVerdictWriter:
    """Oracle: the gate files each generator's verdict under its own id."""

    @pytest.mark.parametrize(
        ("generator", "control_id"),
        [("iii", GENERATOR_III_CONTROL_ID), ("iv", GENERATOR_IV_CONTROL_ID)],
    )
    def test_each_generator_is_filed_under_its_own_id(
        self, tmp_path: Path, generator: str, control_id: str
    ) -> None:
        result = _toy_result(generator)
        path = tmp_path / "v.json"
        write_generator_battery_verdict(result, path, git_commit="0" * 40)
        assert json.loads(path.read_text())["control_id"] == control_id

    @pytest.mark.parametrize(
        "writer", [write_generator_battery_verdict, write_event_set_verdict, write_outcome8_verdict]
    )
    def test_a_set_level_writer_refuses_to_overwrite_by_default(
        self, tmp_path: Path, writer: Any
    ) -> None:
        """A verdict file's change is a deliberate act: the second write, with no flag, is refused.

        Each writer defaults ``allow_overwrite`` to False and no test called one without passing
        it, so a True default survived the chunk-4 campaign (cr4b, 2026-10-02). The writers do not
        type-check their result, so the toy battery result stands in for all three.
        """
        path = tmp_path / "v.json"
        writer(_toy_result("iii"), path, git_commit="0" * 40)
        with pytest.raises(FileExistsError):
            writer(_toy_result("iii"), path, git_commit="0" * 40)

    def test_an_unknown_generator_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            write_generator_battery_verdict(
                replace(_toy_result("iii"), generator="v"), tmp_path / "v.json", git_commit="0" * 40
            )


def _load_generator_driver() -> Any:
    import importlib.util

    repo = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "study1_generator_battery_i7", repo / "scripts" / "study1_generator_battery.py"
    )
    assert spec is not None and spec.loader is not None
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver


class TestTheDriverRecordsTheCodeThatRan:
    """I7 (chunk 4, 2026-09-28): the driver stamped the commit at write time, after the run.

    Oracle: the provenance rule the staged driver already follows (C5) — the commit is the
    imported code's at process start, the tree must be clean and known, and a move before the
    write refuses it. A commit landing mid-run was stamped on what the old code computed.
    """

    @pytest.fixture
    def driver(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
        driver = _load_generator_driver()
        driver.runs = []
        driver.writes = []

        def fake_run(**kwargs: Any) -> GeneratorBatteryResult:
            driver.runs.append(kwargs)
            return _toy_result(kwargs["generator"])

        def fake_write(result: Any, path: Path, **kwargs: Any) -> None:
            driver.writes.append((result.generator, kwargs.get("git_commit")))

        monkeypatch.setattr(driver, "run_generator_battery", fake_run)
        monkeypatch.setattr(driver, "write_generator_battery_verdict", fake_write)
        monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: None)
        monkeypatch.setattr(
            "sys.argv", ["driver", "--out", str(tmp_path), "--c-phi", "0.5", "--only", "iii"]
        )
        return driver

    def test_a_clean_unmoved_run_is_stamped_with_its_start_commit(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        assert driver.main() == 0
        assert driver.writes == [("iii", "a" * 40)]
        # The run is the one asked for: the c read off the command line, as ``xor_verdict``'s
        # test reads its run (lens 7's D2); every other value is the runner's registered default.
        assert driver.runs == [{"generator": "iii", "c_phi": 0.5, "n_workers": 1}]

    @pytest.mark.parametrize("state", [("a" * 40, True), ("a" * 40, None), ("unknown", False)])
    def test_a_dirty_or_unknown_tree_is_refused_before_any_run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, state: tuple[str, bool | None]
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: state)
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == [] and driver.writes == []

    @pytest.mark.parametrize("now", [("b" * 40, False), ("a" * 40, True), ("a" * 40, None)])
    def test_a_commit_landing_mid_run_refuses_the_write(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, now: tuple[str, bool | None]
    ) -> None:
        """A move is a new commit or, at the same commit, a tree turned dirty or unreadable: an
        uncommitted edit mid-run, which a spawned worker imports (lens 7, V5)."""
        states = iter([("a" * 40, False), now])
        monkeypatch.setattr(driver, "source_state", lambda **_: next(states))
        with pytest.raises(SystemExit):
            driver.main()
        assert len(driver.runs) == 1 and driver.writes == []

    def test_an_existing_verdict_is_refused_before_any_run(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """LB6 (chunk 4, linear): the writer refused an existing verdict only after the battery ran.

        A resubmission after a walltime kill during (iv) re-ran (iii) in full and raised before
        (iv). Oracle: the refusal comes before any run, and ``--only`` for the generator still to
        run goes ahead.
        """
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        (tmp_path / "generator_iii.json").write_text("{}\n")
        monkeypatch.setattr("sys.argv", ["driver", "--out", str(tmp_path), "--c-phi", "0.5"])
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == [] and driver.writes == []
        monkeypatch.setattr(
            "sys.argv", ["driver", "--out", str(tmp_path), "--c-phi", "0.5", "--only", "iv"]
        )
        assert driver.main() == 0
        assert [r["generator"] for r in driver.runs] == ["iv"]

    def test_the_refusal_reads_the_path_the_writer_writes(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The ``scripts/`` round, chunk 3, lens 5, R2: the path was spelled twice, and renaming the
        written one left LB6's refusal looking for a file never written. Oracle: the path the first
        run's writer was handed, written, refuses the second run before it runs."""
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        paths: list[Path] = []
        monkeypatch.setattr(
            driver, "write_generator_battery_verdict", lambda _r, path, **_k: paths.append(path)
        )
        assert driver.main() == 0
        (written,) = paths
        written.write_text("{}\n")
        driver.runs.clear()
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == []

    def test_the_driver_reads_itself_for_dirt(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """S6 (chunk 4): the dirt check covered ``src/`` only, and this driver stamps its verdicts."""
        seen: list[Any] = []

        def state(**kwargs: Any) -> tuple[str, bool]:
            seen.append(kwargs)
            return ("a" * 40, False)

        monkeypatch.setattr(driver, "source_state", state)
        assert driver.main() == 0
        assert len(seen) == 2  # at start, and before the write
        for call in seen:
            assert [Path(p).name for p in call["also"]] == ["study1_generator_battery.py"]

    def test_a_driver_in_another_repository_is_refused(
        self, driver: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(driver, "source_state", lambda **_: ("a" * 40, False))
        monkeypatch.setattr(driver, "driver_repository_mismatch", lambda _repo: "elsewhere")
        with pytest.raises(SystemExit):
            driver.main()
        assert driver.runs == []


def _toy_result(generator: str) -> GeneratorBatteryResult:
    curve = _fake_curve(
        grid=(1.0, 2.0),
        c_phi=0.5,
        n_replicates=900,
        alpha=_ALPHA,
        target_power=0.8,
        B=10_000,
    )
    return GeneratorBatteryResult(
        generator=generator,
        curve=curve,
        harness_informative=True,
        test_a_monotonic=True,
        phase5_monotonic=True,
        phase5_max_power=0.02,
        separation_passed=True if generator == "iii" else None,
        phase5_null_bar=0.10 if generator == "iii" else None,
        phase5_detects=False,
        phase5_positive_control=None,
        phase5_live=True if generator == "iii" else None,
        d2_detects=None if generator == "iii" else False,
        config_echo={"generator": generator},
    )
