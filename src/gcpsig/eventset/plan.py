"""Which events the real-archive analysis reads, in which §4.3 set, at which T: read from the registry.

The first piece of the event-set layer (``docs/preregistration_design_notes.md`` 2026-11-14,
steps 1 and 2). It reads the registry alone, no archive, and plans every event's T-windows.

1. **Events** (§4.2). Every event the registry parses, whatever GCP's Include column says: §4.2
   keeps it in every analysis but Phase 4's, which drops the rejected events itself (§6.6). An
   event without a clearly specified window or recipe is excluded, with its rule.
   - A row that failed to parse is not an event. It is carried as an exclusion from the
     registry's parse errors, so it is counted.
   - A recipe blank or a non-answer ("?", "unclear") excludes the event.
2. **T-windows** (§5.3). For each locked T, the window centred on the registered window holding
   the event's median second (:func:`gcpsig.paths.window.centred_window_start`). It is flagged
   sub-duration when T exceeds that registered window's length.
3. **Its set** (§4.3, amendment 2026-11-14). The set its centred T-window reads. A window
   reading two sets, or a day in none, is excluded at that T and reported.

What the archive decides comes after this, in later pieces: §4.2's 30% bar, which is read on each
window's own cells; §5.1's complete sub-path at each τ_s; and §4.5's matching.

References
----------
- ``docs/pre_registration.md`` §4.2, §4.3, §5.2, §5.3.
- ``docs/amendments.md`` 2026-11-14; registry entries ``s1-event-set-membership``,
  ``s1-unspecified-event-exclusion``, ``s1-t-window-midpoint-placement``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, cast

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset.sets import OUTSIDE, sets_read
from gcpsig.paths.window import centred_registered_window, centred_window_start
from gcpsig.supervised.test_a import LOCKED_WINDOW_SIZES_SECONDS

#: §5.3's window durations, ascending.
LOCKED_DURATIONS: Final[tuple[int, ...]] = tuple(sorted(LOCKED_WINDOW_SIZES_SECONDS))

#: Recipe cells §4.2 reads as a non-answer, compared stripped and case-folded.
NON_ANSWER_RECIPES: Final[frozenset[str]] = frozenset({"", "?", "unclear"})

SampleSet = Literal["tuning", "main", "replication"]

#: Why an event, or one of its T-windows, is not planned.
ExclusionRule = Literal[
    "parse_failure",  # the row did not parse, so the registry gives the event no window
    "no_window",  # the event carries no window
    "window_out_of_order",  # a window ends before it starts
    "unspecified_recipe",  # the Recipe cell is blank or a non-answer
    "reads_two_sets",  # the centred T-window reads days of two §4.3 sets
    "outside_every_set",  # the centred T-window reads a day of no §4.3 set
]


@dataclass(frozen=True)
class PlannedWindow:
    """One event's T-window as §5.3 places it, in the set §4.3 assigns it."""

    event_id: int
    duration_seconds: int
    t_start: datetime
    sample_set: SampleSet
    #: T exceeds the registered window the T-window is centred on, so it extends into the
    #: surrounding archive (§5.3's sub-duration case, reported).
    sub_duration: bool
    #: GCP's Include column rejects the event. Phase 3 and Phase 5 keep it (§4.2), and Phase 4's
    #: headline drops it (§6.6), so the field is carried, not applied.
    include_rejected: bool


@dataclass(frozen=True)
class PlanExclusion:
    """An event, or one of its T-windows, that the plan does not place, with its rule."""

    #: The registry number, or the raw number cell for a row that did not parse.
    event: int | str
    #: The T it applies at; ``None`` when it applies at every T.
    duration_seconds: int | None
    rule: ExclusionRule
    detail: str


@dataclass(frozen=True)
class EventWindowPlan:
    """Every event's planned T-windows, and every exclusion with its rule."""

    windows: tuple[PlannedWindow, ...]
    excluded: tuple[PlanExclusion, ...]

    def of(self, sample_set: SampleSet, duration_seconds: int) -> tuple[PlannedWindow, ...]:
        """Return the planned windows of one set at one T, in registry order."""
        return tuple(
            w
            for w in self.windows
            if w.sample_set == sample_set and w.duration_seconds == duration_seconds
        )


def _unspecified(event: EventRecord) -> PlanExclusion | None:
    if not event.windows:
        return PlanExclusion(event.id, None, "no_window", "the event carries no window")
    for start, end in event.windows:
        if end < start:
            return PlanExclusion(
                event.id,
                None,
                "window_out_of_order",
                f"a window ends ({end.isoformat()}) before it starts ({start.isoformat()})",
            )
    recipe = (event.recipe or "").strip().casefold()
    if recipe in NON_ANSWER_RECIPES:
        return PlanExclusion(
            event.id, None, "unspecified_recipe", f"the Recipe cell reads {event.recipe!r}"
        )
    return None


def plan_event_windows(
    registry: EventRegistry, *, durations: Iterable[int] = LOCKED_DURATIONS
) -> EventWindowPlan:
    """Plan every event's T-windows from the registry: §4.2's unspecified-event rule, §5.3, §4.3.

    Parameters
    ----------
    registry
        The registry after the override table (:func:`gcpsig.acquisition.registry.
        load_event_registry`).
    durations
        The T's to plan, positive. Default: §5.3's four.

    Returns
    -------
    EventWindowPlan
        Windows and exclusions in registry order, then T ascending.

    Raises
    ------
    ValueError
        If a duration is not positive, a duration is given twice, or two parsed events share a
        number: an event set needs one row per event.
    """
    ts = tuple(durations)
    if not ts or any(t <= 0 for t in ts) or len(set(ts)) != len(ts):
        raise ValueError(f"durations must be distinct and positive; got {ts}")
    ts = tuple(sorted(ts))
    ids = [e.id for e in registry.events]
    if len(set(ids)) != len(ids):
        raise ValueError("two parsed registry rows share an event number")
    windows: list[PlannedWindow] = []
    excluded: list[PlanExclusion] = [
        PlanExclusion(err.raw_num, None, "parse_failure", err.message)
        for err in registry.parse_errors
    ]
    for event in sorted(registry.events, key=lambda e: e.id):
        reason = _unspecified(event)
        if reason is not None:
            excluded.append(reason)
            continue
        _, centred_length = centred_registered_window(event.windows)
        for t in ts:
            start = centred_window_start(event.windows, t)
            read = sets_read(start, t)
            if OUTSIDE in read:
                excluded.append(
                    PlanExclusion(
                        event.id, t, "outside_every_set", f"reads {sorted(read)} from {start}"
                    )
                )
                continue
            if len(read) != 1:
                excluded.append(
                    PlanExclusion(event.id, t, "reads_two_sets", f"reads {sorted(read)}")
                )
                continue
            (sample_set,) = read
            windows.append(
                PlannedWindow(
                    event_id=event.id,
                    duration_seconds=t,
                    t_start=start,
                    sample_set=cast(SampleSet, sample_set),
                    sub_duration=t > centred_length,
                    include_rejected=event.include_status == "rejected",
                )
            )
    return EventWindowPlan(windows=tuple(windows), excluded=tuple(excluded))
