"""Tests for ``gcpsig.controls.runners.shuffled_event`` — §6.8.2's placement.

The index holds five eggs, every second valid, over the tuning span less 1998-08-01 to 04, as GCP's
listing has it. Oracles: the owner's rules of 2026-11-28 written out per event (a whole-day move
inside the span, no second shared with a registered or placed window, an admitted T-window, a
baseline in both draws), and the period rule's shadow admission read tile by tile.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.config import TUNING_SET
from gcpsig.controls.runners import shuffled_event as se
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import registered_occupancy
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.supervised import period_rule as pr

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")

FIRST, LAST = TUNING_SET
HELD_FROM = date(1998, 8, 5)


def _index(first: date = HELD_FROM, last: date = LAST) -> ArchiveIndex:
    days: dict[date, DayCells] = {}
    packed = np.packbits(np.ones((5, DAY_SECONDS), dtype=bool), axis=1)
    day = first
    while day <= last:
        days[day] = DayCells(day=day, egg_ids=(1, 2, 3, 4, 5), packed=packed)
        day += timedelta(days=1)
    return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)


@pytest.fixture(scope="module")
def index() -> ArchiveIndex:
    return _index()


def _event(i: int, windows: list[tuple[datetime, datetime]]) -> EventRecord:
    return EventRecord(
        id=i,
        asterisk=False,
        description=f"e{i}",
        windows=tuple(windows),
        resolution="1-sec",
        recipe="Stouffer Z Meanshift",
        statistic="Chisquare 600 df weight",
        include_status="accepted",
        include_note=None,
        include_hedged=False,
        is_excluded=False,
    )


def _at(d: date, hour: int, minute: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=UTC)


def _setup(extra: Sequence[EventRecord] = ()) -> tuple[EventRegistry, list[PlannedWindow]]:
    """Four tuning events, one of two windows, each its T-window at its first window's middle."""
    spec = {
        1: [(_at(date(1999, 3, 3), 10), _at(date(1999, 3, 3), 10, 59) + timedelta(seconds=59))],
        2: [
            (_at(date(1999, 5, 12), 22, 30), _at(date(1999, 5, 12), 23, 29) + timedelta(seconds=59))
        ],
        3: [
            (_at(date(1999, 7, 1), 6), _at(date(1999, 7, 1), 6, 29) + timedelta(seconds=59)),
            (_at(date(1999, 7, 1), 18), _at(date(1999, 7, 1), 18, 29) + timedelta(seconds=59)),
        ],
        4: [(_at(date(1998, 11, 20), 0, 5), _at(date(1998, 11, 20), 2, 4) + timedelta(seconds=59))],
    }
    events = [_event(i, w) for i, w in spec.items()]
    planned = []
    for e in events:
        start, end = e.windows[0]
        middle = start + (end - start + timedelta(seconds=1)) / 2
        planned.append(
            PlannedWindow(
                event_id=e.id,
                duration_seconds=900,
                t_start=middle - timedelta(seconds=450),
                sample_set="tuning",
                sub_duration=False,
                include_rejected=False,
            )
        )
    return EventRegistry(events=tuple(events + list(extra))), planned


def _place(index: ArchiveIndex, seed: int = 0, **kw: Any) -> se.Placement:
    registry, planned = kw.pop("setup", None) or _setup()
    return se.draw_placement(
        registry,
        planned,
        index=index,
        first_day=FIRST,
        last_day=LAST,
        tau=3,
        rng=np.random.default_rng(seed),
        **kw,
    )


def _seconds(t: datetime) -> int:
    return int(t.timestamp())


class TestTheRules:
    def test_every_event_moves_by_whole_days_inside_the_span(self, index: ArchiveIndex) -> None:
        registry, planned = _setup()
        p = _place(index, 1, setup=(registry, planned))
        by_id = {e.id: e for e in registry.events}
        for e, t in zip(p.events, planned, strict=True):
            step = timedelta(days=e.days)
            assert e.event_id == t.event_id and e.days != 0
            assert e.windows == tuple((s + step, f + step) for s, f in by_id[e.event_id].windows)
            assert e.t_window.t_start == t.t_start + step
            assert e.t_window.duration_seconds == 900
            assert all(FIRST <= s.date() and f.date() <= LAST for s, f in e.windows)

    def test_no_shifted_window_shares_a_second_with_a_registered_or_placed_one(
        self, index: ArchiveIndex
    ) -> None:
        registry, _ = _setup()
        for seed in range(5):
            p = _place(index, seed)
            real = registered_occupancy(registry)
            spans = [(_seconds(s), _seconds(f) + 1) for e in p.events for s, f in e.windows]
            assert not any(real.overlaps(a, b) for a, b in spans)
            spans.sort()
            assert all(b <= c for (_, b), (c, _) in pairwise(spans))

    def test_each_event_has_baselines_in_both_draws_off_every_event(
        self, index: ArchiveIndex
    ) -> None:
        p = _place(index, 2)
        events = [(_seconds(s), _seconds(f) + 1) for e in p.events for s, f in e.windows]
        for draw in (p.test_a, p.phase5):
            assert all(m.baselines for m in draw)
            for m in draw:
                for b in m.baselines:
                    lo = _seconds(b)
                    assert not any(lo < f and a < lo + 900 for a, f in events)
        assert all(m.exact_active_set is None for m in p.test_a)
        assert all(m.exact_active_set is True for m in p.phase5)
        assert [m.window_start for m in p.test_a] == [e.t_window.t_start for e in p.events]

    def test_the_placement_is_the_streams(self, index: ArchiveIndex) -> None:
        a, again, other = _place(index, 3), _place(index, 3), _place(index, 4)
        assert a == again and a.events != other.events

    def test_shadow_weeks_are_the_period_rules_on_the_placements_registered_time(
        self, index: ArchiveIndex
    ) -> None:
        """Every moved tile of every shadow week is admitted against the real and placed windows;
        a week nearer than the fifth that is not chosen has a tile that is not."""
        registry, _ = _setup()
        p = _place(index, 5)
        intervals = [(_seconds(s), _seconds(f) + 1) for e in registry.events for s, f in e.windows]
        intervals += [(_seconds(s), _seconds(f) + 1) for e in p.events for s, f in e.windows]
        from gcpsig.eventset.matching import Occupancy

        occupancy = Occupancy(intervals)
        for e in p.events:
            starts = pr.schedule_tile_starts(e.windows)
            admitted = [
                k
                for k in pr.candidate_weeks(pr.SHADOW_REACH_WEEKS)
                if all(
                    pr.tile_admissible(
                        s, occupancy=occupancy, held_days=index.days, sample_set="tuning"
                    )
                    for s in pr.moved(starts, k)
                )
            ]
            assert e.weeks == (tuple(admitted[:5]) if len(admitted) >= 5 else None)


class TestRedraws:
    def test_a_registered_window_is_avoided_and_counted(self, index: ArchiveIndex) -> None:
        """A real event registered over most of 1999 leaves 1998 and late 1999 free."""
        blanket = _event(99, [(_at(date(1999, 1, 1), 0), _at(date(1999, 11, 30), 23, 59))])
        p = _place(index, 6, setup=_setup([blanket]))
        assert p.redraws["registered"] > 0
        lo, hi = _seconds(_at(date(1999, 1, 1), 0)), _seconds(_at(date(1999, 12, 1), 0))
        assert all(
            not (_seconds(s) < hi and lo < _seconds(f) + 1) for e in p.events for s, f in e.windows
        )

    def test_a_window_not_admitted_is_redrawn_and_counted(self) -> None:
        """The index holds January to March 1999 only, 90 of 518 days: a date outside fails
        admission, so four events all landing inside at the first draw has probability 0.001."""
        held = _index(first=date(1999, 1, 1), last=date(1999, 3, 31))
        p = _place(held, 7)
        assert p.redraws["admission"] > 0
        assert all(
            date(1999, 1, 1) <= e.t_window.t_start.date() <= date(1999, 3, 31) for e in p.events
        )

    def test_an_event_with_no_baseline_is_redrawn_and_both_draws_made_afresh(
        self, index: ArchiveIndex, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.eventset.matching import match_window as real

        calls = {"n": 0}

        def first_empty(*a: Any, **kw: Any) -> Any:
            calls["n"] += 1
            m = real(*a, **kw)
            return m if calls["n"] != 2 else replace(m, baselines=())

        monkeypatch.setattr(se, "match_window", first_empty)
        p = _place(index, 8)
        assert p.redraws["unmatched"] == 1
        assert calls["n"] == 2 * 2 * len(p.events)
        assert all(m.baselines for m in p.test_a + p.phase5)

    def test_a_placement_the_rules_cannot_make_is_refused(self, index: ArchiveIndex) -> None:
        everything = _event(99, [(_at(FIRST, 0), _at(LAST, 23, 59))])
        with pytest.raises(ValueError):
            _place(index, 9, setup=_setup([everything]))


class TestShiftRange:
    def test_the_range_keeps_the_schedule_and_its_t_window_inside_the_span(self) -> None:
        registry, planned = _setup()
        e = registry.events[0]
        low, high = se.shift_range(tuple(e.windows), planned[0], FIRST, LAST)
        assert (FIRST - date(1999, 3, 3)).days == low and (LAST - date(1999, 3, 3)).days == high

    def test_the_enumeration_lists_the_range_s_shifts_its_rules_accept(
        self, index: ArchiveIndex
    ) -> None:
        """:func:`se.admissible_shifts` for event 1 over the 12 days 1999-03-01 to 03-12: the range
        is −2 .. 9 (twelve shifts), and the one refused is 0, its own registered window. An event
        whose hour straddles midnight cannot fit a one-day span at any shift: the enumeration lists
        none, where :func:`se.shift_range` refuses."""
        registry, planned = _setup()
        span = (date(1999, 3, 1), date(1999, 3, 12))
        shifts = se.admissible_shifts(
            registry, planned[0], index=index, first_day=span[0], last_day=span[1], tau=3
        )
        assert shifts == (-2, -1, *range(1, 10))
        assert se.shift_range(tuple(registry.events[0].windows), planned[0], *span) == (-2, 9)
        start = _at(date(1999, 3, 3), 23, 30)
        straddle = _event(5, [(start, start + timedelta(hours=1, seconds=-1))])
        t_window = replace(planned[0], event_id=5, t_start=start + timedelta(seconds=1350))
        registry = EventRegistry(events=(*registry.events, straddle))
        one_day = (date(1999, 3, 4), date(1999, 3, 4))
        with pytest.raises(ValueError):
            se.shift_range(tuple(straddle.windows), t_window, *one_day)
        kw: dict[str, Any] = {"index": index, "tau": 3}
        assert (
            se.admissible_shifts(
                registry, t_window, first_day=one_day[0], last_day=one_day[0], **kw
            )
            == ()
        )
        # The mirror: two days hold it, at shift 0 (its own window, refused) and nowhere else;
        # three days hold it at shift 1 as well.
        two = (date(1999, 3, 3), date(1999, 3, 4))
        assert (
            se.admissible_shifts(registry, t_window, first_day=two[0], last_day=two[1], **kw) == ()
        )
        three = (date(1999, 3, 3), date(1999, 3, 5))
        assert se.admissible_shifts(
            registry, t_window, first_day=three[0], last_day=three[1], **kw
        ) == (1,)

    @pytest.mark.parametrize("where", ["an-event", "the-matching"])
    def test_a_draw_that_gives_up_raises_its_own_error(
        self, index: ArchiveIndex, monkeypatch: pytest.MonkeyPatch, where: str
    ) -> None:
        """Both places a draw gives up raise :class:`se.PlacementNotDrawnError`, the type the era
        check records a placement not drawn by (amendment 2026-12-10, third entry);
        :data:`se.MAX_DRAWS` is cut to 5 to reach them. An event: event 1 in a span of its own day
        alone, where its one shift, 0, is its own window. The matching: an event of three hours from
        10:00 on 1999-03-10, its T-window in the middle, placed in 03-09 .. 03-12 with that span as
        the pool, so a candidate is on its own day within an hour, inside its own three hours, and
        it never has a baseline. The mirror: a pool span that does not hold the span is an error
        of the call, raised as a plain ValueError."""
        monkeypatch.setattr(se, "MAX_DRAWS", 5)
        registry, planned = _setup()
        rng = np.random.default_rng(0)
        if where == "an-event":
            day = date(1999, 3, 3)
            span, window = (day, day), planned[0]
        else:
            start = _at(date(1999, 3, 10), 10)
            long = _event(5, [(start, start + timedelta(hours=3, seconds=-1))])
            registry = EventRegistry(events=(*registry.events, long))
            window = replace(planned[0], event_id=5, t_start=start + timedelta(seconds=4950))
            span = (date(1999, 3, 9), date(1999, 3, 12))
        kw: dict[str, Any] = {"index": index, "first_day": span[0], "last_day": span[1], "tau": 3}
        with pytest.raises(se.PlacementNotDrawnError):
            se.draw_placement(registry, [window], rng=rng, **kw)
        with pytest.raises(ValueError) as call:
            se.draw_placement(
                registry, [window], rng=rng, pool_first_day=span[0] + timedelta(days=1), **kw
            )
        assert not isinstance(call.value, se.PlacementNotDrawnError)

    def test_the_first_placement_needs_a_pool_that_holds_the_span(
        self, index: ArchiveIndex
    ) -> None:
        """:func:`se.first_placement` matches as :func:`se.draw_placement` does, whose pool span
        must hold its span; one that does not is refused, and one that does is read."""
        registry, planned = _setup()
        span = (date(1999, 3, 1), date(1999, 3, 12))
        kw: dict[str, Any] = {"index": index, "first_day": span[0], "last_day": span[1], "tau": 3}
        with pytest.raises(ValueError):
            se.first_placement(
                registry,
                planned[0],
                pool_first_day=span[0] + timedelta(days=1),
                pool_last_day=span[1],
                **kw,
            )
        first = se.first_placement(
            registry, planned[0], pool_first_day=index.first_day, pool_last_day=index.last_day, **kw
        )
        assert first in se.admissible_shifts(registry, planned[0], **kw)

    def test_an_event_near_the_span_end_reads_the_central_rule_only(self) -> None:
        """An index of three weeks holds no five admissible shadow weeks for any event."""
        short = _index(first=date(1999, 6, 1), last=date(1999, 6, 21))
        p = _place(short, 10)
        assert p.central_only == tuple(e.event_id for e in p.events)


def test_two_shifted_events_never_share_a_second_and_each_clash_is_counted() -> None:
    """Six events registered at the same hour and a week held. Without the rule six dates in seven
    days all differ with probability 0.04; with it, about five clashes a placement are redrawn."""
    week = _index(first=date(1999, 6, 1), last=date(1999, 6, 7))
    events = [
        _event(
            i,
            [
                (
                    _at(date(1999, 3, 1 + i), 10),
                    _at(date(1999, 3, 1 + i), 10, 59) + timedelta(seconds=59),
                )
            ],
        )
        for i in range(1, 7)
    ]
    planned = [
        PlannedWindow(
            event_id=e.id,
            duration_seconds=900,
            t_start=e.windows[0][0] + timedelta(minutes=22, seconds=30),
            sample_set="tuning",
            sub_duration=False,
            include_rejected=False,
        )
        for e in events
    ]
    clashes = 0
    for seed in range(3):
        p = _place(week, 20 + seed, setup=(EventRegistry(events=tuple(events)), planned))
        clashes += p.redraws["placement"]
        days = [e.t_window.t_start.date() for e in p.events]
        assert len(set(days)) == len(days)
    assert clashes > 0


class TestTheLockInReaderGuardsB:
    """§7's B floor at the lock-in reader's entry (``tests/audit/test_permutation_floor_wiring``).

    Oracle: ``require_prereg_permutations``'s rule, B < 10,000 refused without a reason. The
    placement's draw is replaced by a sentinel, so the guard is shown to stand before it on the
    real call path, not only in the validator.
    """

    class _ReachedError(Exception):
        pass

    def _read(self, monkeypatch: pytest.MonkeyPatch, b: int, reason: str | None) -> None:
        def draw(*args: Any, **kwargs: Any) -> Any:
            raise self._ReachedError

        monkeypatch.setattr(se, "draw_placement", draw)
        se.read_placement(
            EventRegistry(events=()),
            [],
            index=ArchiveIndex(date(1998, 8, 1), date(1999, 12, 31)),
            processed_dir=None,
            seed_of=lambda code: np.random.SeedSequence(code),
            c_phi=0.5,
            n_permutations=b,
            exploratory_reason=reason,
            first_day=date(1998, 8, 1),
            last_day=date(1999, 12, 31),
            tau=3,
        )

    def test_below_b_without_a_reason_is_refused_before_the_draw(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from gcpsig.mmd.permutation import ProtocolViolationError

        with pytest.raises(ProtocolViolationError):
            self._read(monkeypatch, 9_999, None)

    @pytest.mark.parametrize(("b", "reason"), [(10_000, None), (999, "a unit test")])
    def test_at_b_or_with_a_reason_the_draw_is_reached(
        self, monkeypatch: pytest.MonkeyPatch, b: int, reason: str | None
    ) -> None:
        with pytest.raises(self._ReachedError):
            self._read(monkeypatch, b, reason)
