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
4. **A window two events register identically is read once** (§4.2; the owner's decision of
   2026-12-08 on round 5's finding I1, item 25 (a), amendment 2026-12-08, sixteenth entry). Of two
   events whose registered windows are the same, the first in registry order keeps the window and
   the other is reported (:attr:`EventWindowPlan.read_once`, and an exclusion of rule
   ``identical_window``) and read nowhere: a duplicated row biases the unbiased MMD² upward under
   the null. Windows that only partly overlap are each kept, and every pair of a set's T-windows
   sharing seconds at a T is disclosed (:attr:`EventWindowPlan.overlaps`). On the pinned registry
   #44 is read through #43 (tuning) and #116 through #115 (main), at every T.

   It is done here, once, so no analysis reading the plan's windows can read the duplicate: Phase
   3, Phase 5, the null controls, the battery, and the calibrations sized at their sets. Each
   record states what was read once and what overlaps (:meth:`EventWindowPlan.window_sharing`).
   §9.4's κ over the tuning events reads the same windows once too, by the codes of the event
   that keeps each (the owner's decision of 2026-12-09, item 3 (a);
   :func:`gcpsig.alternatives.battery_run.tuning_event_ids`). §6.9.3's coding sheets list every
   parsed event's id (:meth:`EventWindowPlan.event_ids`), so the raters code the copies as well,
   and Phase 4 reads the calendar, not this plan: neither is moved by the rule.

What the archive decides comes after this, in later pieces: §4.2's 30% bar, which is read on each
window's own cells; §5.1's complete sub-path at each τ_s; and §4.5's matching.

References
----------
- ``docs/pre_registration.md`` §4.2, §4.3, §5.2, §5.3.
- ``docs/amendments.md`` 2026-11-14; registry entries ``s1-event-set-membership``,
  ``s1-unspecified-event-exclusion``, ``s1-t-window-midpoint-placement``.
- The owner's decision of 2026-12-08 on item 25 (a) (``.review-wip/owner_batch_R1_R8.md``; review
  round 5, behaviour lens, finding I1), amendment 2026-12-08, sixteenth entry: the read-once rule
  (4).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Literal, cast

from gcpsig.acquisition.registry import EventRecord, EventRegistry
from gcpsig.eventset.sets import OUTSIDE, sets_read
from gcpsig.paths.window import centred_registered_window, centred_window_start
from gcpsig.supervised.test_a import LOCKED_WINDOW_SIZES_SECONDS

#: §5.3's window durations, ascending.
LOCKED_DURATIONS: Final[tuple[int, ...]] = tuple(sorted(LOCKED_WINDOW_SIZES_SECONDS))

#: Recipe cells §4.2 reads as a non-answer, compared stripped and case-folded.
NON_ANSWER_RECIPES: Final[frozenset[str]] = frozenset({"", "?", "unclear"})

SampleSet = Literal["tuning", "main"]

#: Why an event, or one of its T-windows, is not planned.
ExclusionRule = Literal[
    "parse_failure",  # the row did not parse, so the registry gives the event no window
    "no_window",  # the event carries no window
    "window_out_of_order",  # a window ends before it starts
    "unspecified_recipe",  # the Recipe cell is blank or a non-answer
    "reads_two_sets",  # the centred T-window reads days of two §4.3 sets
    "outside_every_set",  # the centred T-window reads a day of no §4.3 set
    "identical_window",  # an earlier event registers the same windows, so it reads them, once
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
class ReadOnce:
    """An event an earlier event registers identically: its window is read once, by the earlier.

    The first event in registry order keeps the window; this one is reported and read nowhere
    (§4.2, the owner's decision of 2026-12-08, item 25 (a)).
    """

    event_id: int
    #: The first event in registry order whose registered windows are this event's.
    read_by: int


@dataclass(frozen=True)
class PartialOverlap:
    """Two planned T-windows of one set at one T that share seconds: each kept, and disclosed."""

    sample_set: SampleSet
    duration_seconds: int
    #: The two events, in registry order.
    events: tuple[int, int]
    #: The seconds the two T-windows share, in ``(0, duration_seconds]``. A pair whose registered
    #: windows differ but whose T-windows coincide at a T shares all of them; none does on the
    #: pinned registry.
    shared_seconds: int


@dataclass(frozen=True)
class EventWindowPlan:
    """Every event's planned T-windows, every exclusion with its rule, and what shares a window."""

    #: The windows the analyses read: a window two events register identically appears once.
    windows: tuple[PlannedWindow, ...]
    excluded: tuple[PlanExclusion, ...]
    #: Each event read once through an earlier one, in registry order (rule 4).
    read_once: tuple[ReadOnce, ...]
    #: Each pair of :attr:`windows` of one set at one T that shares seconds, by T, then registry
    #: order (rule 4: kept, and disclosed).
    overlaps: tuple[PartialOverlap, ...]

    def of(self, sample_set: SampleSet, duration_seconds: int) -> tuple[PlannedWindow, ...]:
        """Return the planned windows of one set at one T, in registry order, each read once."""
        return tuple(
            w
            for w in self.windows
            if w.sample_set == sample_set and w.duration_seconds == duration_seconds
        )

    def event_ids(self, sample_set: SampleSet, duration_seconds: int) -> tuple[int, ...]:
        """Return the id of every event §4.3 places in one set at one T, those read once included.

        For what lists events rather than reading their windows: §6.9.3's coding sheets list every
        parsed event, so the raters code an event whose window an earlier one reads too. §9.4's κ
        does not read these: it reads each window once (:meth:`of`; the owner's decision of
        2026-12-09, item 3 (a)). Until then it read these, 42 tuning events on the pinned
        registry. These are ids, not windows, so no analysis can read a window twice through them.
        Registry order.
        """
        read = {w.event_id for w in self.of(sample_set, duration_seconds)}
        through = {r.event_id for r in self.read_once if r.read_by in read}
        return tuple(sorted(read | through))

    def window_sharing(
        self, sample_set: SampleSet, durations: Iterable[int] = LOCKED_DURATIONS
    ) -> dict[str, Any]:
        """Return what a record of one set's analysis states of shared windows, at ``durations``.

        ``read_once``: each event of the set read once through an earlier one, with the event that
        reads the window. ``partial_overlaps``: each pair of the set's T-windows sharing seconds at
        a T, with the seconds they share (§4.2, the owner's decision of 2026-12-08: "Partly
        overlapping windows are kept and disclosed").
        """
        ts = tuple(durations)
        read = {w.event_id for t in ts for w in self.of(sample_set, t)}
        return {
            "read_once": [
                {"event": r.event_id, "read_by": r.read_by}
                for r in self.read_once
                if r.read_by in read
            ],
            "partial_overlaps": [
                {
                    "T_seconds": o.duration_seconds,
                    "events": list(o.events),
                    "shared_seconds": o.shared_seconds,
                }
                for o in self.overlaps
                if o.sample_set == sample_set and o.duration_seconds in ts
            ],
        }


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
        Windows and exclusions in registry order, then T ascending; a window two events register
        identically once, by the first in registry order (rule 4), and every partial overlap.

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
    read_once: list[ReadOnce] = []
    #: Each registration planned so far, to the first event in registry order that registers it.
    first_with: dict[tuple[tuple[datetime, datetime], ...], int] = {}
    for event in sorted(registry.events, key=lambda e: e.id):
        reason = _unspecified(event)
        if reason is not None:
            excluded.append(reason)
            continue
        kept = first_with.setdefault(tuple(sorted(event.windows)), event.id)
        if kept != event.id:
            read_once.append(ReadOnce(event_id=event.id, read_by=kept))
            excluded.append(
                PlanExclusion(
                    event.id,
                    None,
                    "identical_window",
                    f"registers the windows #{kept} registers; the window is read once, by #{kept}",
                )
            )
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
    return EventWindowPlan(
        windows=tuple(windows),
        excluded=tuple(excluded),
        read_once=tuple(read_once),
        overlaps=_overlaps(windows),
    )


def _overlaps(windows: Sequence[PlannedWindow]) -> tuple[PartialOverlap, ...]:
    """Return each pair of one set's T-windows at one T that shares seconds (rule 4)."""
    groups: dict[tuple[SampleSet, int], list[PlannedWindow]] = {}
    for w in windows:
        groups.setdefault((w.sample_set, w.duration_seconds), []).append(w)
    found: list[PartialOverlap] = []
    for (sample_set, t), group in groups.items():
        by_start = sorted(group, key=lambda w: (w.t_start, w.event_id))
        for i, first in enumerate(by_start):
            for second in by_start[i + 1 :]:
                shared = t - int((second.t_start - first.t_start).total_seconds())
                if shared <= 0:
                    break
                a, b = sorted((first.event_id, second.event_id))
                found.append(PartialOverlap(sample_set, t, (a, b), shared))
    return tuple(sorted(found, key=lambda o: (o.duration_seconds, o.events)))
