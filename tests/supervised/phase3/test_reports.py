"""Phase 3's reports: §8's arms table, the exclusions and counts, the echo, S and Test D's curve.

Oracles: S's definition, ``mean_t z_net(t)²``, on whole-window signatures of known series; a
direct permutation count on the same draws; ``run_test_a_on_features`` on the same rows (an arm or
stratum adds nothing to the test); and §8's reading of each arm-headline pairing.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from gcpsig.eventset.matching import MatchedWindow
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import ProtocolViolationError
from gcpsig.paths.signature import truncated_signature
from gcpsig.paths.transforms import lift_to_path
from gcpsig.supervised.period_rule import PeriodResult
from gcpsig.supervised.phase3 import reports as rp
from gcpsig.supervised.phase3.features import ContrastFeatures
from gcpsig.supervised.phase3.run import Phase3Config
from gcpsig.supervised.test_a import run_test_a_on_features

DIM6 = sum(4**n for n in range(1, 7))
DIM5 = sum(4**n for n in range(1, 6))
CONFIG = Phase3Config(
    c_phi=0.5,
    effect_threshold=1e-3,
    auc_floor=0.54,
    period_floor_keep=4.528e-6,
    period_floor_flip=7.403e-6,
    period_auc_floor=0.5241,
    B=200,
    exploratory_reason="unit test",
)


def _contrast(arm: str = "primary", n_e: int = 12, per: int = 4, seed: int = 0) -> ContrastFeatures:
    rng = np.random.default_rng(seed)
    events = rng.standard_normal((n_e, DIM6)) * 0.1 + 0.02
    baselines = rng.standard_normal((n_e * per, DIM6)) * 0.1
    return ContrastFeatures(
        duration_seconds=900,
        tau=3,
        arm=arm,
        event_ids=tuple(range(n_e)),
        baseline_event_ids=tuple(i // per for i in range(n_e * per)),
        events=events,
        baselines=baselines,
        echo_event_rows=tuple(range(n_e - 2)),
        echo_baseline_rows=tuple(range(n_e * per - 3)),
        echo_events=events[: n_e - 2],
        echo_baselines=baselines[: n_e * per - 3],
    )


class TestTheNetworkVariance:
    def test_it_is_mean_z_squared_read_off_the_whole_window_signature(self) -> None:
        rng = np.random.default_rng(1)
        series = [rng.standard_normal(60) * s for s in (0.5, 1.0, 2.0)]
        rows = np.vstack([truncated_signature(lift_to_path(z, T=60.0), 6) for z in series])
        np.testing.assert_allclose(
            rp.window_netvar(rows, T_seconds=60), [np.mean(z**2) for z in series], rtol=1e-12
        )

    def test_rows_too_short_or_a_non_positive_t_are_refused(self) -> None:
        with pytest.raises(ValueError):
            rp.window_netvar(np.zeros((2, 10)), T_seconds=60)
        with pytest.raises(ValueError):
            rp.window_netvar(np.zeros((2, DIM6)), T_seconds=0)


def _netvar_rows(values: np.ndarray, T: int) -> np.ndarray:
    rows = np.zeros((values.size, DIM6))
    rows[:, 4 + 1 * 4 + 3] = values * T  # S^(S_lead, S_lag); S^(S_lag, S_lead) left at 0
    return rows


class TestTheSignedShift:
    def test_the_statistic_and_both_p_values_are_one_streams_counts(self) -> None:
        x, y = np.array([1.3, 1.1, 1.4, 1.2]), np.array([1.0, 0.9, 1.1, 1.0, 0.95, 1.05])
        out = rp.signed_shift(
            _netvar_rows(x, 900),
            _netvar_rows(y, 900),
            T_seconds=900,
            B=500,
            seed=9,
            exploratory_reason="unit test",
        )
        assert out.statistic == pytest.approx(x.mean() - y.mean())
        pooled, rng = np.concatenate([x, y]), np.random.default_rng(9)
        perm = []
        for _ in range(500):
            idx = rng.permutation(10)
            perm.append(pooled[idx[:4]].mean() - pooled[idx[4:]].mean())
        perm_a = np.asarray(perm)
        assert out.p_excess == pytest.approx((1 + np.sum(perm_a >= out.statistic - 1e-12)) / 501)
        assert out.p_deficit == pytest.approx((1 + np.sum(perm_a <= out.statistic + 1e-12)) / 501)
        assert out.direction == "excess" and (out.n_events, out.n_baselines) == (4, 6)

    def test_the_direction_reading(self) -> None:
        high, low = np.full(6, 2.0) + np.arange(6) * 1e-3, np.full(12, 1.0) + np.arange(12) * 1e-3
        kw: dict[str, Any] = {
            "T_seconds": 900,
            "B": 400,
            "seed": 3,
            "exploratory_reason": "unit test",
        }
        deficit = rp.signed_shift(
            _netvar_rows(low[:6], 900), _netvar_rows(high.repeat(2), 900), **kw
        )
        assert deficit.statistic < 0 and deficit.direction == "deficit"
        # Events drawn from the baselines' own values: S = 0, neither tail small.
        same = np.array([1.0, 1.1, 0.9, 1.05, 0.95, 1.0])
        flat = rp.signed_shift(_netvar_rows(same, 900), _netvar_rows(np.tile(same, 2), 900), **kw)
        assert flat.direction == "indeterminate"

    def test_b_below_the_floor_needs_its_reason(self) -> None:
        rows = _netvar_rows(np.ones(4), 900)
        with pytest.raises(ProtocolViolationError):
            rp.signed_shift(rows, rows, T_seconds=900, B=100, seed=0)

    def test_its_seed_is_its_own_stream(self) -> None:
        assert rp.signed_shift_seed(CONFIG) == rp.signed_shift_seed(CONFIG)
        assert rp.SIGNED_SHIFT_STREAM not in (6_301, 7_101, 7_201)


def _period(p_pair: float, *, half: str = "flip", test_b_p: float = 0.04) -> PeriodResult:
    """A period reading on an arm: only the fields the arm's rows read are other than filler."""
    return PeriodResult(
        statistic_keep=1e-6,
        statistic_flip=3e-6,
        p_keep=0.5,
        p_flip=p_pair / 2,
        p_pair=p_pair,
        carrying_half=half,  # type: ignore[arg-type]
        statistic_whole=4e-6,
        p_whole=0.3,
        level_statistics=(0.0,) * 5,
        test_b_p=test_b_p,
        level_p_unadjusted=(0.5, 0.01, 0.5, 0.5, 0.5),
        interval=(0.0, 1.0),
        n_blocks=7,
        n_permutations=200,
    )


class TestTheArms:
    """§8's arms under both window rules (amendment 2026-11-26, second entry)."""

    def test_an_arm_row_is_the_tests_own_run_where_the_central_window_carries(self) -> None:
        arm = _contrast("out_of_bound_excluded", seed=4)
        rows = rp.arm_rows_two_rules(
            arm,
            _period(1.0),
            CONFIG,
            headline_p={"A": 0.001, "B": 0.001, "C": 0.001},
            test_c=(0.6, 0.3, 0.55, 0.9),
        )
        direct = run_test_a_on_features(
            arm.events[:, :DIM5],
            arm.baselines[:, :DIM5],
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=200,
            seed=None,
            exploratory_reason="unit test",
        )
        assert [r.test for r in rows] == ["A", "B", "C"]
        assert [r.carrier for r in rows] == ["central"] * 3
        assert rows[0].statistic == direct.mmd_squared
        assert rows[0].p_value == min(1.0, 2.0 * direct.p_value)
        assert (rows[0].n_events, rows[0].n_baselines) == (12, 48)
        assert (rows[2].statistic, rows[2].p_value) == (0.6, 0.6)
        assert rows[2].reading.startswith("does not reject where the headline does")

    def test_where_the_period_pair_is_smaller_the_period_rule_carries_each_row(self) -> None:
        arm = _contrast("error_list", seed=4)
        period = _period(0.004, test_b_p=0.03)
        rows = rp.arm_rows_two_rules(
            arm,
            period,
            CONFIG,
            headline_p={"A": 0.5, "B": 0.5, "C": 0.5},
            test_c=(0.6, 0.3, 0.7, 0.002),
        )
        assert [r.carrier for r in rows] == ["period"] * 3
        assert (rows[0].statistic, rows[0].p_value) == (3e-6, 0.008)
        assert (rows[0].n_events, rows[0].n_baselines) == (7, 35)
        assert (rows[1].statistic, rows[1].p_value) == (3e-6, 0.03)
        assert (rows[2].statistic, rows[2].p_value) == (0.7, 0.004)
        assert rows[0].reading.startswith("rejects where the headline does not")

    def test_test_b_reads_the_registered_family_wise_control_on_the_period_rule(self) -> None:
        from dataclasses import replace

        rows = rp.arm_rows_two_rules(
            _contrast("error_list", seed=4),
            _period(0.004, test_b_p=0.03),
            replace(CONFIG, test_b_family_wise="bonferroni"),
            headline_p={"A": 0.5, "B": 0.5, "C": 0.5},
        )
        assert rows[1].p_value == pytest.approx(0.05)
        assert [r.test for r in rows] == ["A", "B"]

    @pytest.mark.parametrize(
        ("arm_p", "headline_p", "start"),
        [
            (0.01, 0.5, "rejects where the headline does not"),
            (0.5, 0.01, "does not reject where the headline does"),
            (0.01, 0.01, "agrees"),
            (0.5, 0.5, "agrees"),
        ],
    )
    def test_section_8s_reading(self, arm_p: float, headline_p: float, start: str) -> None:
        assert rp._reading(arm_p, headline_p).startswith(start)

    def test_the_primary_or_another_t_is_not_an_arm(self) -> None:
        with pytest.raises(ValueError):
            rp.arm_rows_two_rules(
                _contrast(), _period(1.0), CONFIG, headline_p={"A": 0.1, "B": 0.1, "C": 0.1}
            )

    def test_the_strata_re_read_the_headline_within_each(self) -> None:
        contrast = _contrast(seed=5)
        eggs = {e: (10 if e < 6 else 30) for e in contrast.event_ids}
        rows = rp.strata_rows(contrast, CONFIG, active_eggs=eggs, headline_p=0.2)
        assert [r.arm for r in rows] == ["active eggs [4, 15)", "active eggs [15, 40)"]
        direct = run_test_a_on_features(
            contrast.events[:6, :DIM5],
            contrast.baselines[:24, :DIM5],
            depth=5,
            T_seconds=900,
            c_phi=0.5,
            kernel="linear",
            B=200,
            seed=None,
            exploratory_reason="unit test",
        )
        assert (rows[0].p_value, rows[0].n_events, rows[0].n_baselines) == (direct.p_value, 6, 24)
        assert rp.ArmsTable(tuple(rows)).count == 2
        with pytest.raises(ValueError):
            rp.strata_rows(contrast, CONFIG, active_eggs={0: 10}, headline_p=0.2)


def test_the_exclusion_report_counts_what_it_names() -> None:
    t0 = datetime(2005, 3, 1, 12, tzinfo=timezone.utc)

    def planned(event: int, sub: bool) -> PlannedWindow:
        return PlannedWindow(event, 900, t0 + timedelta(days=event), "main", sub, False)

    def matched(n: int, pool: int, pool_wo: int, pool_ws: int) -> MatchedWindow:
        return MatchedWindow(
            t0, 900, 3, tuple(t0 - timedelta(days=i + 1) for i in range(n)), pool, pool_wo, pool_ws
        )

    pairs = [
        (planned(1, True), matched(10, 40, 40, 40)),
        (planned(2, False), matched(7, 7, 30, 7)),
        (planned(3, False), matched(6, 6, 6, 6)),
        (planned(6, False), matched(5, 5, 5, 25)),
    ]
    admission = SimpleNamespace(
        excluded=(
            SimpleNamespace(
                event_id=9, duration_seconds=900, tau=15, rule="no_complete_subpath", detail="d"
            ),
        ),
        null_stratum=(planned(8, False),),
    )
    plan_ex = [SimpleNamespace(event=5, duration_seconds=None, rule="reads_two_sets", detail="d")]
    report: dict[str, Any] = rp.exclusion_report(
        plan_ex,  # type: ignore[arg-type]
        [admission],  # type: ignore[list-item]
        pairs,
        [(planned(4, False), 3)],
    )
    assert [e["event"] for e in report["excluded"]] == [5, 9, 4]
    assert report["excluded"][2]["rule"] == "no_matched_baseline"
    assert report["null_stratum_events"] == [8]
    assert (report["sub_duration_count"], report["short_matches"]) == (1, 3)
    assert report["short_because_of_criterion_5"] == 1  # event 2: thirty without criterion 5
    assert report["short_because_of_criterion_6"] == 1  # event 6: 25 without criterion 6


def test_the_echo_reports_its_left_out_windows() -> None:
    contrast = _contrast(seed=6)
    report = rp.echo_report(contrast, CONFIG)
    assert report["left_out"] == {"events": 2, "baselines": 3}
    direct = run_test_a_on_features(
        contrast.echo_events[:, :DIM5],
        contrast.echo_baselines[:, :DIM5],
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        kernel="linear",
        B=200,
        seed=None,
        exploratory_reason="unit test",
    )
    assert report["test_a"] == {"statistic": direct.mmd_squared, "p_value": direct.p_value}


def test_the_robustness_curve_reads_every_perturbation() -> None:
    def a(t: int, m: float, p: float) -> SimpleNamespace:
        return SimpleNamespace(T_seconds=t, mmd_squared=m, p_value=p)

    result = SimpleNamespace(
        unperturbed_result=a(900, 1e-3, 0.001),
        perturbation_results={"start+60s": a(900, 9e-4, 0.002), "duration*0.5": a(450, 5e-4, 0.03)},
        band_consistency={"start+60s": True, "duration*0.5": False},
        excluded_events={"duration*0.5": {4: "null_fraction"}},
    )
    curve = rp.robustness_curve(result)  # type: ignore[arg-type]
    assert [r["perturbation"] for r in curve] == ["registered", "start+60s", "duration*0.5"]
    assert curve[2] == {
        "perturbation": "duration*0.5",
        "T_seconds": 450,
        "mmd_squared": 5e-4,
        "p_value": 0.03,
        "decides": False,
        "same_band": False,
        "excluded": {"4": "null_fraction"},
    }
    # §6.4's criterion reads the four smallest perturbations (amendment 2026-11-18): the curve
    # marks them, and neither the registered row nor a larger perturbation.
    assert [r["decides"] for r in curve] == [False, True, False]


def test_the_null_stratum_reads_test_a_against_its_own_baselines() -> None:
    stratum = _contrast(seed=7, n_e=3)
    report = rp.null_stratum_report(stratum, CONFIG)
    direct = run_test_a_on_features(
        stratum.events[:, :DIM5],
        stratum.baselines[:, :DIM5],
        depth=5,
        T_seconds=900,
        c_phi=0.5,
        kernel="linear",
        B=200,
        seed=None,
        exploratory_reason="unit test",
    )
    assert report == {
        "events": [0, 1, 2],
        "n_baselines": 12,
        "test_a": {"statistic": direct.mmd_squared, "p_value": direct.p_value},
    }
    assert rp.null_stratum_report(_contrast(seed=7, n_e=1), CONFIG)["test_a"] is None
