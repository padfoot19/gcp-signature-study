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


_SETS: tuple[SampleSet, ...] = ("tuning", "main")
_SNAPSHOT = (
    Path(__file__).resolve().parents[2] / "data" / "registry" / "pred_formal_2026-09-26.html"
)


@pytest.mark.skipif(not _SNAPSHOT.exists(), reason="GCP's registry page is not in the repository")
def test_the_pinned_registry_gives_the_amendments_counts() -> None:
    """Amendments 2026-11-14 and 2026-11-15: at every T, 42 tuning and 468 main of the 510 parsed
    events (451 and 17 when 2015 was the replication set); #42/#43 tuning and #494/#495 main; #19
    and #20 fail to parse. Of the 468, the Include column rejects three."""
    plan = plan_event_windows(load_event_registry(_SNAPSHOT))
    for t in TS:
        assert [len(plan.of(s, t)) for s in _SETS] == [42, 468]
        assert sum(not w.include_rejected for w in plan.of("main", t)) == 465
        in_2015 = [w for w in plan.of("main", t) if w.t_start.year == 2015]
        assert len(in_2015) == 17
    sets = {(w.event_id, w.sample_set) for w in plan.windows if w.event_id in (42, 43, 494, 495)}
    assert sets == {(42, "tuning"), (43, "tuning"), (494, "main"), (495, "main")}
    assert sorted((x.event, x.rule) for x in plan.excluded) == [
        ("19", "parse_failure"),
        ("20", "parse_failure"),
    ]
