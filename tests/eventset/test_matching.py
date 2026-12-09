"""Tests for ``gcpsig.eventset.matching`` — §4.5's matcher.

Oracles: §4.5's six criteria and amendment 2026-11-14's readings, written out here per candidate
second, by brute force; and the archive index, read candidate by candidate (the index is checked
against ``build_window`` in ``test_index.py``).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from itertools import pairwise
from typing import ClassVar

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry, IncludeStatus
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells, WindowCells
from gcpsig.eventset.matching import (
    N_BASELINE,
    SHARE_SCALES,
    MatchedWindow,
    Occupancy,
    candidate_starts,
    match_contrast,
    match_window,
    registered_occupancy,
    season_distance,
)
from gcpsig.paths.features import complete_subpaths

UTC = timezone.utc
FIRST, LAST = date(2010, 1, 1), date(2010, 3, 31)


@pytest.mark.parametrize(
    ("candidate", "day_of_year", "days"),
    [
        (date(2010, 1, 10), 365, 10),  # 2009-12-31 is day 365 of 2009
        (date(2009, 12, 20), 5, 16),  # 2010-01-05
        (date(2005, 3, 1), 60, 0),  # day 60 of 2005 is 1 March
        (date(2004, 3, 1), 60, 1),  # day 60 of 2004 is 29 February
        (date(2009, 7, 2), 1, 182),
        (date(2010, 1, 1), 366, 0),  # day 366 of 2009 is 2010-01-01
    ],
)
def test_season_is_calendar_days_to_the_nearest_anniversary(
    candidate: date, day_of_year: int, days: int
) -> None:
    assert season_distance(candidate, day_of_year) == days


class TestOccupancy:
    def test_half_open_intervals(self) -> None:
        occ = Occupancy([(10, 20)])
        assert occ.overlaps(19, 25) and occ.overlaps(5, 11) and occ.overlaps(12, 13)
        assert not occ.overlaps(20, 30) and not occ.overlaps(0, 10)

    def test_added_intervals_merge_and_still_answer(self) -> None:
        occ = Occupancy([(100, 200), (300, 400)])
        occ.add(150, 320)
        occ.add(500, 510)
        for probe in [(99, 101), (250, 251), (399, 400), (505, 506)]:
            assert occ.overlaps(*probe)
        for probe in [(0, 100), (400, 500), (510, 600)]:
            assert not occ.overlaps(*probe)

    def test_an_empty_interval_is_refused(self) -> None:
        with pytest.raises(ValueError):
            Occupancy().add(5, 5)

    def test_registered_windows_end_inclusively(self) -> None:
        start = datetime(2010, 2, 1, 12, tzinfo=UTC)
        registry = EventRegistry(events=(_event(1, start, start + timedelta(seconds=59)),))
        occ = registered_occupancy(registry)
        s = int(start.timestamp())
        assert occ.overlaps(s + 59, s + 60) and not occ.overlaps(s + 60, s + 120)


def _event(
    i: int, start: datetime, end: datetime, status: IncludeStatus = "accepted"
) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=((start, end),),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status=status,
        include_note=None,
        include_hedged=False,
        is_excluded=status == "rejected",
    )


@pytest.mark.parametrize(
    "window_start",
    [
        datetime(2010, 2, 13, 0, 30, 17, tzinfo=UTC),  # Saturday, near midnight
        datetime(2010, 1, 6, 12, 0, 0, tzinfo=UTC),  # Wednesday
        datetime(2010, 3, 28, 23, 15, 42, tzinfo=UTC),  # Sunday, near the span's end
    ],
)
def test_candidate_starts_are_every_second_meeting_criteria_1_2_and_4(
    window_start: datetime,
) -> None:
    """Brute force: every second of the span, read against the criteria one by one."""
    t = 900
    lo = int(datetime(2010, 1, 1, tzinfo=UTC).timestamp())
    hi = int(datetime(2010, 4, 1, tzinfo=UTC).timestamp())
    s0 = int(window_start.timestamp())
    seconds = np.arange(lo, hi - t + 1, dtype=np.int64)
    on_grid = (seconds - s0) % 60 == 0
    tod = np.abs(seconds % DAY_SECONDS - s0 % DAY_SECONDS)
    tod = np.minimum(tod, DAY_SECONDS - tod) <= 3600
    days = [datetime.fromtimestamp(int(s), UTC).date() for s in seconds[on_grid & tod]]
    doy = window_start.date().timetuple().tm_yday
    expected = [
        int(s)
        for s, d in zip(seconds[on_grid & tod], days, strict=True)
        if d.weekday() == window_start.weekday() and season_distance(d, doy) <= 45
    ]
    assert candidate_starts(window_start, t, FIRST, LAST) == expected
    assert expected, "the brute force found candidates"


def _index(rng: np.random.Generator) -> ArchiveIndex:
    """Five eggs at 95%; Saturdays in February at 50% (coverage fails), 2010-01-16 two eggs only
    (active eggs fail), 2010-01-23 a 20-second outage every minute (no complete 15-second
    sub-path at T = 60 in most windows)."""
    days: dict[date, DayCells] = {}
    day = FIRST
    while day <= LAST:
        eggs: tuple[int, ...] = (1, 2, 3, 4, 5)
        p = 0.5 if day.month == 2 and day.weekday() == 5 else 0.95
        if day == date(2010, 1, 16):
            eggs = (1, 2)
        valid = rng.random((len(eggs), DAY_SECONDS)) < p
        if day == date(2010, 1, 23):
            for minute in range(1440):
                valid[:, minute * 60 + 20 : minute * 60 + 40] = False
        days[day] = DayCells(day=day, egg_ids=eggs, packed=np.packbits(valid, axis=1))
        day += timedelta(days=1)
    return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)


@pytest.fixture(scope="module")
def index() -> ArchiveIndex:
    return _index(np.random.default_rng(20261114))


def _share(reported: np.ndarray, tau: int) -> Fraction:
    flags = complete_subpaths(reported, tau=tau)
    return Fraction(int(flags.sum()), len(flags))


def _coverage(cells: WindowCells) -> Fraction:
    """§4.5's coverage by hand, exactly: valid cells over (second, active egg) cells."""
    n = len(cells.active_egg_ids)
    return Fraction(cells.valid_cells, cells.duration_seconds * n) if n else Fraction(0)


def _pool_by_hand(
    index: ArchiveIndex, window_start: datetime, t: int, tau: int, occupied: Occupancy
) -> tuple[set[int], set[int], set[int], set[int]]:
    """By hand: the pool, the pool without criterion 5, without criterion 6, and without both."""
    target = index.window(window_start, t)
    pool, without_coverage, without_share, before = set(), set(), set(), set()
    for s in candidate_starts(window_start, t, FIRST, LAST):
        if occupied.overlaps(s, s + t):
            continue
        c = index.window(datetime.fromtimestamp(s, UTC), t)
        if abs(len(c.active_egg_ids) - len(target.active_egg_ids)) > 2:
            continue
        if not complete_subpaths(c.reported, tau=tau).any():
            continue
        before.add(s)
        coverage_ok = abs(_coverage(c) - _coverage(target)) <= Fraction(1, 10)
        share_ok = all(
            abs(_share(c.reported, k) - _share(target.reported, k)) <= Fraction(1, 20)
            for k in (3, 15)
        )
        if share_ok:
            without_coverage.add(s)
        if coverage_ok:
            without_share.add(s)
        if coverage_ok and share_ok:
            pool.add(s)
    return pool, without_coverage, without_share, before


class TestMatchWindow:
    START = datetime(2010, 2, 6, 6, 0, 13, tzinfo=UTC)  # a Saturday

    def test_the_pool_is_every_candidate_meeting_every_criterion(self, index: ArchiveIndex) -> None:
        occ = Occupancy()
        pool, without, without_share, _ = _pool_by_hand(index, self.START, 300, 3, occ)
        m = match_window(
            self.START,
            300,
            tau=3,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(1),
        )
        assert m.pool_size == len(pool) and m.pool_size_without_coverage == len(without)
        assert m.pool_size_without_share == len(without_share)
        assert {int(b.timestamp()) for b in m.baselines} <= pool
        assert len(m.baselines) == N_BASELINE and not m.short

    def test_each_criterion_removed_candidates(self, index: ArchiveIndex) -> None:
        """The fixture's degraded days are in the window's season and weekday, so each
        criterion has something to remove: the pool is smaller than the candidate list. Its
        50% Saturdays fail criteria 5 and 6 together, so the step measured is the pool before
        both; criterion 6 alone is shown removing candidates in ``TestTheSixthCriterion``."""
        pool, _, _, before = _pool_by_hand(index, self.START, 300, 3, Occupancy())
        candidates = candidate_starts(self.START, 300, FIRST, LAST)
        assert len(pool) < len(before) < len(candidates)

    def test_baselines_overlap_no_registered_window_and_no_other_baseline(
        self, index: ArchiveIndex
    ) -> None:
        reg_start = datetime(2010, 2, 20, 5, 30, tzinfo=UTC)
        registry = EventRegistry(events=(_event(9, reg_start, reg_start + timedelta(hours=2)),))
        occ = registered_occupancy(registry)
        m = match_window(
            self.START,
            300,
            tau=3,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=occ,
            rng=np.random.default_rng(2),
        )
        starts = sorted(int(b.timestamp()) for b in m.baselines)
        assert all(b - a >= 300 for a, b in pairwise(starts))
        r0, r1 = int(reg_start.timestamp()), int(reg_start.timestamp()) + 7201
        assert not any(s < r1 and r0 < s + 300 for s in starts)
        assert all(occ.overlaps(s, s + 1) for s in starts), "the draw is added to the occupancy"

    def test_the_draw_is_the_seeds(self, index: ArchiveIndex) -> None:
        def draw(seed: int) -> tuple[datetime, ...]:
            return match_window(
                self.START,
                300,
                tau=3,
                index=index,
                first_day=FIRST,
                last_day=LAST,
                occupancy=Occupancy(),
                rng=np.random.default_rng(seed),
            ).baselines

        assert draw(5) == draw(5) and draw(5) != draw(6)

    def test_complete_sub_paths_are_read_at_the_tau_run(self, index: ArchiveIndex) -> None:
        """2010-01-23's windows of 60 s hold a 20-second gap: at τ_s = 3 some sub-path is
        complete, at τ_s = 30 none is, so that day's candidates leave the τ_s = 30 pool. The gap
        also lowers their coverage and their share of complete sub-paths, so the pools compared are
        those before criteria 5 and 6."""
        start = datetime(2010, 1, 9, 10, 0, 5, tzinfo=UTC)  # a Saturday
        _, _, _, at3 = _pool_by_hand(index, start, 60, 3, Occupancy())
        _, without30, _, at30 = _pool_by_hand(index, start, 60, 30, Occupancy())
        day23 = {s for s in at3 if datetime.fromtimestamp(s, UTC).date() == date(2010, 1, 23)}
        assert day23 and not {
            s for s in at30 if datetime.fromtimestamp(s, UTC).date() == date(2010, 1, 23)
        }
        m = match_window(
            start,
            60,
            tau=30,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(3),
        )
        assert m.pool_size_without_coverage == len(without30)

    def test_a_small_pool_is_used_whole_and_flagged(self, index: ArchiveIndex) -> None:
        """A one-week span holds one Saturday: 121 candidates, overlapping each other, so fewer
        than ten non-overlapping 3,600-second windows exist."""
        m = match_window(
            self.START,
            3600,
            tau=3,
            index=index,
            first_day=date(2010, 2, 1),
            last_day=date(2010, 2, 7),
            occupancy=Occupancy(),
            rng=np.random.default_rng(4),
        )
        assert m.short and 0 < len(m.baselines) < N_BASELINE

    def test_tau_below_two_is_refused(self, index: ArchiveIndex) -> None:
        with pytest.raises(ValueError):
            match_window(
                self.START,
                300,
                tau=1,
                index=index,
                first_day=FIRST,
                last_day=LAST,
                occupancy=Occupancy(),
                rng=np.random.default_rng(0),
            )


def test_a_contrast_shares_no_second_between_its_windows_baselines(index: ArchiveIndex) -> None:
    windows = [
        (datetime(2010, 2, 3, 6, 0, 13, tzinfo=UTC), 900),  # Wednesdays, at 95%
        (datetime(2010, 2, 3, 6, 20, 13, tzinfo=UTC), 900),
        (datetime(2010, 2, 10, 5, 50, 13, tzinfo=UTC), 900),
    ]
    matched = match_contrast(
        windows,
        tau=3,
        index=index,
        first_day=FIRST,
        last_day=LAST,
        registry=EventRegistry(events=()),
        rng=np.random.default_rng(7),
    )
    starts = sorted(int(b.timestamp()) for m in matched for b in m.baselines)
    assert len(starts) == 3 * N_BASELINE
    assert all(b - a >= 900 for a, b in pairwise(starts))


# --- Phase 5's exact active-egg-set preference (§6.7; design note 2026-06-14, def-4) ----------

SETS = ((1, 2, 3, 4, 5), (1, 2, 3, 4, 6), (1, 2, 3, 4))


def _set_of(day: date) -> tuple[int, ...]:
    """Wednesdays rotate three rosters week by week, each within ±2 of the others; other days
    hold eggs 1 to 5."""
    return SETS[(day - FIRST).days // 7 % 3] if day.weekday() == 2 else SETS[0]


class TestTheSixthCriterion:
    """§4.5's criterion 6 (amendment 2026-11-28): a candidate's share of complete sub-paths within
    ±0.05 of the window's, at τ_s = 3 s and at τ_s = 15 s, whichever scale the contrast runs.

    Oracle: an archive where every egg reports every second, except one 20-second outage on one
    Saturday. A 300-s candidate holding the whole of it keeps 280/300 of its cells, inside
    criterion 5's ±0.10, and loses at least 7 of its 100 three-second sub-paths, outside ±0.05:
    criterion 6 alone removes it. A candidate catching only the outage's edge can lose as few as
    5 in 100, a share of exactly 0.95, which passes; the hand-built pools cover those too.
    """

    START = datetime(2010, 2, 6, 6, 0, 13, tzinfo=UTC)  # a Saturday, as TestMatchWindow's
    OUTAGE = datetime(2010, 2, 13, 6, 30, 0, tzinfo=UTC)  # the next Saturday

    @pytest.fixture(scope="class")
    def outage(self) -> ArchiveIndex:
        days: dict[date, DayCells] = {}
        day = FIRST
        o0 = int(self.OUTAGE.timestamp()) - int(datetime(2010, 2, 13, tzinfo=UTC).timestamp())
        while day <= LAST:
            valid = np.ones((5, DAY_SECONDS), dtype=bool)
            if day == self.OUTAGE.date():
                valid[:, o0 : o0 + 20] = False
            days[day] = DayCells(
                day=day, egg_ids=(1, 2, 3, 4, 5), packed=np.packbits(valid, axis=1)
            )
            day += timedelta(days=1)
        return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)

    def _match(self, index: ArchiveIndex, tau: int) -> MatchedWindow:
        return match_window(
            self.START,
            300,
            tau=tau,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(7),
        )

    def _holding_the_outage(self) -> set[int]:
        """Candidates whose window holds the whole 20-second outage."""
        o = int(self.OUTAGE.timestamp())
        return {
            s
            for s in candidate_starts(self.START, 300, FIRST, LAST)
            if s <= o and o + 20 <= s + 300
        }

    def test_the_case_is_live(self, outage: ArchiveIndex) -> None:
        holding = self._holding_the_outage()
        assert holding, "some candidates hold the outage"
        for s in holding:
            c = outage.window(datetime.fromtimestamp(s, UTC), 300)
            assert abs(c.coverage - 1.0) <= 0.10  # criterion 5 keeps it
            assert _share(c.reported, 3) < Fraction(19, 20)  # criterion 6 does not

    @pytest.mark.parametrize("tau", [3, 15])
    def test_it_removes_exactly_the_candidates_outside_its_tolerance(
        self, outage: ArchiveIndex, tau: int
    ) -> None:
        """At either scale run: the matcher's pools are the hand-built ones."""
        pool, without_coverage, without_share, _ = _pool_by_hand(
            outage, self.START, 300, tau, Occupancy()
        )
        m = self._match(outage, tau)
        assert self._holding_the_outage() <= without_share - pool
        assert (m.pool_size, m.pool_size_without_coverage, m.pool_size_without_share) == (
            len(pool),
            len(without_coverage),
            len(without_share),
        )
        assert not {int(b.timestamp()) for b in m.baselines} & self._holding_the_outage()

    def test_both_scales_are_read(self, outage: ArchiveIndex) -> None:
        """A candidate losing one 3-s sub-path of 100 passes at τ_s = 3 (0.01) and fails at
        τ_s = 15 if it loses one 15-s sub-path of 20 (0.05 passes) or two (0.10 fails)."""
        assert SHARE_SCALES == (3, 15)
        o = int(self.OUTAGE.timestamp())
        s = o - 280  # the outage is the candidate's last 20 seconds, on the 15-s grid
        c = outage.window(datetime.fromtimestamp(s, UTC), 300)
        assert (_share(c.reported, 3), _share(c.reported, 15)) == (
            Fraction(93, 100),
            Fraction(18, 20),
        )

    def test_a_difference_of_exactly_the_tolerance_passes(self) -> None:
        """One 3-s sub-path of 20 at T = 60 is a difference of exactly 1/20: inside ±0.05, read
        exactly (a float 1 − 0.95 is 0.05000000000000004)."""
        days: dict[date, DayCells] = {}
        day = FIRST
        while day <= LAST:
            valid = np.ones((5, DAY_SECONDS), dtype=bool)
            if day == date(2010, 2, 13):
                second = 6 * 3600 + 30 * 60 + 1
                valid[:, second] = False  # one second: one 3-s sub-path, one 15-s one
            days[day] = DayCells(
                day=day, egg_ids=(1, 2, 3, 4, 5), packed=np.packbits(valid, axis=1)
            )
            day += timedelta(days=1)
        index = ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)
        start = datetime(2010, 2, 6, 6, 0, 13, tzinfo=UTC)
        pool, _, _, _ = _pool_by_hand(index, start, 300, 3, Occupancy())
        m = match_window(
            start,
            300,
            tau=3,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(8),
        )
        holding = {
            s
            for s in candidate_starts(start, 300, FIRST, LAST)
            if s <= int(datetime(2010, 2, 13, 6, 30, 1, tzinfo=UTC).timestamp()) < s + 300
        }
        assert holding and holding <= pool  # 1/100 at τ_s = 3 and 1/20 at τ_s = 15 both pass
        assert m.pool_size == len(pool)

    def test_the_fifteen_second_scale_is_read_when_the_contrast_runs_three(self) -> None:
        """Two seconds straddling one candidate's 15-s boundary: 2 of its 100 three-second
        sub-paths (0.98, inside) and 2 of its 20 fifteen-second ones (0.90, outside). Run at
        τ_s = 3, criterion 6 still removes it, through the 15-second share."""
        start = datetime(2010, 2, 6, 6, 0, 13, tzinfo=UTC)
        s0 = int(datetime(2010, 2, 13, 6, 20, 13, tzinfo=UTC).timestamp())  # a grid candidate
        day0 = int(datetime(2010, 2, 13, tzinfo=UTC).timestamp())
        days: dict[date, DayCells] = {}
        day = FIRST
        while day <= LAST:
            valid = np.ones((5, DAY_SECONDS), dtype=bool)
            if day == date(2010, 2, 13):
                valid[:, s0 - day0 + 14 : s0 - day0 + 16] = False
            days[day] = DayCells(
                day=day, egg_ids=(1, 2, 3, 4, 5), packed=np.packbits(valid, axis=1)
            )
            day += timedelta(days=1)
        index = ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)
        c = index.window(datetime.fromtimestamp(s0, UTC), 300)
        assert (_share(c.reported, 3), _share(c.reported, 15)) == (
            Fraction(98, 100),
            Fraction(18, 20),
        )
        assert s0 in candidate_starts(start, 300, FIRST, LAST)
        pool, _, without_share, _ = _pool_by_hand(index, start, 300, 3, Occupancy())
        assert s0 in without_share and s0 not in pool
        m = match_window(
            start,
            300,
            tau=3,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(9),
        )
        assert m.pool_size == len(pool)

    def test_a_short_window_reports_the_criterion_that_made_it_short(self) -> None:
        """Short of ten, where the pool without criterion 6 held ten or more."""

        def short(without_coverage: int, without_share: int) -> MatchedWindow:
            return MatchedWindow(
                window_start=self.START,
                duration_seconds=300,
                tau=3,
                baselines=(self.START,) * 3,
                pool_size=3,
                pool_size_without_coverage=without_coverage,
                pool_size_without_share=without_share,
            )

        by_share, by_coverage = short(3, 40), short(40, 3)
        assert by_share.short_because_of_share and not by_share.short_because_of_coverage
        assert by_coverage.short_because_of_coverage and not by_coverage.short_because_of_share


@pytest.fixture(scope="module")
def rotating() -> ArchiveIndex:
    rng = np.random.default_rng(20261127)
    days: dict[date, DayCells] = {}
    day = FIRST
    while day <= LAST:
        eggs = _set_of(day)
        valid = rng.random((len(eggs), DAY_SECONDS)) < 0.95
        days[day] = DayCells(day=day, egg_ids=eggs, packed=np.packbits(valid, axis=1))
        day += timedelta(days=1)
    return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)


def _wednesday(eggs: tuple[int, ...]) -> datetime:
    day = next(
        FIRST + timedelta(days=d)
        for d in range(30, 60)
        if (FIRST + timedelta(days=d)).weekday() == 2 and _set_of(FIRST + timedelta(days=d)) == eggs
    )
    return datetime(day.year, day.month, day.day, 6, 0, 13, tzinfo=UTC)


class TestPhase5ExactActiveSet:
    def test_a_window_draws_only_from_candidates_with_its_own_active_eggs(
        self, rotating: ArchiveIndex
    ) -> None:
        start = _wednesday(SETS[0])
        pool, _, _, _ = _pool_by_hand(rotating, start, 300, 3, Occupancy())
        target = rotating.window(start, 300).active_egg_ids
        exact = {
            s
            for s in pool
            if rotating.window(datetime.fromtimestamp(s, UTC), 300).active_egg_ids == target
        }
        assert target == SETS[0] and 0 < len(exact) < len(pool)
        m = match_window(
            start,
            300,
            tau=3,
            index=rotating,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(11),
            prefer_exact_active_set=True,
        )
        assert m.exact_active_set is True and m.exact_pool_size == len(exact)
        assert m.pool_size == len(pool) and len(m.baselines) == N_BASELINE
        assert {int(b.timestamp()) for b in m.baselines} <= exact
        # Without the preference the same stream draws off the window's set.
        plain = match_window(
            start,
            300,
            tau=3,
            index=rotating,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(11),
        )
        assert plain.exact_active_set is None and plain.exact_pool_size is None
        assert {int(b.timestamp()) for b in plain.baselines} - exact

    def test_a_window_whose_pool_holds_no_exact_set_falls_back_to_section_4_5s_draw(
        self, rotating: ArchiveIndex
    ) -> None:
        """Every day holding the window's roster on a Wednesday is occupied whole, its own and every
        third Wednesday after, so the pool holds only the other two rosters."""
        start = datetime(2010, 1, 6, 6, 0, 13, tzinfo=UTC)
        assert rotating.window(start, 300).active_egg_ids == SETS[0]
        same_roster = [
            int(datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())
            for d in (FIRST + timedelta(days=k) for k in range(90))
            if d.weekday() == 2 and _set_of(d) == SETS[0]
        ]

        def draw(prefer: bool) -> MatchedWindow:
            return match_window(
                start,
                300,
                tau=3,
                index=rotating,
                first_day=FIRST,
                last_day=LAST,
                occupancy=Occupancy([(s, s + DAY_SECONDS) for s in same_roster]),
                rng=np.random.default_rng(12),
                prefer_exact_active_set=prefer,
            )

        m, plain = draw(True), draw(False)
        assert m.exact_active_set is False and m.exact_pool_size == 0 and m.pool_size > 0
        assert m.baselines == plain.baselines

    def test_where_every_candidate_holds_the_windows_set_the_draw_is_section_4_5s(
        self, index: ArchiveIndex
    ) -> None:
        """The module's index holds eggs 1 to 5 every day its ±2 criterion admits, so the exact
        pool is the pool and the preference consumes the stream as §4.5's draw does."""
        start = TestMatchWindow.START

        def draw(prefer: bool) -> MatchedWindow:
            return match_window(
                start,
                300,
                tau=3,
                index=index,
                first_day=FIRST,
                last_day=LAST,
                occupancy=Occupancy(),
                rng=np.random.default_rng(13),
                prefer_exact_active_set=prefer,
            )

        m, plain = draw(True), draw(False)
        assert m.exact_active_set is True and m.exact_pool_size == m.pool_size
        assert m.baselines == plain.baselines

    def test_a_contrast_carries_the_preference_to_every_window(
        self, rotating: ArchiveIndex
    ) -> None:
        start = _wednesday(SETS[0])
        windows = [(start, 300), (start + timedelta(minutes=20), 300)]
        matched = match_contrast(
            windows,
            tau=3,
            index=rotating,
            first_day=FIRST,
            last_day=LAST,
            registry=EventRegistry(events=()),
            rng=np.random.default_rng(14),
            prefer_exact_active_set=True,
        )
        assert all(m.exact_active_set is True for m in matched)
        for m in matched:
            for b in m.baselines:
                assert rotating.window(b, 300).active_egg_ids == SETS[0]


class TestTheFifthCriterion:
    """§4.5's criterion 5: coverage within ±0.10, inclusive, whatever the two coverages are.

    Oracle: an archive built so that every 300-s window of a day has one known number of valid
    cells, all its eggs active and every second reported (eggs 1 to 3 always report), so criteria
    3 and 6 pass everywhere and criterion 5 alone decides. To put k null cells in every 300
    consecutive seconds, a day's last egg is out on the first k seconds of every 300 (k < 300), or,
    for more, reports only on seconds ≡ 0 (mod 300) while the egg before it is out on the first
    k − 299. The window is a Saturday at 0.8 (1,200 of 1,500 cells); of the eleven other Saturdays
    in its season, one sits at 0.7, one at 0.7 on four eggs (840 of 1,200 cells), one at 0.9, one
    at 1,049/1,500 (just outside), and the rest at 1.0.

    In floating point 0.8 − 0.7 is 0.10000000000000009 and 0.9 − 0.8 is 0.09999999999999998, so a
    float comparison drops the two Saturdays at 0.7 and keeps the one at 0.9 (round 12, I5).
    """

    START = datetime(2010, 2, 6, 6, 0, 13, tzinfo=UTC)  # a Saturday, as TestMatchWindow's
    T = 300
    #: Each degraded Saturday: its active eggs and, per 300-s window, the valid cells.
    DAYS: ClassVar[dict[date, tuple[tuple[int, ...], int]]] = {
        date(2010, 2, 6): ((1, 2, 3, 4, 5), 1200),  # the window's day: 0.8
        date(2010, 2, 13): ((1, 2, 3, 4, 5), 1050),  # 0.7: exactly 0.10 below
        date(2010, 3, 6): ((1, 2, 3, 4), 840),  # 0.7 on four eggs: 0.10 below, across counts
        date(2010, 2, 20): ((1, 2, 3, 4, 5), 1350),  # 0.9: exactly 0.10 above
        date(2010, 2, 27): ((1, 2, 3, 4, 5), 1049),  # 1,049/1,500: just outside
    }

    @pytest.fixture(scope="class")
    def index(self) -> ArchiveIndex:
        days: dict[date, DayCells] = {}
        second = np.arange(DAY_SECONDS) % self.T
        day = FIRST
        while day <= LAST:
            eggs, valid_cells = self.DAYS.get(day, ((1, 2, 3, 4, 5), 1500))
            valid = np.ones((len(eggs), DAY_SECONDS), dtype=bool)
            out = len(eggs) * self.T - valid_cells  # null cells in any 300 consecutive seconds
            if out < self.T:
                valid[-1] = second >= out
            else:
                valid[-1] = second == 0
                valid[-2] = second >= out - (self.T - 1)
            days[day] = DayCells(day=day, egg_ids=eggs, packed=np.packbits(valid, axis=1))
            day += timedelta(days=1)
        return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)

    def _on(self, day: date) -> set[int]:
        return {
            s
            for s in candidate_starts(self.START, self.T, FIRST, LAST)
            if datetime.fromtimestamp(s, UTC).date() == day
        }

    def test_the_case_is_live(self, index: ArchiveIndex) -> None:
        """Every candidate of a day has that day's cells; the float reading splits the boundary."""
        assert len(candidate_starts(self.START, self.T, FIRST, LAST)) == 12 * 121
        for day, (eggs, valid_cells) in self.DAYS.items():
            starts = self._on(day)
            assert len(starts) == 121
            for s in starts:
                cells = index.window(datetime.fromtimestamp(s, UTC), self.T)
                assert (cells.active_egg_ids, cells.valid_cells) == (eggs, valid_cells)
                assert bool(cells.reported.all())
        target = index.window(self.START, self.T)
        assert _coverage(target) == Fraction(4, 5)
        assert not abs(0.8 - 0.7) <= 0.10 and abs(0.9 - 0.8) <= 0.10

    def test_a_difference_of_exactly_the_tolerance_passes(self, index: ArchiveIndex) -> None:
        """Through ``match_window``: the pool is the window's own day, both Saturdays at 0.7 (on
        five eggs and on four) and the one at 0.9; the one at 1,049/1,500 and those at 1.0 are not
        in it. The hand-built pools agree."""
        m = match_window(
            self.START,
            self.T,
            tau=3,
            index=index,
            first_day=FIRST,
            last_day=LAST,
            occupancy=Occupancy(),
            rng=np.random.default_rng(9),
        )
        within = (
            self._on(date(2010, 2, 6))
            | self._on(date(2010, 2, 13))
            | self._on(date(2010, 3, 6))
            | self._on(date(2010, 2, 20))
        )
        pool, without_coverage, without_share, _ = _pool_by_hand(
            index, self.START, self.T, 3, Occupancy()
        )
        assert pool == within and len(within) == 4 * 121
        assert (m.pool_size, m.pool_size_without_coverage, m.pool_size_without_share) == (
            4 * 121,
            12 * 121,
            4 * 121,
        )
        assert (len(without_coverage), len(without_share)) == (12 * 121, 4 * 121)
        assert {int(b.timestamp()) for b in m.baselines} <= within
