"""§6.8.2's placement with a pool span: its default is the placement as it was, byte for byte.

``draw_placement`` gained ``pool_first_day`` and ``pool_last_day`` on 2026-12-06, for §7.8-D2's era
check, which places each pseudo-event within its roster epoch and draws its §4.5 baselines from the
whole main set (amendment 2026-12-05, second entry). Oracles:

- **byte identity:** :func:`_draw_placement_before` below is the function as it stood at
  ``f76c308e``, copied verbatim (renamed only). On every geometry here (all draws matched; dates
  redrawn for a registered window, for admission and for a missing baseline) the default call and
  an explicit pool equal to the span return a placement equal to it, field by field;
- **the rule's words** for the new span: every date inside the placement span, every baseline
  inside the pool, and baselines found outside the span where the pool reaches past it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import numpy as np
import pytest

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.controls.runners import shuffled_event as se
from gcpsig.controls.runners.shuffled_event import (
    MAX_DRAWS,
    REDRAW_CAUSES,
    Placement,
    ShiftedEvent,
    Windows,
    _intervals,
    _overlaps,
    _shifted,
    shift_range,
)
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, DayCells
from gcpsig.eventset.matching import Occupancy, match_window
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.supervised import period_rule as pr
from tests.controls.runners.test_shuffled_event import (
    FIRST,
    LAST,
    _at,
    _event,
    _index,
    _setup,
)

# A run that reads trial values from a file computes the §5.1 feature through iisignature
# (amendment 2026-12-10, sixth entry): this module's runs, its module fixtures included, are held
# to it (``tests/conftest.py``, ``iisignature_only``).
pytestmark = pytest.mark.usefixtures("iisignature_only")


def _draw_placement_before(
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    tau: int,
    rng: np.random.Generator,
    sample_set: str = "tuning",
) -> Placement:
    """Draw one §6.8.2 placement of the ``planned`` T-windows' events, on ``index``.

    ``registry`` is every parsed event, whose registered windows are the non-event time a shifted
    event must avoid. ``planned`` holds the events' T-windows in the plan's registry order.

    Raises
    ------
    KeyError
        If a planned event is not in ``registry``.
    ValueError
        If an event's schedule cannot fit the span, or an event is drawn :data:`MAX_DRAWS` times.
    """
    by_id = {e.id: e for e in registry.events}
    real_intervals = _intervals([tuple(e.windows) for e in registry.events])
    real = Occupancy(real_intervals)
    redraws = dict.fromkeys(REDRAW_CAUSES, 0)
    placed: list[tuple[Windows, PlannedWindow, int]] = []

    def draw_one(k: int, others: Sequence[Windows]) -> tuple[Windows, PlannedWindow, int]:
        windows, t_window = tuple(by_id[planned[k].event_id].windows), planned[k]
        low, high = shift_range(windows, t_window, first_day, last_day)
        busy = Occupancy(_intervals(others))
        for _ in range(MAX_DRAWS):
            days = int(rng.integers(low, high + 1))
            moved, moved_t = _shifted(windows, t_window, days)
            if _overlaps(real, moved):
                redraws["registered"] += 1
            elif _overlaps(busy, moved):
                redraws["placement"] += 1
            elif not admit_windows([moved_t], index, tau=tau).formal:
                redraws["admission"] += 1
            else:
                return moved, moved_t, days
        raise ValueError(f"event {t_window.event_id} was drawn {MAX_DRAWS} times without a place")

    for k in range(len(planned)):
        placed.append(draw_one(k, [w for w, _, _ in placed]))
    for _ in range(MAX_DRAWS):
        pseudo = _intervals([w for w, _, _ in placed])
        registered = Occupancy(real_intervals + pseudo)
        draws = []
        for prefer in (False, True):
            occupancy = Occupancy(real_intervals + pseudo)
            draws.append(
                [
                    match_window(
                        t.t_start,
                        t.duration_seconds,
                        tau=tau,
                        index=index,
                        first_day=first_day,
                        last_day=last_day,
                        occupancy=occupancy,
                        rng=rng,
                        prefer_exact_active_set=prefer,
                    )
                    for _, t, _ in placed
                ]
            )
        empty = next(
            (
                k
                for k in range(len(placed))
                if not draws[0][k].baselines or not draws[1][k].baselines
            ),
            None,
        )
        if empty is None:
            break
        redraws["unmatched"] += 1
        placed[empty] = draw_one(empty, [w for j, (w, _, _) in enumerate(placed) if j != empty])
    else:
        raise ValueError(f"the placement was matched {MAX_DRAWS} times without every baseline")
    events = tuple(
        ShiftedEvent(
            event_id=t.event_id,
            days=days,
            windows=windows,
            t_window=t,
            weeks=pr.shadow_weeks(
                pr.schedule_tile_starts(windows),
                occupancy=registered,
                held_days=index.days,
                sample_set=sample_set,
            ),
        )
        for windows, t, days in placed
    )
    return Placement(events=events, test_a=tuple(draws[0]), phase5=tuple(draws[1]), redraws=redraws)


def _varied_index() -> ArchiveIndex:
    """Eggs come and go day by day (three to seven active), so §4.5's ±2 criterion bites."""
    days: dict[date, DayCells] = {}
    day = date(1998, 8, 5)
    while day <= LAST:
        k = 3 + day.toordinal() % 5
        packed = np.packbits(np.ones((k, DAY_SECONDS), dtype=bool), axis=1)
        days[day] = DayCells(day=day, egg_ids=tuple(range(1, k + 1)), packed=packed)
        day += timedelta(days=1)
    return ArchiveIndex(first_day=FIRST, last_day=LAST, days=days)


def _both(
    index: ArchiveIndex, seed: int, setup: Any = None, **kw: Any
) -> tuple[Placement, Placement]:
    registry, planned = setup or _setup()
    common: dict[str, Any] = {"index": index, "first_day": FIRST, "last_day": LAST, "tau": 3}
    old = _draw_placement_before(registry, planned, rng=np.random.default_rng(seed), **common)
    new = se.draw_placement(registry, planned, rng=np.random.default_rng(seed), **common, **kw)
    return old, new


#: Each geometry: its index and its (registry, planned) set-up, or ``None`` for ``_setup()``'s.
GEOMETRIES: dict[str, Callable[[], tuple[ArchiveIndex, Any]]] = {
    "all_matched": lambda: (_index(), None),
    "eggs_vary": lambda: (_varied_index(), None),
    "admission_redraws": lambda: (_index(first=date(1999, 1, 1), last=date(1999, 3, 31)), None),
    "registered_redraws": lambda: (
        _index(),
        _setup([_event(99, [(_at(date(1999, 1, 1), 0), _at(date(1999, 11, 30), 23, 59))])]),
    ),
}


class TestTheDefaultIsThePlacementAsItWas:
    @pytest.mark.parametrize("geometry", sorted(GEOMETRIES))
    @pytest.mark.parametrize("seed", [0, 1, 2])
    def test_the_default_call_equals_the_verbatim_copy(self, geometry: str, seed: int) -> None:
        index, setup = GEOMETRIES[geometry]()
        old, new = _both(index, seed, setup)
        assert new == old
        assert new.events and all(m.baselines for m in new.test_a + new.phase5)

    @pytest.mark.parametrize("geometry", sorted(GEOMETRIES))
    def test_a_pool_equal_to_the_span_equals_the_verbatim_copy(self, geometry: str) -> None:
        index, setup = GEOMETRIES[geometry]()
        old, new = _both(index, 3, setup, pool_first_day=FIRST, pool_last_day=LAST)
        assert new == old

    def test_the_copy_redraws_where_the_geometries_say(self) -> None:
        """The geometries reach the redraw paths, so the identity covers them."""
        index, setup = GEOMETRIES["admission_redraws"]()
        assert _both(index, 0, setup)[0].redraws["admission"] > 0
        index, setup = GEOMETRIES["registered_redraws"]()
        assert _both(index, 0, setup)[0].redraws["registered"] > 0

    def test_an_unmatched_redraw_is_identical_too(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The second match call comes back empty, so one event is drawn again (§6.8.2's redraw)."""
        calls = {"n": 0}
        real = match_window

        def second_empty(*a: Any, **kw: Any) -> Any:
            calls["n"] += 1
            m = real(*a, **kw)
            return m if calls["n"] != 2 else replace(m, baselines=())

        monkeypatch.setattr(se, "match_window", second_empty)
        monkeypatch.setitem(globals(), "match_window", second_empty)
        registry, planned = _setup()
        calls["n"] = 0
        old = _draw_placement_before(
            registry,
            planned,
            index=_index(),
            first_day=FIRST,
            last_day=LAST,
            tau=3,
            rng=np.random.default_rng(4),
        )
        calls["n"] = 0
        new = se.draw_placement(
            registry,
            planned,
            index=_index(),
            first_day=FIRST,
            last_day=LAST,
            tau=3,
            rng=np.random.default_rng(4),
        )
        assert old.redraws["unmatched"] == 1
        assert new == old


class TestThePoolSpan:
    EPOCH = (date(1999, 1, 1), date(1999, 6, 30))

    def test_dates_stay_in_the_span_and_baselines_reach_the_pool(self) -> None:
        index = _index()
        registry, planned = _setup()
        planned = [t for t in planned if t.event_id in (1, 2)]  # March and May 1999
        lo, hi = self.EPOCH
        outside = 0
        for seed in range(3):
            p = se.draw_placement(
                registry,
                planned,
                index=index,
                first_day=lo,
                last_day=hi,
                tau=3,
                rng=np.random.default_rng(seed),
                pool_first_day=FIRST,
                pool_last_day=LAST,
            )
            for e in p.events:
                assert all(lo <= s.date() and f.date() <= hi for s, f in e.windows)
            for m in p.test_a + p.phase5:
                assert m.baselines
                assert all(FIRST <= b.date() <= LAST for b in m.baselines)
                outside += sum(1 for b in m.baselines if not lo <= b.date() <= hi)
        assert outside > 0

    def test_without_the_pool_the_baselines_stay_in_the_span(self) -> None:
        """The control: the same call with no pool keeps every baseline inside the epoch."""
        registry, planned = _setup()
        planned = [t for t in planned if t.event_id in (1, 2)]
        lo, hi = self.EPOCH
        p = se.draw_placement(
            registry,
            planned,
            index=_index(),
            first_day=lo,
            last_day=hi,
            tau=3,
            rng=np.random.default_rng(0),
        )
        assert all(lo <= b.date() <= hi for m in p.test_a + p.phase5 for b in m.baselines)

    @pytest.mark.parametrize(
        "pool", [(date(1999, 1, 2), LAST), (FIRST, date(1999, 6, 29))], ids=["late", "early"]
    )
    def test_a_pool_that_does_not_hold_the_span_is_refused(self, pool: tuple[date, date]) -> None:
        registry, planned = _setup()
        lo, hi = self.EPOCH
        with pytest.raises(ValueError):
            se.draw_placement(
                registry,
                planned,
                index=_index(),
                first_day=lo,
                last_day=hi,
                tau=3,
                rng=np.random.default_rng(0),
                pool_first_day=pool[0],
                pool_last_day=pool[1],
            )
