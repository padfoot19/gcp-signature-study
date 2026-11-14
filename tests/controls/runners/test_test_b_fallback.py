"""§10's Test B fallback trigger, as amendment 2026-11-14 (third entry) reads it.

Oracles: the binomial tail written out by hand (the exact McNemar test), hand counts of paired
rejections, ``run_test_b_on_features`` on the same draws (a bracket replicate's Test B p-values
must be production's), and the reading's own words: the first point reaching the target power,
the level with the largest median share, Bonferroni if any reading fires.
"""

from __future__ import annotations

from math import comb
from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners.event_set_calibration import (
    BracketCurveResult,
    GridPointResult,
    ReplicateOutcome,
    _replicate_seed_seq,
    _ReplicateSpec,
    _run_replicate,
    _simulate_group,
    paired_test_b_rejections,
)
from gcpsig.controls.runners.test_b_fallback import (
    MCNEMAR_LEVEL,
    TriggerReading,
    fallback_control,
    mcnemar_one_sided_p,
    mechanism_level,
    read_cell_trigger,
    read_curve_trigger,
)
from gcpsig.supervised.test_b import run_test_b_on_features


def _outcome(unadjusted: tuple[float, ...], fwer: tuple[float, ...]) -> ReplicateOutcome:
    return ReplicateOutcome(
        test_a_p=0.01,
        test_a_mmd=1.0,
        level_mmds=(0.1,) * len(unadjusted),
        p5_joint_p=None,
        p5_joint_mmd=None,
        p5_summary_ps=None,
        test_b_p_unadjusted=unadjusted,
        test_b_p_fwer=fwer,
    )


def _point(
    power: float, shares: tuple[float, ...], counts: Any, rho: float = 1e-3
) -> GridPointResult:
    return GridPointResult(
        rho=rho,
        n_replicates=100,
        test_a_power=power,
        test_a_power_ci=(0.0, 1.0),
        median_test_a_mmd=1.0,
        median_level_shares=shares,
        n_degenerate_shares=0,
        phase5_joint_power=None,
        phase5_joint_power_ci=None,
        median_phase5_joint_mmd=None,
        phase5_summary_powers=None,
        n_both_reject=None,
        n_test_a_only=None,
        n_phase5_only=None,
        n_neither=None,
        test_b_level_rejections=counts,
    )


def _curve(*points: GridPointResult) -> BracketCurveResult:
    return BracketCurveResult(
        c_phi=0.5,
        points=points,
        rho_star=None,
        rho_star_at_grid_floor=False,
        monotonic=True,
        phase5_rho_star=None,
        alpha=0.05,
        target_power=0.8,
        B=10_000,
        config_echo={},
    )


class TestTheMcNemarTest:
    def test_it_is_the_upper_binomial_tail_of_the_discordant_pairs(self) -> None:
        # 10 discordant replicates, 8 of them Bonferroni-only: P(X >= 8 | 10, 1/2).
        tail = sum(comb(10, k) for k in range(8, 11)) / 2**10
        assert mcnemar_one_sided_p(8, 2) == pytest.approx(tail)
        assert mcnemar_one_sided_p(2, 8) > 0.5
        assert mcnemar_one_sided_p(0, 0) == 1.0
        with pytest.raises(ValueError):
            mcnemar_one_sided_p(-1, 3)


class TestTheMechanismLevel:
    def test_the_largest_median_share_names_the_level(self) -> None:
        assert mechanism_level([0.1, 0.6, 0.3]) == 2
        assert mechanism_level([0.43, 0.11, 0.35, 0.05, 0.07]) == 1

    @pytest.mark.parametrize("shares", [[], [0.0, 0.0], [-0.1, 0.0], [0.5, float("nan")]])
    def test_a_point_that_locates_nothing_is_refused(self, shares: list[float]) -> None:
        with pytest.raises(ValueError):
            mechanism_level(shares)


class TestThePairedCounts:
    def test_hand_counts_at_alpha(self) -> None:
        # Two levels, L = 2, so Bonferroni rejects level n when 2·p_n < 0.05, i.e. p_n < 0.025.
        outcomes = [
            _outcome((0.010, 0.5), (0.040, 0.6)),  # level 1: both reject
            _outcome((0.020, 0.5), (0.060, 0.6)),  # level 1: Bonferroni only
            _outcome((0.030, 0.5), (0.045, 0.6)),  # level 1: maxT only
            _outcome((0.200, 0.01), (0.300, 0.02)),  # level 2: both
        ]
        assert paired_test_b_rejections(outcomes, alpha=0.05) == ((2, 2, 1, 1), (1, 1, 0, 0))

    def test_no_counts_when_a_replicate_did_not_record_test_b(self) -> None:
        bare = ReplicateOutcome(0.5, 0.0, (0.0,), None, None, None)
        assert paired_test_b_rejections([bare], alpha=0.05) is None


class TestTheCurveReading:
    def test_it_reads_the_first_point_reaching_the_target_at_the_largest_share(self) -> None:
        low = _point(0.5, (0.1, 0.7, 0.2), ((0, 0, 0, 0),) * 3, rho=1e-4)
        hit = _point(
            0.85, (0.2, 0.3, 0.5), ((80, 70, 0, 10), (60, 60, 0, 0), (40, 52, 12, 0)), rho=2e-4
        )
        past = _point(0.99, (0.1, 0.8, 0.1), ((0, 0, 50, 0),) * 3, rho=4e-4)
        reading = read_curve_trigger(_curve(low, hit, past), injection="(ii)")
        assert reading is not None
        assert (reading.rho, reading.level, reading.n_replicates) == (2e-4, 3, 100)
        assert (reading.bonferroni_only, reading.max_statistic_only) == (12, 0)
        assert reading.mcnemar_p == pytest.approx(0.5**12)
        assert reading.fired

    def test_no_crossing_means_no_reading_and_no_counts_is_refused(self) -> None:
        assert (
            read_curve_trigger(_curve(_point(0.5, (1.0,), ((0, 0, 0, 0),))), injection="x") is None
        )
        with pytest.raises(ValueError):
            read_curve_trigger(_curve(_point(0.9, (1.0,), None)), injection="x")


@pytest.mark.parametrize(
    ("bonferroni_only", "max_only", "fires"),
    [(5, 0, True), (4, 0, False), (3, 1, False)],  # p = 1/32, 1/16, 5/16
)
def test_the_reading_fires_below_the_mcnemar_level_only(
    bonferroni_only: int, max_only: int, fires: bool
) -> None:
    counts = ((50, 50 + bonferroni_only - max_only, bonferroni_only, max_only),)
    reading = read_curve_trigger(_curve(_point(0.9, (1.0,), counts)), injection="x")
    assert reading is not None and reading.fired is fires


class TestTheCellReading:
    def _record(
        self, r: int, shares: list[float], unadj: list[float], fwer: list[float]
    ) -> dict[str, Any]:
        return {
            "replicate": r,
            "total": 1.0,
            "level_share": shares,
            "test_b_p_unadjusted": unadj,
            "test_b_p_fwer": fwer,
        }

    def test_it_reads_the_cells_own_median_share(self) -> None:
        # Level 1 carries the median share; three levels, so Bonferroni needs p_1 < 0.05 / 3.
        records = [
            self._record(0, [0.6, 0.3, 0.1], [0.010, 0.4, 0.4], [0.020, 0.5, 0.5]),
            self._record(1, [0.5, 0.4, 0.1], [0.015, 0.4, 0.4], [0.070, 0.5, 0.5]),
            self._record(2, [0.1, 0.8, 0.1], [0.040, 0.4, 0.4], [0.030, 0.5, 0.5]),
        ]
        reading = read_cell_trigger(records, injection="push_0.1", alpha=0.05)
        assert reading.level == 1
        # r0 both; r1 Bonferroni only (0.045 < 0.05, 0.070 not); r2 maxT only.
        assert (reading.max_statistic_rejections, reading.bonferroni_rejections) == (2, 2)
        assert (reading.bonferroni_only, reading.max_statistic_only) == (1, 1)
        assert not reading.fired

    def test_a_record_without_test_b_p_values_is_refused(self) -> None:
        bare = {"replicate": 0, "total": 1.0, "level_share": [1.0]}
        with pytest.raises(ValueError):
            read_cell_trigger([bare], injection="x", alpha=0.05)
        with pytest.raises(ValueError):
            read_cell_trigger([], injection="x", alpha=0.05)


def test_the_control_is_bonferroni_if_any_reading_fires() -> None:
    def reading(p: float) -> TriggerReading:
        return TriggerReading("x", None, 2, 100, 50, 50, 0, 0, p, p < MCNEMAR_LEVEL)

    assert fallback_control([reading(0.5), reading(0.3)]) == "max_statistic"
    assert fallback_control([reading(0.5), reading(0.01)]) == "bonferroni"
    with pytest.raises(ValueError):
        fallback_control([])


def test_a_bracket_replicates_test_b_p_values_are_productions_on_the_same_draws() -> None:
    """The replicate reads Test B's p-values off Test A's permutations; production Test B on the
    same features and seed must give the same unadjusted and standardised-maxT p's."""
    spec = _ReplicateSpec(
        master_seed=31,
        arm=1,
        rho=0.05,
        c_phi=0.5,
        replicate=0,
        m_events=6,
        n_baseline_per_event=3,
        T_seconds=60,
        n_eggs=6,
        depth=5,
        B=199,
        chunk_size=64,
        with_phase5=False,
        sub_window_tau=3,
    )
    out = _run_replicate(spec)
    ev_seq, bl_seq, ta_seq, _ = _replicate_seed_seq(spec).spawn(4)
    common: dict[str, Any] = {
        "T_seconds": spec.T_seconds,
        "n_eggs": spec.n_eggs,
        "depth": spec.depth,
        "chunk_size": spec.chunk_size,
        "with_triples": False,
        "sub_window_tau": spec.sub_window_tau,
    }
    x, _, _ = _simulate_group(rho=spec.rho, n_windows=6, seed_seq=ev_seq, **common)
    y, _, _ = _simulate_group(rho=0.0, n_windows=18, seed_seq=bl_seq, **common)
    production = run_test_b_on_features(
        x,
        y,
        depth=5,
        T_seconds=60,
        c_phi=0.5,
        B=199,
        seed=int(ta_seq.generate_state(1, dtype=np.uint32)[0]),
        exploratory_reason="unit test — reference for the replicate's Test B p-values",
        tau=3,
    )
    assert out.test_b_p_unadjusted == tuple(
        production.level_p_values_unadjusted[n] for n in range(1, 6)
    )
    assert out.test_b_p_fwer == tuple(production.level_p_values[n] for n in range(1, 6))
    assert len(set(out.test_b_p_unadjusted or ())) > 1, "the fixture must separate the levels"
