r"""§6.8.2's placement: the tuning events moved to new dates, with their baselines and shadows.

§6.8.2 applies the tuning set's event windows to new dates within the tuning span, each event's
time of day kept, a replicate being one placement (amendment 2026-11-29, tenth entry). The owner's
rules of 2026-11-28 (``docs/preregistration_design_notes.md`` 2026-11-28, both
entries) make that a placement:

- **New dates, time of day kept.** Each event's whole schedule, its registered windows and its §5.3
  T-window, moves by a whole number of days, drawn uniformly among the shifts that keep the
  schedule and the T-window inside the span (``proposal_v2.tex``: "keeping time-of-day fixed").
- **Redrawn on a collision or an unmatched window.** A shifted event is drawn again if one of its
  registered windows shares a second with a real registered window (any parsed event's) or with
  another event of the placement, if its T-window is not admitted (§4.2's bar, §5.1's complete
  sub-path), or if it gets no §4.5 baseline. Every placement therefore keeps every event.
- **Fewer than five shadow weeks: the central rule only**, as the headline reads such an event
  (§5.3, amendment 2026-11-25). Its ``weeks`` is ``None``, and it is counted.

The events are placed in the order given, the plan's registry order. Each is drawn until its
registered windows are clear and its T-window is admitted, and then added to the placement's
registered time. Then every event is matched in order, Test A's baselines by §4.5's draw and Phase
5's by its own, preferring the exact active-egg set (§6.7). Both draws read the real registered
windows and the placement's as non-event time, as the headline reads its registered windows. If an
event gets no baseline in either draw, it is drawn again and both draws are made afresh, so no
baseline ever overlaps an event placed after it. The shadow weeks read the same registered time.
Every redraw is counted by its cause.

A placement reads the archive's index only: dates, cells and rosters, never a trial value.

References
----------
- ``docs/pre_registration.md`` §6.8 item 2, §4.5, §5.3, §6.7.
- ``docs/preregistration_design_notes.md`` 2026-09-26; 2026-11-28 (both entries).
- ``docs/amendments.md`` 2026-11-26 (fourth entry).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Final

import numpy as np

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, Occupancy, match_window
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.supervised import period_rule as pr

#: The causes a shifted event is drawn again for.
REDRAW_CAUSES: Final[tuple[str, ...]] = ("registered", "placement", "admission", "unmatched")
#: Draws allowed for one event before the placement is refused: the span is 518 days and holds 41
#: events, so a placement that needs this many has a geometry the rules cannot place.
MAX_DRAWS: Final[int] = 10_000

_EPOCH: Final[datetime] = datetime(1970, 1, 1, tzinfo=UTC)

Windows = tuple[tuple[datetime, datetime], ...]


def _seconds(t: datetime) -> int:
    return int((t - _EPOCH).total_seconds())


@dataclass(frozen=True)
class ShiftedEvent:
    """One tuning event moved by a whole number of days."""

    event_id: int
    days: int
    #: Its registered windows, moved, ends inclusive as the registry gives them.
    windows: Windows
    #: Its §5.3 T-window, moved.
    t_window: PlannedWindow
    #: Its five shadow weeks, nearest first, or ``None``: it is read on the central rule only.
    weeks: tuple[int, ...] | None


@dataclass(frozen=True)
class Placement:
    """One §6.8.2 replicate's events, their baselines, and how often each cause redrew one."""

    events: tuple[ShiftedEvent, ...]
    #: §4.5's baselines for Test A, in the events' order.
    test_a: tuple[MatchedWindow, ...]
    #: Phase 5's own baselines, preferring the exact active-egg set (§6.7), in the events' order.
    phase5: tuple[MatchedWindow, ...]
    #: Redraws by cause (:data:`REDRAW_CAUSES`).
    redraws: dict[str, int]

    @property
    def central_only(self) -> tuple[int, ...]:
        """The events read on the central rule only, short of five shadow weeks."""
        return tuple(e.event_id for e in self.events if e.weeks is None)


def shift_range(
    windows: Windows, t_window: PlannedWindow, first_day: date, last_day: date
) -> tuple[int, int]:
    """Return the least and greatest whole-day shifts keeping the schedule inside the span.

    The schedule is the registered windows and the T-window; both ends of the range are allowed.

    Raises
    ------
    ValueError
        If no shift keeps the schedule inside the span.
    """
    t_end = t_window.t_start + timedelta(seconds=t_window.duration_seconds - 1)
    first = min([s for s, _ in windows] + [t_window.t_start]).astimezone(UTC).date()
    last = max([e for _, e in windows] + [t_end]).astimezone(UTC).date()
    low, high = (first_day - first).days, (last_day - last).days
    if low > high:
        raise ValueError(f"event {t_window.event_id}'s schedule is longer than the span")
    return low, high


def _shifted(windows: Windows, t_window: PlannedWindow, days: int) -> tuple[Windows, PlannedWindow]:
    step = timedelta(days=days)
    return (
        tuple((s + step, e + step) for s, e in windows),
        replace(t_window, t_start=t_window.t_start + step),
    )


def _overlaps(occupancy: Occupancy, windows: Windows) -> bool:
    return any(occupancy.overlaps(_seconds(s), _seconds(e) + 1) for s, e in windows)


def _intervals(windows: Sequence[Windows]) -> list[tuple[int, int]]:
    """Return registered windows as half-open second intervals, as ``registered_occupancy`` does."""
    return [(_seconds(s), _seconds(e) + 1) for event in windows for s, e in event]


def draw_placement(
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
