"""Tests for ``gcpsig.eventset.plan`` — the event set and its T-windows, from the registry.

Oracles: §5.3's placement written out by hand (a registered window of L seconds starts its
T-window ⌊L/2⌋ − ⌊T/2⌋ seconds after its own start), §4.3's date ranges, and §4.2's rules as the
pre-registration states them (amendment 2026-11-14 for the set and the Include column's reach).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from gcpsig.acquisition.registry import (
    EventRecord,
    EventRegistry,
    IncludeStatus,
    ParseError,
    load_event_registry,
)
from gcpsig.eventset.plan import LOCKED_DURATIONS, PlannedWindow, SampleSet, plan_event_windows

UTC = timezone.utc
TS = (60, 300, 900, 3600)


def _event(
    event_id: int,
    start: datetime,
    end: datetime,
    *,
    recipe: str = "Stouffer Z Meanshift",
    include_status: IncludeStatus = "accepted",
    windows: tuple[tuple[datetime, datetime], ...] | None = None,
) -> EventRecord:
    return EventRecord(
        id=event_id,
        asterisk=False,
        description=f"e{event_id}",
        windows=windows if windows is not None else ((start, end),),
        resolution="1-sec",
        recipe=recipe,
        statistic="Chisquare 600 df weight",
        include_status=include_status,
        include_note=None,
        include_hedged=False,
        is_excluded=include_status == "rejected",
    )


def _at(
    year: int, month: int, day: int, hour: int = 0, minute: int = 0, second: int = 0
) -> datetime:
    return datetime(year, month, day, hour, minute, second, tzinfo=UTC)


def _starts(plan_windows: tuple[PlannedWindow, ...]) -> dict[int, datetime]:
    return {w.duration_seconds: w.t_start for w in plan_windows}


def test_the_durations_are_section_5_3s() -> None:
    assert LOCKED_DURATIONS == TS


class TestPlacementAndSet:
    def test_a_six_hour_event_is_centred_at_each_t(self) -> None:
        # L = 21,600 s, so the T-window starts 10,800 − T//2 seconds after 12:00.
        plan = plan_event_windows(
            EventRegistry(events=(_event(1, _at(2005, 6, 1, 12), _at(2005, 6, 1, 17, 59, 59)),))
        )
        assert _starts(plan.windows) == {
            t: _at(2005, 6, 1, 12) + timedelta(seconds=10_800 - t // 2) for t in TS
        }
        assert {w.sample_set for w in plan.windows} == {"main"}
        assert not any(w.sub_duration for w in plan.windows)
        assert plan.excluded == ()

    def test_a_t_longer_than_the_registered_window_is_sub_duration(self) -> None:
        # L = 600 s: T = 900 and 3600 exceed it.
        plan = plan_event_windows(
            EventRegistry(events=(_event(2, _at(2006, 3, 1, 10), _at(2006, 3, 1, 10, 9, 59)),))
        )
        assert {w.duration_seconds: w.sub_duration for w in plan.windows} == {
            60: False,
            300: False,
            900: True,
            3600: True,
        }
        assert _starts(plan.windows)[3600] == _at(2006, 3, 1, 10) + timedelta(seconds=300 - 1800)

    def test_sub_duration_reads_the_window_centred_on_not_the_event(self) -> None:
        """Two windows of 600 s and 7,200 s: the median second is in the second, so T = 900 is
        not sub-duration although the first window is shorter than it."""
        windows = (
            (_at(2007, 5, 1, 1), _at(2007, 5, 1, 1, 9, 59)),
            (_at(2007, 5, 1, 4), _at(2007, 5, 1, 5, 59, 59)),
        )
        plan = plan_event_windows(
            EventRegistry(events=(_event(3, _at(2007, 5, 1), _at(2007, 5, 1), windows=windows),))
        )
        by_t = {w.duration_seconds: w for w in plan.windows}
        assert not by_t[900].sub_duration and not by_t[3600].sub_duration
        assert by_t[900].t_start == _at(2007, 5, 1, 4) + timedelta(seconds=3600 - 450)

    def test_a_new_year_event_spanning_two_sets_takes_its_centred_windows_set(self) -> None:
        """#42's shape: 1999-12-31 09:30 to 2000-01-01 12:29:59, L = 97,200 s, centred at
        23:00 on the 31st, so every T-window lies in the tuning set."""
        plan = plan_event_windows(
            EventRegistry(
                events=(_event(42, _at(1999, 12, 31, 9, 30), _at(2000, 1, 1, 12, 29, 59)),)
            )
        )
        assert {w.sample_set for w in plan.windows} == {"tuning"} and len(plan.windows) == 4

    def test_a_window_reading_two_sets_at_one_t_is_excluded_at_that_t_only(self) -> None:
        # Centre 23:45:00 on 1999-12-31: the T = 3600 window runs 23:15:00 to 00:14:59, from the
        # tuning set into the main set.
        plan = plan_event_windows(
            EventRegistry(events=(_event(5, _at(1999, 12, 31, 22), _at(2000, 1, 1, 1, 29, 59)),))
        )
        assert sorted(w.duration_seconds for w in plan.windows) == [60, 300, 900]
        assert {w.sample_set for w in plan.windows} == {"tuning"}
        ((excluded),) = plan.excluded
        assert (excluded.event, excluded.duration_seconds, excluded.rule) == (
            5,
            3600,
            "reads_two_sets",
        )

    def test_the_end_of_2014_is_inside_the_main_set(self) -> None:
        """Amendment 2026-11-15: 2015 is the main set's last year, so the same window a year-end
        later reads one set at every T. Until then its T = 3600 window read two and was excluded."""
        plan = plan_event_windows(
            EventRegistry(events=(_event(5, _at(2014, 12, 31, 22), _at(2015, 1, 1, 1, 29, 59)),))
        )
        assert sorted(w.duration_seconds for w in plan.windows) == [60, 300, 900, 3600]
        assert {w.sample_set for w in plan.windows} == {"main"}
        assert plan.excluded == ()

    def test_a_window_past_the_end_of_2015_reads_outside_the_archive(self) -> None:
        # Centre 23:45:00 on 2015-12-31: the T = 3600 window runs into 2016, which no set holds.
        plan = plan_event_windows(
            EventRegistry(events=(_event(5, _at(2015, 12, 31, 22), _at(2016, 1, 1, 1, 29, 59)),))
        )
        assert sorted(w.duration_seconds for w in plan.windows) == [60, 300, 900]
        assert {w.sample_set for w in plan.windows} == {"main"}
        assert [(x.duration_seconds) for x in plan.excluded] == [3600]

    def test_a_window_before_the_tuning_set_reads_no_set(self) -> None:
        plan = plan_event_windows(
            EventRegistry(events=(_event(6, _at(1998, 7, 1), _at(1998, 7, 1, 5, 59, 59)),))
        )
        assert plan.windows == ()
        assert {(x.duration_seconds, x.rule) for x in plan.excluded} == {
            (t, "outside_every_set") for t in TS
        }


class TestTheEventsPlanned:
    def test_an_event_gcp_rejects_is_planned_and_marked(self) -> None:
        """§4.2: the Include column enters Phase 4's event set and no other analysis."""
        plan = plan_event_windows(
            EventRegistry(
                events=(_event(7, _at(2003, 1, 5), _at(2003, 1, 5, 6), include_status="rejected"),)
            )
        )
        assert len(plan.windows) == 4 and all(w.include_rejected for w in plan.windows)

    @pytest.mark.parametrize("recipe", ["", "  ", "?", "unclear", " Unclear "])
    def test_a_blank_or_non_answer_recipe_excludes_the_event_at_every_t(self, recipe: str) -> None:
        plan = plan_event_windows(
            EventRegistry(events=(_event(8, _at(2003, 1, 5), _at(2003, 1, 5, 6), recipe=recipe),))
        )
        assert plan.windows == ()
        ((x,),) = (plan.excluded,)
        assert (x.event, x.duration_seconds, x.rule) == (8, None, "unspecified_recipe")

    def test_an_event_with_no_window_is_excluded(self) -> None:
        plan = plan_event_windows(
            EventRegistry(events=(_event(9, _at(2003, 1, 5), _at(2003, 1, 5), windows=()),))
        )
        assert [x.rule for x in plan.excluded] == ["no_window"]

    def test_a_row_that_did_not_parse_is_counted(self) -> None:
        registry = EventRegistry(
            events=(),
            parse_errors=(ParseError(row_index=19, raw_num="19", message="cannot resolve"),),
        )
        ((x,),) = (plan_event_windows(registry).excluded,)
        assert (x.event, x.duration_seconds, x.rule) == ("19", None, "parse_failure")

    def test_windows_come_in_registry_order_then_t(self) -> None:
        events = (
            _event(20, _at(2004, 2, 1), _at(2004, 2, 1, 6)),
            _event(10, _at(2004, 1, 1), _at(2004, 1, 1, 6)),
        )
        plan = plan_event_windows(EventRegistry(events=events))
        assert [(w.event_id, w.duration_seconds) for w in plan.windows] == [
            (i, t) for i in (10, 20) for t in TS
        ]
        assert [w.event_id for w in plan.of("main", 900)] == [10, 20]
        assert plan.of("tuning", 900) == ()

    def test_two_rows_with_one_number_are_refused(self) -> None:
        e = _event(11, _at(2004, 1, 1), _at(2004, 1, 1, 6))
        with pytest.raises(ValueError):
            plan_event_windows(EventRegistry(events=(e, e)))

    @pytest.mark.parametrize("durations", [(), (0,), (-60,), (60, 60)])
    def test_durations_must_be_distinct_and_positive(self, durations: tuple[int, ...]) -> None:
        with pytest.raises(ValueError):
            plan_event_windows(EventRegistry(events=()), durations=durations)


class TestAWindowTwoEventsRegisterIsReadOnce:
    """§4.2 as the owner decided on 2026-12-08 (item 25 (a)): "A window two events register
    identically is read once ... The first event in registry order keeps the window, and the other
    is reported by id and read nowhere. Windows that only partly overlap are each kept, and the
    overlaps are disclosed: the pairs, and the seconds they share at each T." Oracle: that text,
    with each T-window's seconds counted by hand from §5.3's placement."""

    def test_the_second_of_two_identical_registrations_is_read_through_the_first(self) -> None:
        start, end = _at(2004, 3, 1, 9), _at(2004, 3, 1, 14, 59, 59)
        plan = plan_event_windows(
            EventRegistry(events=(_event(31, start, end), _event(30, start, end)))
        )
        for t in TS:
            assert [w.event_id for w in plan.of("main", t)] == [30]
            assert plan.event_ids("main", t) == (30, 31)
        assert [(r.event_id, r.read_by) for r in plan.read_once] == [(31, 30)]
        ((x,),) = (plan.excluded,)
        assert (x.event, x.duration_seconds, x.rule) == (31, None, "identical_window")
        assert plan.overlaps == ()
        assert plan.window_sharing("main") == {
            "read_once": [{"event": 31, "read_by": 30}],
            "partial_overlaps": [],
        }

    def test_every_later_copy_is_read_through_the_first(self) -> None:
        start, end = _at(2004, 3, 1, 9), _at(2004, 3, 1, 14, 59, 59)
        plan = plan_event_windows(
            EventRegistry(events=tuple(_event(i, start, end) for i in (52, 50, 51)))
        )
        assert [w.event_id for w in plan.of("main", 900)] == [50]
        assert [(r.event_id, r.read_by) for r in plan.read_once] == [(51, 50), (52, 50)]

    def test_registrations_are_compared_as_sets_of_windows(self) -> None:
        """Two windows listed in either order are one registration (§5.3 reads them sorted)."""
        one = (_at(2004, 3, 1, 9), _at(2004, 3, 1, 10, 59, 59))
        two = (_at(2004, 3, 2, 9), _at(2004, 3, 2, 10, 59, 59))
        a = _event(60, one[0], one[1], windows=(one, two))
        b = _event(61, one[0], one[1], windows=(two, one))
        plan = plan_event_windows(EventRegistry(events=(a, b)))
        assert [(r.event_id, r.read_by) for r in plan.read_once] == [(61, 60)]

    def test_an_earlier_event_excluded_for_its_recipe_reads_no_window(self) -> None:
        """The window is read once, not never: an earlier event §4.2 excludes keeps nothing."""
        start, end = _at(2004, 3, 1, 9), _at(2004, 3, 1, 14, 59, 59)
        plan = plan_event_windows(
            EventRegistry(events=(_event(70, start, end, recipe="?"), _event(71, start, end)))
        )
        assert [w.event_id for w in plan.of("main", 900)] == [71]
        assert plan.read_once == ()
        assert [x.rule for x in plan.excluded] == ["unspecified_recipe"]

    def test_windows_that_partly_overlap_are_each_kept_and_disclosed(self) -> None:
        """A at 09:00-10:59:59 and B at 09:30-11:29:59: two hours each, centred at 10:00:00 and
        10:30:00. At T = 3600 s A's window is 09:30-10:29:59 and B's 10:00-10:59:59, sharing
        1,800 s; at T = 900 s they are 09:52:30 and 10:22:30, sharing none."""
        a = _event(80, _at(2004, 3, 1, 9), _at(2004, 3, 1, 10, 59, 59))
        b = _event(81, _at(2004, 3, 1, 9, 30), _at(2004, 3, 1, 11, 29, 59))
        plan = plan_event_windows(EventRegistry(events=(a, b)))
        assert all(len(plan.of("main", t)) == 2 for t in TS)
        assert [(o.duration_seconds, o.events, o.shared_seconds) for o in plan.overlaps] == [
            (3600, (80, 81), 1800)
        ]
        assert plan.read_once == ()
        assert plan.window_sharing("main", (900,))["partial_overlaps"] == []
        assert plan.window_sharing("main", (3600,))["partial_overlaps"] == [
            {"T_seconds": 3600, "events": [80, 81], "shared_seconds": 1800}
        ]
        assert plan.window_sharing("tuning") == {"read_once": [], "partial_overlaps": []}

    def test_windows_that_only_touch_share_no_second(self) -> None:
        """Half-open T-windows: one ending where the next starts shares nothing."""
        a = _event(90, _at(2004, 3, 1, 9), _at(2004, 3, 1, 9, 59, 59))
        b = _event(91, _at(2004, 3, 1, 10), _at(2004, 3, 1, 10, 59, 59))
        plan = plan_event_windows(EventRegistry(events=(a, b)), durations=(3600,))
        assert plan.overlaps == ()

    def test_registrations_that_differ_but_centre_alike_are_kept_and_disclosed(self) -> None:
        """Rule 4 reads registrations, so two that differ are kept even where their T-windows
        coincide; the pair is disclosed as sharing every second at that T."""
        a = _event(95, _at(2004, 3, 1, 9), _at(2004, 3, 1, 10, 59, 59))
        b = _event(96, _at(2004, 3, 1, 8), _at(2004, 3, 1, 11, 59, 59))
        plan = plan_event_windows(EventRegistry(events=(a, b)), durations=(900,))
        assert [w.event_id for w in plan.of("main", 900)] == [95, 96]
        assert [(o.events, o.shared_seconds) for o in plan.overlaps] == [((95, 96), 900)]


_SETS: tuple[SampleSet, ...] = ("tuning", "main")
_SNAPSHOT = (
    Path(__file__).resolve().parents[2] / "data" / "registry" / "pred_formal_2026-09-26.html"
)


@pytest.mark.skipif(not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository")
def test_the_pinned_registry_gives_the_amendments_counts() -> None:
    """Amendments 2026-11-14 and 2026-11-15: at every T, 42 tuning and 468 main of the 510 parsed
    events (451 and 17 when 2015 was the replication set); #42/#43 tuning and #494/#495 main; #19
    and #20 fail to parse. Of the 468, the Include column rejects three. The owner's decision of
    2026-12-08 (item 25 (a)): #43/#44 and #115/#116 register identical windows, so the windows read
    are 41 and 467, #44 and #116 read through #43 and #115; the events placed stay 42 and 468.
    These counts were found by round 5's lens and re-counted by its adjudicator (item 25)."""
    plan = plan_event_windows(load_event_registry(_SNAPSHOT))
    for t in TS:
        assert [len(plan.of(s, t)) for s in _SETS] == [41, 467]
        assert [len(plan.event_ids(s, t)) for s in _SETS] == [42, 468]
        assert sum(not w.include_rejected for w in plan.of("main", t)) == 465
        in_2015 = [w for w in plan.of("main", t) if w.t_start.year == 2015]
        assert len(in_2015) == 17
    sets = {(w.event_id, w.sample_set) for w in plan.windows if w.event_id in (42, 43, 494, 495)}
    assert sets == {(42, "tuning"), (43, "tuning"), (494, "main"), (495, "main")}
    assert sorted((str(x.event), x.rule) for x in plan.excluded) == [
        ("116", "identical_window"),
        ("19", "parse_failure"),
        ("20", "parse_failure"),
        ("44", "identical_window"),
    ]
    assert [(r.event_id, r.read_by) for r in plan.read_once] == [(44, 43), (116, 115)]


@pytest.mark.skipif(not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository")
def test_the_pinned_registry_discloses_its_partial_overlaps() -> None:
    """Round 5's count (item 25): #210/#211 share 120 s at T = 300 s and 720 s at T = 900 s; at
    T = 3600 s eighteen main-set pairs overlap besides #115/#116 (nineteen counted with them), and
    #42 shares 1,800 s with #43, whose window #44 no longer reads beside it."""
    plan = plan_event_windows(load_event_registry(_SNAPSHOT))
    main = plan.window_sharing("main")
    by_t = {t: [o for o in main["partial_overlaps"] if o["T_seconds"] == t] for t in TS}
    assert {t: len(v) for t, v in by_t.items()} == {60: 0, 300: 1, 900: 1, 3600: 18}
    assert [(o["events"], o["shared_seconds"]) for o in by_t[300] + by_t[900]] == [
        ([210, 211], 120),
        ([210, 211], 720),
    ]
    assert main["read_once"] == [{"event": 116, "read_by": 115}]
    assert plan.window_sharing("tuning") == {
        "read_once": [{"event": 44, "read_by": 43}],
        "partial_overlaps": [{"T_seconds": 3600, "events": [42, 43], "shared_seconds": 1800}],
    }
