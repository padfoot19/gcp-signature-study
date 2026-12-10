"""Tests for ``gcpsig.controls.runners.period_floors`` — §9.2's period floors found at lock.

Oracles:
- the draws against production's generators at a constant parameter, bit for bit
  (:class:`InterEggCorrelationGenerator`, :class:`MeanShiftGenerator`);
- the push's size against its definition: the event's Stouffer Z over its registered seconds is
  multiple · Z₀;
- the tiles against production's rule (:func:`schedule_tile_starts`) and the windows' own seconds;
- the crossing against a curve planted on the grid, worked by hand in log₁₀;
- the final check against the Wilson interval and the median rule computed from their definitions;
- a set: a strong spread carried by the sign-keeping half and a strong push by the sign-flipping
  half, through production's readings.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
import pandas as pd
import pytest

from gcpsig.anomaly.enrichment import EventWindow
from gcpsig.controls.anchor import GCP_ANCHOR_Z0, rho_window_equivalent
from gcpsig.controls.calibration_utils import MEDIAN_RELATIVE_SE
from gcpsig.controls.runners import period_floors as pf
from gcpsig.controls.runners.event_set_calibration import wilson_ci
from gcpsig.controls.synthetic import InterEggCorrelationGenerator, MeanShiftGenerator
from gcpsig.supervised.period_rule import schedule_tile_starts

REASON = "unit test of the period floors' producer"


def _w(event_id: int, start: str, seconds: int) -> EventWindow:
    t = pd.Timestamp(start, tz="UTC")
    return EventWindow(event_id=event_id, start=t, end=t + pd.Timedelta(seconds=seconds))


def _calendar() -> list[EventWindow]:
    """Event 1: one hour; event 2: 600 s, shorter than a tile; event 3: two windows of 900 s."""
    return [
        _w(1, "2010-03-01 10:00:00", 3_600),
        _w(2, "2010-04-01 12:00:00", 600),
        _w(3, "2010-05-01 08:00:00", 900),
        _w(3, "2010-05-01 20:00:00", 900),
    ]


class TestTheDraws:
    def test_the_spread_at_a_constant_rho_is_generator_ii(self) -> None:
        profile = np.full(300, 0.004)
        got = pf.draw_seconds("spread", profile, 8, np.random.SeedSequence(11))
        want = InterEggCorrelationGenerator(rho=0.004).generate(300, 8, seed=11)
        np.testing.assert_array_equal(got, want)

    def test_the_push_at_a_constant_shift_is_generator_i(self) -> None:
        profile = np.full(300, 0.3)
        got = pf.draw_seconds("push", profile, 8, np.random.SeedSequence(12))
        want = MeanShiftGenerator(delta_sigma=0.3).generate(300, 8, seed=12)
        np.testing.assert_array_equal(got, want)

    def test_the_push_puts_its_multiple_of_z0_in_the_registered_seconds(self) -> None:
        tiles = pf.event_tiles(_calendar())[0]
        n, m = 30, 1.7
        shift = pf.injection_profile("push", m, tiles, n)
        # Each egg's mean shift is in SD; the network z a second is √N·shift; Stouffer over S_e.
        stouffer = float(np.sum(math.sqrt(n) * shift) / math.sqrt(tiles.registered_seconds))
        assert stouffer == pytest.approx(m * GCP_ANCHOR_Z0, rel=1e-12)

    def test_the_spread_is_its_multiple_of_rho_w_on_registered_seconds_alone(self) -> None:
        tiles = pf.event_tiles(_calendar())[1]  # 600 s in a 900-s tile
        rho = pf.injection_profile("spread", 0.5, tiles, 30)
        level = 0.5 * rho_window_equivalent(30, 600.0)
        assert set(np.unique(rho)) == {0.0, level}
        assert int(np.count_nonzero(rho)) == 600

    def test_an_unknown_injection_or_a_negative_multiple_is_refused(self) -> None:
        tiles = pf.event_tiles(_calendar())[0]
        with pytest.raises(ValueError):
            pf.injection_profile("window", 1.0, tiles, 30)
        with pytest.raises(ValueError):
            pf.injection_profile("spread", -0.1, tiles, 30)


class TestTheTiles:
    def test_the_tiles_are_production_s_and_their_registered_seconds_the_windows(self) -> None:
        events = pf.event_tiles(_calendar())
        assert [e.event_id for e in events] == [1, 2, 3]
        one = pd.Timedelta(seconds=1)
        for e, windows in zip(events, ([0], [1], [2, 3]), strict=True):
            regs = [(_calendar()[i].start, _calendar()[i].end - one) for i in windows]
            assert e.starts == schedule_tile_starts(regs)
        assert [e.registered_seconds for e in events] == [3_600, 600, 1_800]
        assert [int(e.registered.sum()) for e in events] == [3_600, 600, 1_800]
        assert [len(e.starts) for e in events] == [4, 1, 2]

    def test_an_empty_calendar_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pf.event_tiles([])


class TestTheGrid:
    def test_seven_multiples_from_half_to_twice_the_provisional_point(self) -> None:
        multiples = [pf.multiple_at("spread", k) for k in pf.grid_exponents()]
        assert len(multiples) == 7
        assert multiples[0] == pytest.approx(0.354) and multiples[-1] == pytest.approx(1.416)
        assert multiples[3] == pytest.approx(0.708)
        ratios = np.diff(np.log(multiples))
        np.testing.assert_allclose(ratios, math.log(2) / 3)

    def test_the_extension_is_two_more_steps_on_the_short_side(self) -> None:
        searched = pf.grid_exponents()
        assert pf.extension_exponents(searched, "up") == (4, 5)
        assert pf.extension_exponents(searched, "down") == (-5, -4)


class TestTheCrossing:
    def test_the_crossing_is_linear_in_log10_between_the_bracketing_points(self) -> None:
        curve = [(0.5, 100, 200), (1.0, 150, 200), (2.0, 190, 200)]  # 0.50, 0.75, 0.95
        c = pf.read_crossing(curve)
        frac = (0.80 - 0.75) / (0.95 - 0.75)
        assert c.point == pytest.approx(10 ** (math.log10(1.0) + frac * math.log10(2.0)))
        assert c.short is None

    def test_a_curve_below_target_falls_short_upward_and_one_above_downward(self) -> None:
        assert pf.read_crossing([(0.5, 10, 200), (1.0, 100, 200)]).short == "up"
        assert pf.read_crossing([(0.5, 170, 200), (1.0, 190, 200)]).short == "down"

    def test_an_ill_formed_curve_is_refused(self) -> None:
        for curve in ([], [(1.0, 1, 2), (1.0, 2, 2)], [(1.0, 0, 0)]):
            with pytest.raises(ValueError):
                pf.read_crossing(curve)


def _records(injection: str, multiple: float, k: int, n: int, seed: int) -> list[dict[str, Any]]:
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        out.append(
            {
                "injection": injection,
                "multiple": multiple,
                "p_pair": 0.01 if i < k else 0.5,
                "statistic_keep": float(rng.normal(5e-6, 1e-6)),
                "statistic_flip": float(rng.normal(7e-6, 1e-6)),
                "test_c_auc": float(rng.normal(0.52, 0.01)),
                "phase5_statistic": float(rng.normal(1.4e-3, 2e-4)),
            }
        )
    return out


class TestTheFinalCheck:
    def test_a_run_at_0_80_passes_and_its_floors_are_the_medians(self) -> None:
        import statistics

        records = _records("spread", 0.7, 320, 400, 1)
        check = pf.final_check("spread", 0.7, records)
        assert check.passed and (check.rejections, check.sets) == (320, 400)
        assert check.wilson == wilson_ci(320, 400)
        assert check.medians["period_keep"] == statistics.median(
            r["statistic_keep"] for r in records
        )
        assert set(check.medians) == {"period_keep", "period_test_c_auc", "period_phase5"}

    def test_a_rate_whose_interval_misses_0_80_fails(self) -> None:
        assert not pf.final_check("push", 0.5, _records("push", 0.5, 280, 400, 2)).passed

    def test_a_median_too_noisy_for_the_rule_fails(self) -> None:
        records = _records("push", 0.5, 320, 400, 3)
        rng = np.random.default_rng(4)
        for r in records:
            r["statistic_flip"] = float(rng.normal(1e-7, 1e-5))  # a median near 0, wide spread
        check = pf.final_check("push", 0.5, records)
        assert not check.passed and check.relative_se["period_flip"] > MEDIAN_RELATIVE_SE

    def test_fewer_than_400_sets_or_a_foreign_set_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pf.final_check("spread", 0.7, _records("spread", 0.7, 300, 399, 5))
        records = _records("spread", 0.7, 320, 400, 6)
        records[0]["multiple"] = 0.8
        with pytest.raises(ValueError):
            pf.final_check("spread", 0.7, records)


class TestTheRefinement:
    CURVE = ((0.5, 100, 200), (1.0, 150, 200), (2.0, 190, 200))

    def test_a_first_pass_holds_its_floors(self) -> None:
        r = pf.compose_injection(
            "spread", self.CURVE, [(1.2, _records("spread", 1.2, 320, 400, 7))], extended=False
        )
        assert r.passed and not r.refined and set(r.floors) == set(pf.FLOORS_OF["spread"])

    def test_a_failure_then_a_pass_is_refined_and_passes(self) -> None:
        finals = [
            (1.2, _records("spread", 1.2, 280, 400, 8)),
            (1.3, _records("spread", 1.3, 322, 400, 9)),
        ]
        r = pf.compose_injection("spread", self.CURVE, finals, extended=False)
        assert r.passed and r.refined and len(r.finals) == 2

    def test_two_failures_fail_the_injection(self) -> None:
        finals = [
            (1.2, _records("spread", 1.2, 280, 400, 10)),
            (1.3, _records("spread", 1.3, 281, 400, 11)),
        ]
        r = pf.compose_injection("spread", self.CURVE, finals, extended=False)
        assert not r.passed and r.floors == {} and r.failure

    def test_a_third_final_run_is_refused(self) -> None:
        finals = [(1.2, _records("spread", 1.2, 280, 400, 12))] * 3
        with pytest.raises(ValueError):
            pf.compose_injection("spread", self.CURVE, finals, extended=False)

    def test_the_refined_curve_holds_the_failed_point(self) -> None:
        first = pf.final_check("spread", 1.2, _records("spread", 1.2, 280, 400, 13))
        curve = pf.refined_curve(self.CURVE, first)
        assert (1.2, 280, 400) in curve and len(curve) == 4


def _set_calendar() -> list[EventWindow]:
    """The three events above and seven of one tile, enough for Test C's five folds."""
    more = [_w(10 + i, f"2011-0{1 + i % 9}-1{i} 09:00:00", 900) for i in range(7)]
    return [*_calendar(), *more]


class TestOneSet:
    """Production's readings on a small calendar, eight eggs, declared exploratory.

    At these sizes each injection reaches its own half alone: the other half reads null (measured
    2026-11-30 at seed 2: a push of 6 gave p_keep 0.68, a spread of 20 p_flip 0.99), so a reading
    that mixed the halves up, or an injection on the wrong seconds, fails here.
    """

    def _set(self, injection: str, multiple: float, seed: int, b: int = 99) -> dict[str, Any]:
        return pf.run_set(
            pf.event_tiles(_set_calendar()),
            injection,
            multiple,
            c_phi=0.5,
            n_eggs=8,
            seed=np.random.SeedSequence(seed),
            n_permutations=b,
            exploratory_reason=REASON,
        )

    def test_a_spread_reaches_the_sign_keeping_half_alone(self) -> None:
        r = self._set("spread", 20.0, 2, b=999)
        assert r["carrying_half"] == "keep" and r["p_keep"] <= 0.01 < 0.05 < r["p_flip"]
        assert set(r) >= {"statistic_keep", "statistic_flip", "test_c_auc", "phase5_statistic"}

    def test_a_push_reaches_the_sign_flipping_half_alone(self) -> None:
        r = self._set("push", 6.0, 2, b=999)
        assert r["carrying_half"] == "flip" and r["p_flip"] <= 0.01 < 0.05 < r["p_keep"]

    def test_the_same_seed_draws_the_same_set(self) -> None:
        assert self._set("spread", 1.0, 3) == self._set("spread", 1.0, 3)
        assert self._set("spread", 1.0, 3) != self._set("spread", 1.0, 4)


def _run(spec: pf.RunSpec, rate: float, seed: int) -> list[dict[str, Any]]:
    """A run's planted records: the pair rejects in ``rate`` of its sets, the medians quiet."""
    rng = np.random.default_rng(seed)
    k = round(rate * spec.sets)
    return [
        {
            "replicate": i,
            "injection": spec.injection,
            "multiple": spec.multiple,
            "p_pair": 0.01 if i < k else 0.5,
            "statistic_keep": float(rng.normal(5e-6, 2e-7)),
            "statistic_flip": float(rng.normal(7e-6, 2e-7)),
            "test_c_auc": float(rng.normal(0.52, 0.002)),
            "phase5_statistic": float(rng.normal(1.4e-3, 2e-5)),
        }
        for i in range(spec.sets)
    ]


def _drive(rate_of: Any) -> dict[str, list[dict[str, Any]]]:
    """Run the rule to its end, each run's rate given by ``rate_of(spec, attempt)``."""
    runs: dict[str, list[dict[str, Any]]] = {}
    for step in range(10):
        due = pf.next_runs(runs)
        if not due:
            return runs
        for i, spec in enumerate(due):
            runs[spec.name] = _run(spec, rate_of(spec), 100 * step + i)
    raise AssertionError("the rule did not end")


def _logistic(centre: float) -> Any:
    def rate(spec: pf.RunSpec) -> float:
        if spec.stage == "final":
            return 0.80
        return float(1.0 / (1.0 + math.exp(-6.0 * math.log(spec.multiple / centre))))

    return rate


def _envelope(verdict: pf.PeriodFloorsVerdict) -> dict[str, Any]:
    import json

    return {
        "control_id": pf.CONTROL_ID,
        "result": json.loads(json.dumps(pf.asdict_result(verdict))),
    }


def _compose(runs: Any) -> pf.PeriodFloorsVerdict:
    return pf.compose_period_floors(
        runs,
        c_phi=0.5,
        n_eggs=30,
        m_events=464,
        registry_sha256="ab",
        left={223: pf.FEWER_THAN_FIVE_WEEKS},
    )


class TestTheSchedule:
    def test_the_search_first_then_a_final_run_at_the_crossing(self) -> None:
        first = pf.next_runs({})
        assert {s.stage for s in first} == {"search"} and len(first) == 14
        runs = {s.name: _run(s, _logistic(0.6)(s), i) for i, s in enumerate(first)}
        due = pf.next_runs(runs)
        assert [(s.stage, s.key, s.sets) for s in due] == [("final", 0, 400)] * 2
        want = pf.read_crossing(pf._curve("spread", runs)).point
        assert due[0].injection == "spread" and due[0].multiple == want

    def test_a_pass_ends_the_rule_with_the_final_medians_as_the_floors(self) -> None:
        runs = _drive(_logistic(0.6))
        verdict = _compose(runs)
        assert verdict.passed and verdict.floors is not None
        assert set(verdict.floors) == {
            "period_keep",
            "period_flip",
            "period_test_c_auc",
            "period_phase5",
        }
        final = runs["final_spread_+0"]
        import statistics

        assert verdict.floors["period_keep"] == statistics.median(
            r["statistic_keep"] for r in final
        )
        assert pf.period_floors_verdict_failures(_envelope(verdict), c_phi=0.5, n_eggs=30) == []

    def test_a_curve_short_of_0_80_is_extended_once_then_decides(self) -> None:
        def rate(spec: pf.RunSpec) -> float:
            if spec.stage == "final":
                return 0.70  # fails its check: no second final after the extension
            return 0.95 if spec.key >= 4 else 0.30

        runs = _drive(rate)
        assert {n for n in runs if n.startswith("extension_spread")} == {
            "extension_spread_+4",
            "extension_spread_+5",
        }
        assert "final_spread_+1" not in runs
        verdict = _compose(runs)
        assert not verdict.passed and verdict.floors is None
        assert pf.period_floors_verdict_failures(_envelope(verdict), c_phi=0.5, n_eggs=30) == []

    def test_a_failed_first_final_gets_one_more_at_the_crossing_read_again(self) -> None:
        def rate(spec: pf.RunSpec) -> float:
            if spec.stage == "final":
                return 0.70 if spec.key == 0 else 0.80
            return float(_logistic(0.6)(spec))

        runs = _drive(rate)
        assert "final_push_+1" in runs and "final_push_+2" not in runs
        verdict = _compose(runs)
        assert verdict.passed and verdict.injections["push"].refined
        assert pf.period_floors_verdict_failures(_envelope(verdict), c_phi=0.5, n_eggs=30) == []

    def test_a_composition_with_runs_still_due_is_refused(self) -> None:
        with pytest.raises(ValueError):
            _compose({})


class TestTheGateReadsTheVerdict:
    @pytest.fixture(scope="class")
    def envelope(self) -> dict[str, Any]:
        return _envelope(_compose(_drive(_logistic(0.6))))

    def test_the_verdict_it_was_written_as_has_no_failure(self, envelope: dict[str, Any]) -> None:
        assert pf.period_floors_verdict_failures(envelope, c_phi=0.5, n_eggs=30) == []

    def test_another_c_or_n_than_the_event_set_s_fails(self, envelope: dict[str, Any]) -> None:
        assert pf.period_floors_verdict_failures(envelope, c_phi=1.0, n_eggs=30)
        assert pf.period_floors_verdict_failures(envelope, c_phi=0.5, n_eggs=65)

    def test_a_tampered_verdict_fails(self, envelope: dict[str, Any]) -> None:
        import copy

        def failures(edit: Any) -> list[str]:
            e = copy.deepcopy(envelope)
            edit(e["result"])
            return pf.period_floors_verdict_failures(e, c_phi=0.5, n_eggs=30)

        assert failures(lambda r: r["floors"].__setitem__("period_keep", 1e-5))
        assert failures(lambda r: r["runs"].pop("search_push_+0"))
        assert failures(lambda r: r["runs"]["final_spread_+0"].pop())
        assert failures(lambda r: r["runs"]["final_spread_+0"].reverse())  # replicates out of order

        def flip(r: Any) -> None:
            record = r["runs"]["search_spread_-3"][0]
            record["p_pair"] = 0.5 if record["p_pair"] < 0.05 else 0.01

        assert failures(flip)  # a rate on the curve changed: the stored curve no longer composes
        assert failures(lambda r: r.__setitem__("passed", False))
        extra = copy.deepcopy(envelope["result"]["runs"]["final_spread_+0"])
        assert failures(lambda r: r["runs"].__setitem__("final_spread_+1", extra))
        moved = copy.deepcopy(envelope["result"]["runs"]["search_spread_+1"])
        for rec in moved:
            rec["multiple"] = 0.9
        assert failures(lambda r: r["runs"].__setitem__("search_spread_+1", moved))

    def test_another_control_id_fails(self, envelope: dict[str, Any]) -> None:
        assert pf.period_floors_verdict_failures(
            {**envelope, "control_id": "§9.2"}, c_phi=0.5, n_eggs=30
        )


class TestTheRuleIsTheSchedule:
    """A run the rule did not schedule cannot be composed, and an envelope holding one fails.

    The case only the schedule catches: after a passing first final, a second final run anyway
    and kept, a verdict composed honestly from it would read itself back.
    """

    def _with_extra_final(self) -> dict[str, list[dict[str, Any]]]:
        runs = _drive(_logistic(0.6))
        spec = pf.RunSpec("final", "spread", 1, float(runs["final_spread_+0"][0]["multiple"]), 400)
        return {**runs, spec.name: _run(spec, 0.81, 999)}

    def test_composing_an_unscheduled_run_is_refused(self) -> None:
        with pytest.raises(ValueError):
            _compose(self._with_extra_final())

    def test_an_envelope_holding_one_fails_even_if_it_reads_itself_back(self) -> None:
        runs = self._with_extra_final()
        honest = _envelope(_compose(_drive(_logistic(0.6))))
        honest["result"]["runs"] = json.loads(json.dumps(runs))
        assert pf.period_floors_verdict_failures(honest, c_phi=0.5, n_eggs=30)


class TestTheAdmittedCalendar:
    """An event with fewer than five admissible shadow weeks leaves the sets (amendment 2026-11-25,
    item 2), as production's rule leaves it on a gapless archive.

    Oracles, hand-derived from the rule (weeks ±1 to ±6; a week is admissible when every moved
    tile lies in the main set and shares no second with registered time):
    - #223's shape, two sessions on each of seven consecutive Saturdays: every shift of six weeks
      or less lands a Saturday on another of the seven at the same hour, so no week is admissible;
    - a one-hour event with registered time at its own hour on seven of its twelve weeks keeps
      exactly five, and on eight, four;
    - a window ending at the moved schedule's first second shares none of it (a calendar window's
      end is exclusive), and one ending a second later shares one.

    The production-scale oracle, run when this was written (not a test: the pinned calendar is not
    in the repository): on the registered calendar, #223 alone leaves and 23,235 of 23,291 tiles
    stay, the count of ``docs/phase3_diagnostics.md`` 2026-11-25 (second entry), made by
    ``scripts/study1_shadow_weeks.py``, an implementation of its own.
    """

    WEEK = pd.Timedelta(weeks=1)
    EVENT = "2009-06-06 10:00"

    def _blocked(self, weeks: list[int]) -> list[EventWindow]:
        t = pd.Timestamp(self.EVENT, tz="UTC")
        return [
            EventWindow(
                event_id=900 + k,
                start=t + k * self.WEEK,
                end=t + k * self.WEEK + pd.Timedelta(hours=1),
            )
            for k in weeks
        ]

    def test_223s_shape_admits_no_week_and_leaves(self) -> None:
        sessions = [
            _w(223, f"{day} {hour}:00", 3_600)
            for day in pd.date_range("2006-07-29", periods=7, freq="7D").strftime("%Y-%m-%d")
            for hour in ("10", "15")
        ]
        alone = [_w(5, "2008-03-12 12:00", 3_600)]
        kept, left = pf.admitted_calendar([*sessions, *alone], rejected=[])
        assert left == {223: pf.FEWER_THAN_FIVE_WEEKS}
        assert kept == alone

    @pytest.mark.parametrize(
        ("blocked", "leaves"),
        [([1, 2, 3, -1, -2, -3, -4], False), ([1, 2, 3, 4, -1, -2, -3, -4], True)],
    )
    def test_the_rejected_events_time_counts_and_five_is_the_line(
        self, blocked: list[int], leaves: bool
    ) -> None:
        event = [_w(7, self.EVENT, 3_600)]
        kept, left = pf.admitted_calendar(event, rejected=self._blocked(blocked))
        assert (left == {7: pf.FEWER_THAN_FIVE_WEEKS}) is leaves
        assert kept == ([] if leaves else event)
        # Registered time read from the calendar's own events counts the same.
        kept, left = pf.admitted_calendar([*event, *self._blocked(blocked)], rejected=[])
        assert (7 in left) is leaves

    @pytest.mark.parametrize(("extra", "leaves"), [(0, False), (1, True)])
    def test_a_window_ending_where_the_moved_schedule_starts_shares_no_second(
        self, extra: int, leaves: bool
    ) -> None:
        event = [_w(7, self.EVENT, 3_600)]
        first = schedule_tile_starts([(event[0].start, event[0].end - pd.Timedelta(seconds=1))])[0]
        at = pd.Timestamp(first) + 4 * self.WEEK
        touching = EventWindow(
            event_id=950, start=at - pd.Timedelta(hours=1), end=at + pd.Timedelta(seconds=extra)
        )
        five = self._blocked([1, 2, 3, -1, -2, -3, -4])
        _kept, left = pf.admitted_calendar(event, rejected=[*five, touching])
        assert (7 in left) is leaves

    def test_an_empty_calendar_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pf.admitted_calendar([], rejected=[])


class TestTheReadOnceTiles:
    """The geometry the floors, §6.8.6's period arm and §6.8.7's period reading are sized on
    (amendment 2026-12-09, seventh entry; draft [D-7], point 7): :func:`read_once_tiles`.

    Oracles, worked by hand from amendment 2026-12-09 (seventh entry)'s text. Three events on Monday
    1 March 2010 and no other registered time near, so each takes weeks (−1, 1, −2, 2, −3) and a
    tile of one is a tile of another exactly where their own tiles start at one second. Event 1,
    10:00 for an hour: tiles 10:00, 10:15, 10:30, 10:45. Event 2, 10:30 for an hour: 10:30, 10:45,
    11:00, 11:15, its first two event 1's last two in all six schedules. Event 3, 10:00 for half an
    hour: 10:00 and 10:15, both event 1's. Event 4, 10:05 for 900 s: one tile overlapping event 1's
    first by 600 s, kept. Event 5 on the main set's last day, 23:50 for 600 s: its one tile,
    centred, runs 23:47:30 to 00:02:29, past the set, so no position lies in it.
    """

    def _calendar(self) -> list[EventWindow]:
        return [
            _w(1, "2010-03-01 10:00:00", 3_600),
            _w(2, "2010-03-01 10:30:00", 3_600),
            _w(3, "2010-03-01 10:00:00", 1_800),
            _w(4, "2010-03-01 10:05:00", 900),
            _w(5, "2015-12-31 23:50:00", 600),
        ]

    def test_a_tile_another_block_reads_takes_its_position_out(self) -> None:
        kept, left = pf.read_once_positions(self._calendar(), rejected=[])
        assert {e: m.tolist() for e, m in kept.items()} == {
            1: [True] * 4,
            2: [False, False, True, True],
            4: [True],
        }
        assert left == {3: pf.TILES_READ_ONCE, 5: pf.NO_KEPT_POSITION}

    def test_the_tiles_are_the_kept_positions_and_s_e_is_the_event_s(self) -> None:
        tiles, left = pf.read_once_tiles(self._calendar(), rejected=[])
        whole = {t.event_id: t for t in pf.event_tiles(self._calendar())}
        assert [t.event_id for t in tiles] == [1, 2, 4]
        two = tiles[1]
        assert two.starts == whole[2].starts[2:]
        assert [s.strftime("%H:%M") for s in two.starts] == ["11:00", "11:15"]
        np.testing.assert_array_equal(two.registered, whole[2].registered[2:])
        assert two.registered_seconds == whole[2].registered_seconds == 3_600
        assert left == {3: pf.TILES_READ_ONCE, 5: pf.NO_KEPT_POSITION}

    def test_the_rejected_events_time_still_moves_the_weeks_first(self) -> None:
        """Five weeks are the first step: event 7's +1..+3 and −1..−4 blocked, as in
        :class:`TestTheAdmittedCalendar`, leave it fewer than five, before the read-once pass."""
        event = [_w(7, TestTheAdmittedCalendar.EVENT, 3_600)]
        blocked = TestTheAdmittedCalendar()._blocked([1, 2, 3, 4, -1, -2, -3, -4])
        tiles, left = pf.read_once_tiles(event, rejected=blocked)
        assert tiles == () and left == {7: pf.FEWER_THAN_FIVE_WEEKS}

    def test_kept_tiles_refuses_a_mask_of_another_length(self) -> None:
        one = pf.event_tiles(self._calendar())[0]
        with pytest.raises(ValueError):
            pf.kept_tiles(one, np.ones(3, dtype=bool))

    def test_an_empty_calendar_is_refused(self) -> None:
        with pytest.raises(ValueError):
            pf.read_once_tiles([], rejected=[])
