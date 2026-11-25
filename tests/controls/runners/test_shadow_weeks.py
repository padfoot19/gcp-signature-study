"""The shadow-week count: the tiles, the admission rule and the nearest-first choice.

Oracles, by part:

- **The tiles**: §5.3's centring worked by hand for windows longer, equal to and shorter than a
  tile; and, as a cross-check, the period-rule driver's own schedules on the same windows.
- **Admission**: tiles placed by hand against a registered window, a missing day and the main
  set's two ends, each on both sides of the boundary.
- **The choice**: events built so the admissible weeks are known — one at the main set's start,
  one with another event a week later, and one that recurs weekly, which admits none.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pandas as pd

from gcpsig.anomaly.enrichment import EventWindow

_ROOT = Path(__file__).parents[3]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _ROOT / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


sw = _load("study1_shadow_weeks")
period = _load("study1_period_rule")

WEEK = 7 * 86_400


def _t(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())


def test_a_long_window_holds_whole_tiles_centred_in_it() -> None:
    """3,900 s holds four tiles, starting ⌊3,900/2⌋ − ⌊3,600/2⌋ = 150 s in."""
    t = _t("2006-03-01T10:00:00")
    assert sw.tiles([(t, t + 3_900)]) == [
        (t + 150 + 900 * i, t + 150 + 900 * (i + 1)) for i in range(4)
    ]


def test_a_window_of_whole_tiles_is_tiled_exactly() -> None:
    t = _t("2006-03-01T10:00:00")
    assert sw.tiles([(t, t + 2_700)]) == [
        (t, t + 900),
        (t + 900, t + 1_800),
        (t + 1_800, t + 2_700),
    ]


def test_a_short_window_holds_one_tile_reaching_past_it() -> None:
    """600 s: one tile from 300 − 450 = −150 s, so 150 s either side of the window."""
    t = _t("2006-03-01T10:00:00")
    assert sw.tiles([(t, t + 600)]) == [(t - 150, t + 750)]
    assert sw.tiles([(t, t + 1_000)]) == [(t + 50, t + 950)]


def test_the_tiles_agree_with_the_period_rule_drivers_schedules() -> None:
    """Cross-check on the driver's own construction: counts and offsets, block by block."""
    rows = [
        (7, "2006-03-01T10:00:00", "2006-03-01T11:05:00"),
        (7, "2006-03-02T10:00:00", "2006-03-02T10:10:00"),
        (8, "2007-05-05T00:00:00", "2007-05-05T06:00:00"),
    ]
    calendar = [
        EventWindow(e, pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC")) for e, a, b in rows
    ]
    for schedule in period.schedules(calendar):
        windows = [(_t(a), _t(b)) for e, a, b in rows if e == schedule.event_id]
        mine = sw.tiles(windows)
        assert len(mine) == schedule.n_tiles
        firsts = [
            mine[sum(b.tiles for b in schedule.blocks[:i])][0] for i in range(len(schedule.blocks))
        ]
        assert [f - firsts[0] for f in firsts] == [b.offset for b in schedule.blocks]


def test_candidate_weeks_run_nearest_first_the_earlier_first() -> None:
    assert sw.candidate_weeks(3) == [-1, 1, -2, 2, -3, 3]
    assert len(sw.candidate_weeks()) == 12


def test_a_tile_overlapping_a_registered_window_is_refused_and_one_touching_it_is_not() -> None:
    t = _t("2006-03-01T10:00:00")
    cal = sw.Calendar([(t, t + 3_600)], missing=frozenset())
    assert not cal.admits((t + 3_599, t + 4_499))
    assert not cal.admits((t - 899, t + 1))
    assert cal.admits((t + 3_600, t + 4_500))
    assert cal.admits((t - 900, t))


def test_a_long_registered_window_is_found_from_far_inside_it() -> None:
    """A 42-day window starting long before the tile still refuses it."""
    t = _t("2006-07-01T00:00:00")
    cal = sw.Calendar(
        [(t, t + 42 * 86_400), (t + 50 * 86_400, t + 50 * 86_400 + 60)], missing=frozenset()
    )
    assert not cal.admits((t + 30 * 86_400, t + 30 * 86_400 + 900))


def test_a_tile_on_a_missing_day_is_refused_and_one_ending_at_its_midnight_is_not() -> None:
    day = datetime(2008, 7, 19, tzinfo=UTC).date()
    cal = sw.Calendar([], missing=frozenset({day}))
    midnight = _t("2008-07-19T00:00:00")
    assert not cal.admits((midnight - 450, midnight + 450))
    assert cal.admits((midnight - 900, midnight))
    assert cal.admits((midnight + 86_400, midnight + 86_400 + 900))


def test_the_main_sets_ends_bound_every_tile() -> None:
    cal = sw.Calendar([], missing=frozenset())
    assert not cal.admits((sw.MAIN_START - 1, sw.MAIN_START + 899))
    assert cal.admits((sw.MAIN_START, sw.MAIN_START + 900))
    assert not cal.admits((sw.MAIN_END - 899, sw.MAIN_END + 1))
    assert cal.admits((sw.MAIN_END - 900, sw.MAIN_END))


def test_an_event_at_the_main_sets_start_takes_its_five_later_weeks() -> None:
    t = _t("2000-01-03T12:00:00")
    event = [(t, t + 3_600)]
    cal = sw.Calendar(event, missing=frozenset())
    assert sw.shadow_weeks(sw.tiles(event), cal) == (1, 2, 3, 4, 5)


def test_another_event_a_week_later_moves_the_choice_on() -> None:
    t = _t("2006-03-01T10:00:00")
    event = [(t, t + 3_600)]
    cal = sw.Calendar([*event, (t + WEEK + 600, t + WEEK + 700)], missing=frozenset())
    assert sw.shadow_weeks(sw.tiles(event), cal) == (-1, -2, 2, -3, 3)


def test_a_weekly_event_admits_no_week_within_six() -> None:
    """Event #223's shape: the same hour on seven Saturdays."""
    t = _t("2006-07-29T12:30:00")
    event = [(t + k * WEEK, t + k * WEEK + 3_600) for k in range(7)]
    cal = sw.Calendar(event, missing=frozenset())
    assert sw.admissible_weeks(sw.tiles(event), cal.admits, sw.candidate_weeks()) == []
    assert sw.shadow_weeks(sw.tiles(event), cal) is None


def test_an_event_with_four_admissible_weeks_has_no_shadows() -> None:
    """Fewer than five leaves the period rule: four weeks free, the other eight blocked."""
    t = _t("2006-03-01T10:00:00")
    event = [(t, t + 900)]
    blocked = [(t + k * WEEK, t + k * WEEK + 900) for k in (-6, -5, -4, -3, 3, 4, 5, 6)]
    cal = sw.Calendar([*event, *blocked], missing=frozenset())
    assert sw.admissible_weeks(sw.tiles(event), cal.admits, sw.candidate_weeks()) == [-1, 1, -2, 2]
    assert sw.shadow_weeks(sw.tiles(event), cal) is None


def test_an_event_with_exactly_five_admissible_weeks_takes_all_five() -> None:
    t = _t("2006-03-01T10:00:00")
    event = [(t, t + 900)]
    blocked = [(t + k * WEEK, t + k * WEEK + 900) for k in (-6, -5, -4, 4, 5, 6, 3)]
    cal = sw.Calendar([*event, *blocked], missing=frozenset())
    assert sw.shadow_weeks(sw.tiles(event), cal) == (-1, 1, -2, 2, -3)


def test_a_start_shift_moves_both_ends() -> None:
    assert sw.moved((1_000, 1_900), "start_offset", -60.0) == (940, 1_840)


def test_a_duration_change_rescales_about_the_centre_by_the_whole_second_rule() -> None:
    """×1.25: 1,125 s from 450 − 562 = −112 s; ×0.75: 675 s from 450 − 337 = +113 s."""
    assert sw.moved((1_000, 1_900), "duration_scale", 1.25) == (888, 2_013)
    assert sw.moved((1_000, 1_900), "duration_scale", 0.75) == (1_113, 1_788)


def test_the_moves_are_productions_window_arithmetic() -> None:
    """Cross-check on ``Window``'s centred duration change, which Test D reads."""
    from gcpsig.supervised import test_d

    for label, (kind, magnitude) in test_d._PERTURBATIONS.items():
        if kind != "duration_scale":
            continue
        new = round(900 * magnitude)
        start, end = sw.moved((0, 900), kind, magnitude)
        assert (start, end - start) == (900 // 2 - new // 2, new), label


def test_registered_except_ignores_the_events_own_windows_only() -> None:
    t = _t("2006-03-01T10:00:00")
    own, other = (t, t + 3_600), (t + 3_000, t + 4_000)
    cal = sw.Calendar([own, other], missing=frozenset())
    assert not cal.registered_except((t, t + 900), [own])
    assert cal.registered_except((t + 2_700, t + 3_600), [own])
    assert cal.registered_except((t, t + 900), [])


def test_a_moved_shadow_tile_on_registered_time_drops_its_position_under_rule_b() -> None:
    """Another event 100 s after the +1 shadow's tile: +60 s falls short of it, ×1.25 reaches 113 s."""
    t = _t("2006-03-01T10:00:00")
    event = [(t, t + 900)]
    near = (t + WEEK + 1_000, t + WEEK + 1_060)
    cal = sw.Calendar([*event, near], missing=frozenset())
    out = sw.perturbation_losses({1: sw.tiles(event)}, {1: (1,)}, cal, {1: event})
    assert out["start+60s"]["positions_lost_B"] == 0
    assert out["duration*1.25"]["positions_lost_B"] == 1
    assert out["duration*1.25"]["positions_lost_A"] == 0
    assert out["duration*1.25"]["events_emptied_B"] == 1


def test_a_moved_tile_leaving_the_main_set_drops_its_position_under_every_rule() -> None:
    t = sw.MAIN_START + 30
    event = [(t, t + 900)]
    cal = sw.Calendar(event, missing=frozenset())
    out = sw.perturbation_losses({1: sw.tiles(event)}, {1: (1,)}, cal, {1: event})
    assert out["start-60s"]["positions_lost_A"] == 1
    assert out["start+60s"]["positions_lost_A"] == 0


def test_rule_c_reads_the_event_tile_against_other_events_only() -> None:
    t = _t("2006-03-01T10:00:00")
    event = [(t, t + 900)]
    concurrent = (t + 800, t + 1_000)
    cal = sw.Calendar([*event, concurrent], missing=frozenset())
    out = sw.perturbation_losses({1: sw.tiles(event)}, {1: (2,)}, cal, {1: event})
    assert out["duration*0.75"]["positions_lost_C"] == 0
    assert out["start-60s"]["positions_lost_C"] == 1
    assert out["start-60s"]["positions_lost_B"] == 0


def test_a_moved_tile_onto_a_missing_day_drops_its_position() -> None:
    """The +1 shadow's tile ends 30 s before a missing day: +60 s reaches into it, −60 s does not."""
    midnight = _t("2008-07-19T00:00:00")
    t = midnight - WEEK - 930
    event = [(t, t + 900)]
    cal = sw.Calendar(event, missing=frozenset({datetime(2008, 7, 19, tzinfo=UTC).date()}))
    out = sw.perturbation_losses({1: sw.tiles(event)}, {1: (1,)}, cal, {1: event})
    assert out["start+60s"]["positions_lost_A"] == 1
    assert out["start-60s"]["positions_lost_A"] == 0
