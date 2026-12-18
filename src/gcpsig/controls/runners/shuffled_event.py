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

**A placement that cannot hold every event is drawn again from a seed of its own** (amendment
2026-12-18, first entry). An event can be left with nowhere to go, because the events placed before
it cover every shift its own rules allow: on the tuning set, 10 of the 200 seeded placements cannot
place event 25, a registered window of 30 days (``docs/phase6_diagnostics.md`` 2026-12-18). The
lock-in reader (:func:`read_placement`) then draws the whole placement again from the start, on the
next seed :func:`placement_seed` derives from the placement's own, up to
:data:`MAX_PLACEMENT_DRAWS` times, and records how many draws it took. :func:`draw_placement`
itself still gives up, as §7.8-D2's era check reads it.

A placement reads the archive's index only: dates, cells and rosters, never a trial value.

References
----------
- ``docs/pre_registration.md`` §6.8 item 2, §4.5, §5.3, §6.7.
- ``docs/preregistration_design_notes.md`` 2026-09-26; 2026-11-28 (both entries).
- ``docs/amendments.md`` 2026-11-26 (fourth entry); 2026-12-18 (first entry), the whole-placement
  redraw.
- ``docs/phase6_diagnostics.md`` 2026-12-18: the ten placements event 25 leaves undrawn.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.config import RNG_SEED, TUNING_SET
from gcpsig.eventset.admission import admit_windows
from gcpsig.eventset.index import ArchiveIndex
from gcpsig.eventset.matching import MatchedWindow, Occupancy, match_window
from gcpsig.eventset.plan import PlannedWindow
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.network.inputs import central_windows, period_triples
from gcpsig.network.period import period_phase5_test
from gcpsig.network.phase5 import NULL_DRAWS, NullTable, run_phase5
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.period_rule import combined_p
from gcpsig.supervised.phase3.features import WindowSource, contrast_features
from gcpsig.supervised.phase3.period import period_reading, prepare_period_blocks
from gcpsig.supervised.phase3.run import HEADLINE_DEPTH, HEADLINE_KERNEL, HEADLINE_T
from gcpsig.supervised.test_a import run_test_a_on_features

#: The causes a shifted event is drawn again for.
REDRAW_CAUSES: Final[tuple[str, ...]] = ("registered", "placement", "admission", "unmatched")
#: Draws allowed for one event before the placement is refused: the span is 518 days and holds 41
#: events, so a placement that needs this many has a geometry the rules cannot place.
MAX_DRAWS: Final[int] = 10_000
#: Whole placements the lock-in reader draws before it refuses one (amendment 2026-12-18, first
#: entry). A placement gives up about 5% of the time on the tuning set, so 100 in a row is not
#: expected to happen (``docs/phase6_diagnostics.md`` 2026-12-18).
MAX_PLACEMENT_DRAWS: Final[int] = 100


class PlacementNotDrawnError(ValueError):
    """A placement's draw gave up: an event, or the placement's matching, drawn :data:`MAX_DRAWS` times.

    A draw from a fixed seed gives up again from that seed, so §7.8-D2's era check reads it as an
    epoch too small to test (the owner's decision of 2026-12-10 on round 7's I1 and set F's joint
    case (option C), amendment 2026-12-10, third entry). A :class:`ValueError`, as the draw raised
    before. The lock-in reader (:func:`read_placement`) draws such a placement again from a seed of
    its own, and raises it too when :data:`MAX_PLACEMENT_DRAWS` draws all give up (amendment
    2026-12-18, first entry).
    """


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


def _shift_bounds(
    windows: Windows, t_window: PlannedWindow, first_day: date, last_day: date
) -> tuple[int, int]:
    """Return the least and greatest shifts keeping the schedule inside the span, unchecked."""
    t_end = t_window.t_start + timedelta(seconds=t_window.duration_seconds - 1)
    first = min([s for s, _ in windows] + [t_window.t_start]).astimezone(UTC).date()
    last = max([e for _, e in windows] + [t_end]).astimezone(UTC).date()
    return (first_day - first).days, (last_day - last).days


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
    low, high = _shift_bounds(windows, t_window, first_day, last_day)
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


def _refusal(
    moved: Windows,
    moved_t: PlannedWindow,
    *,
    real: Occupancy,
    busy: Occupancy | None,
    index: ArchiveIndex,
    tau: int,
) -> str | None:
    """Return the cause a shifted event is drawn again for, or ``None`` where it has a place.

    The module's rules, in the order a draw reads them (:data:`REDRAW_CAUSES`' first three): its
    registered windows share a second with a real registered window (``real``) or with another
    event of the placement (``busy``; ``None`` for an event placed alone), or its T-window is not
    admitted (§4.2's bar, §5.1's complete sub-path at ``tau``). :func:`draw_placement` and
    :func:`admissible_shifts` both read it, so the shifts the second counts are the ones the first
    accepts.
    """
    if _overlaps(real, moved):
        return "registered"
    if busy is not None and _overlaps(busy, moved):
        return "placement"
    if not admit_windows([moved_t], index, tau=tau).formal:
        return "admission"
    return None


def admissible_shifts(
    registry: EventRegistry,
    window: PlannedWindow,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    tau: int,
) -> tuple[int, ...]:
    """Return every whole-day shift a placement may give one event placed alone, in order.

    The shifts :func:`draw_placement` draws among (:func:`shift_range`, empty where the event's
    schedule is longer than the span) that its rules accept for the event on its own
    (:func:`_refusal` with no other event of the placement): its registered windows clear of every
    parsed event's in ``registry``, its own included, and its T-window admitted on ``index``. It is
    enumerated, not drawn, so an event with none is known to have none, not merely missed.

    It leaves out the §4.5 baseline, which :func:`first_placement` reads, and another placed
    event's windows, which a draw meets only in the draw: an event with shifts here can still have
    no placement, and events each with a placement can still give a placement that cannot be drawn.

    Raises
    ------
    KeyError
        If the event is not in ``registry``.
    ValueError
        If ``tau`` is below 2, or a moved T-window reads outside the index's span.
    """
    windows = tuple({e.id: e for e in registry.events}[window.event_id].windows)
    real = Occupancy(_intervals([tuple(e.windows) for e in registry.events]))
    low, high = _shift_bounds(windows, window, first_day, last_day)
    shifts = []
    for days in range(low, high + 1):
        moved, moved_t = _shifted(windows, window, days)
        if _refusal(moved, moved_t, real=real, busy=None, index=index, tau=tau) is None:
            shifts.append(days)
    return tuple(shifts)


def first_placement(
    registry: EventRegistry,
    window: PlannedWindow,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    pool_first_day: date,
    pool_last_day: date,
    tau: int,
) -> int | None:
    """Return the first whole-day shift that places one event alone, or ``None`` where none does.

    The shifts :func:`admissible_shifts` lists, in order, read with the third test on which
    :func:`draw_placement` draws an event again: a §4.5 baseline for the shifted T-window, matched
    in the pool span, ``pool_first_day`` to ``pool_last_day``, with the real registered windows and
    the event's own moved windows as event time, as the draw matches a placement holding that event
    alone. ``None`` is decided over every shift the span allows, not drawn, so an event with no
    placement is known to have none (the owner's decision of 2026-12-10 on round 7's I1 and set F's
    joint case (option C), amendment 2026-12-10, third entry).

    A match has a baseline exactly where its §4.5 pool holds a candidate: the draw keeps the first
    candidate of a shuffled pool, and Phase 5's preference falls back to the pool where no exact
    set is. So whether it has one does not depend on the stream it is drawn with.

    Raises
    ------
    KeyError
        If the event is not in ``registry``.
    ValueError
        If ``tau`` is below 2, the pool span does not hold the span, or a moved T-window or a
        candidate reads outside the index's span.
    """
    if not (pool_first_day <= first_day and last_day <= pool_last_day):
        raise ValueError(
            f"the pool span {pool_first_day} .. {pool_last_day} must hold the placement span "
            f"{first_day} .. {last_day}"
        )
    windows = tuple({e.id: e for e in registry.events}[window.event_id].windows)
    real_intervals = _intervals([tuple(e.windows) for e in registry.events])
    shifts = admissible_shifts(
        registry, window, index=index, first_day=first_day, last_day=last_day, tau=tau
    )
    for days in shifts:
        moved, moved_t = _shifted(windows, window, days)
        matched = match_window(
            moved_t.t_start,
            moved_t.duration_seconds,
            tau=tau,
            index=index,
            first_day=pool_first_day,
            last_day=pool_last_day,
            occupancy=Occupancy(real_intervals + _intervals([moved])),
            rng=np.random.default_rng(RNG_SEED),
        )
        if matched.baselines:
            return days
    return None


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
    pool_first_day: date | None = None,
    pool_last_day: date | None = None,
) -> Placement:
    """Draw one §6.8.2 placement of the ``planned`` T-windows' events, on ``index``.

    ``registry`` is every parsed event, whose registered windows are the non-event time a shifted
    event must avoid. ``planned`` holds the events' T-windows in the plan's registry order.

    ``first_day`` and ``last_day`` are the span each event's date is drawn in. The §4.5 baselines
    are drawn from the pool span, ``pool_first_day`` to ``pool_last_day``, which defaults to the
    same span: §6.8.2's own placement, unchanged. §7.8-D2's era check places each pseudo-event
    within its roster epoch and draws its baselines, as a main-set event's are, from the whole main
    set (amendment 2026-12-05, second entry), so it passes the epoch as the span and the main set
    as the pool.

    Raises
    ------
    KeyError
        If a planned event is not in ``registry``.
    ValueError
        If an event's schedule cannot fit the span, or the pool span does not hold the span.
    PlacementNotDrawnError
        If an event is drawn :data:`MAX_DRAWS` times without a place, or the placement is matched
        :data:`MAX_DRAWS` times without every baseline.
    """
    pool_first = first_day if pool_first_day is None else pool_first_day
    pool_last = last_day if pool_last_day is None else pool_last_day
    if not (pool_first <= first_day and last_day <= pool_last):
        raise ValueError(
            f"the pool span {pool_first} .. {pool_last} must hold the placement span "
            f"{first_day} .. {last_day}"
        )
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
            cause = _refusal(moved, moved_t, real=real, busy=busy, index=index, tau=tau)
            if cause is None:
                return moved, moved_t, days
            redraws[cause] += 1
        raise PlacementNotDrawnError(
            f"event {t_window.event_id} was drawn {MAX_DRAWS} times without a place"
        )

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
                        first_day=pool_first,
                        last_day=pool_last,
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
        raise PlacementNotDrawnError(
            f"the placement was matched {MAX_DRAWS} times without every baseline"
        )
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


# ---------------------------------------------------------------------------
# One replicate: a placement read through production (§6.8.2, amendment 2026-11-29, tenth entry)
# ---------------------------------------------------------------------------

#: The placed events' registry ids, apart from every registered one's.
PSEUDO_OFFSET: Final[int] = 1_000_000
#: The lock-in runner's seed stream, apart from every other.
SHUFFLED_STREAM: Final[int] = 6_821
#: A placement's draws, the seed's last coordinate.
PLACE, TEST_A_DRAW, PERIOD_DRAW, P5_DRAW, P5_PERIOD_DRAW = 1, 2, 3, 4, 5

SeedOf = Callable[[int], np.random.SeedSequence]


def lock_in_seeds(placement: int) -> SeedOf:
    """Return a lock-in replicate's seeds: the run's stream, the placement, and each draw's code."""

    def seed_of(code: int) -> np.random.SeedSequence:
        return np.random.SeedSequence(RNG_SEED, spawn_key=(SHUFFLED_STREAM, placement, code))

    return seed_of


def pseudo_registry(registry: EventRegistry, placement: Placement) -> EventRegistry:
    """Return ``registry`` with each placed event beside it, at :data:`PSEUDO_OFFSET` plus its id.

    The period rule plans its blocks from a registry; the placed events carry their shifted
    windows, so their tiles and shadow weeks are the placement's.
    """
    by_id = {e.id: e for e in registry.events}
    return EventRegistry(
        events=(
            *registry.events,
            *(
                replace(by_id[e.event_id], id=PSEUDO_OFFSET + e.event_id, windows=e.windows)
                for e in placement.events
            ),
        )
    )


@dataclass(frozen=True)
class ShuffledReplicate:
    """One placement's five underlying p-values, their combinations, and what it redrew.

    The fields the split-level arms read are named as §6.8.1's replicate names them
    (:class:`gcpsig.controls.runners.pseudorandom_substrate.SubstrateReplicate`), so one reader
    serves both controls.
    """

    replicate: int
    central_p: float
    keep_p: float
    flip_p: float
    pair_p: float
    combined_p: float
    p5_central_p: float
    p5_period_p: float
    p5_combined_p: float
    p5_d2_p: float
    n_events: int
    n_blocks: int
    central_only: int
    fell_back: int
    redraws: dict[str, int]
    #: What the placement's period-rule read-once pass took out, each position with the blocks
    #: that read its tiles first, and the pairs of blocks whose kept tiles partly overlap
    #: (:meth:`gcpsig.supervised.phase3.period.PeriodBlocks.sharing_record`; amendment 2026-12-09,
    #: seventh entry). Empty in a record written before it, which read every shared tile in both
    #: blocks.
    period_tiles: Mapping[str, Sequence[Mapping[str, Any]]] = field(default_factory=dict)
    #: How many whole placements were drawn to reach this one: 1 when its own seed's draw held
    #: every event (amendment 2026-12-18, first entry). ``redraws`` are this draw's. 1 in a record
    #: written before the amendment, whose reader drew once.
    placement_draws: int = 1


def placement_seed(seed_of: SeedOf, draw: int) -> np.random.SeedSequence:
    """Return the seed of a placement's ``draw``-th whole draw (amendment 2026-12-18, first entry).

    Draw 1 is the placement's own seed, ``seed_of(PLACE)``, so a placement whose first draw holds
    every event is drawn as it was before the amendment. Draw ``a`` ≥ 2 is the (a − 1)-th child
    :meth:`numpy.random.SeedSequence.spawn` gives that seed: its entropy and pool size, its spawn key
    extended by ``a − 2``. Each child is a seed sequence of its own, independent of the parent's
    stream and of every other child's.

    Raises
    ------
    ValueError
        If ``draw`` is below 1.
    """
    if draw < 1:
        raise ValueError(f"a placement's draws are counted from 1, not {draw}")
    own = seed_of(PLACE)
    if draw == 1:
        return own
    return np.random.SeedSequence(
        own.entropy, spawn_key=(*own.spawn_key, draw - 2), pool_size=own.pool_size
    )


def read_placement(
    registry: EventRegistry,
    planned: Sequence[PlannedWindow],
    *,
    index: ArchiveIndex,
    processed_dir: Path | str | None,
    seed_of: SeedOf,
    c_phi: float,
    replicate: int = 0,
    n_permutations: int = B_PREREG,
    exploratory_reason: str | None = None,
    phase5_null_draws: int | None = NULL_DRAWS,
    null_table: NullTable | None = None,
    window_of: WindowSource | None = None,
    first_day: date = TUNING_SET[0],
    last_day: date = TUNING_SET[1],
    tau: int = SUBPATH_TAU_HEADLINE,
) -> ShuffledReplicate:
    """Draw one placement and read it through production: Test A's three streams, Phase 5's two.

    The placement (:func:`draw_placement`), drawn on :func:`placement_seed`'s seeds in turn until
    a draw holds every event, at most :data:`MAX_PLACEMENT_DRAWS` times (amendment 2026-12-18,
    first entry); only a draw that gives up (:class:`PlacementNotDrawnError`) is drawn again, and
    the draws taken are the record's ``placement_draws``. Test A's central window against its §4.5 baselines
    and the period rule's halves on the placed events' tiles, shadows weeks of the tuning set;
    Phase 5's central joint headline against its own exact-set baselines, read event by event, and
    its period reading. ``processed_dir`` is the tuning archive; ``window_of`` stands in for it on a
    synthetic one. ``seed_of`` gives each draw's seed by its code (:data:`PLACE`...), the lock-in
    run's :func:`lock_in_seeds`; every permutation is the placement's own (the owner's rule of
    2026-11-28).

    Raises
    ------
    ProtocolViolationError
        If ``n_permutations`` is below §7's B = 10,000 without an ``exploratory_reason``.
    PlacementNotDrawnError
        If all :data:`MAX_PLACEMENT_DRAWS` draws give up.
    RuntimeError
        If the period rule's blocks are not the placement's own events and shadow weeks.
    """
    require_prereg_permutations(
        n_permutations,
        context="§6.8.2 on the tuning set, one placement",
        exploratory_reason=exploratory_reason,
    )
    placement: Placement | None = None
    draws = 0
    while placement is None:
        draws += 1
        try:
            placement = draw_placement(
                registry,
                planned,
                index=index,
                first_day=first_day,
                last_day=last_day,
                tau=tau,
                rng=np.random.default_rng(placement_seed(seed_of, draws)),
            )
        except PlacementNotDrawnError as gave_up:
            if draws >= MAX_PLACEMENT_DRAWS:
                raise PlacementNotDrawnError(
                    f"replicate {replicate}: all {draws} whole draws of the placement gave up; "
                    f"the last: {gave_up}"
                ) from gave_up

    def int_seed(code: int) -> int:
        return int(seed_of(code).generate_state(1)[0])

    windows = [e.t_window for e in placement.events]
    contrast = contrast_features(
        processed_dir,
        list(zip(windows, placement.test_a, strict=True)),
        tau=tau,
        window_of=window_of,
    )
    events, baselines = contrast.at_depth(HEADLINE_DEPTH)
    central = run_test_a_on_features(
        events,
        baselines,
        depth=HEADLINE_DEPTH,
        T_seconds=HEADLINE_T,
        c_phi=c_phi,
        kernel=HEADLINE_KERNEL,
        B=n_permutations,
        seed=int_seed(TEST_A_DRAW),
        exploratory_reason=exploratory_reason,
    )
    blocks = prepare_period_blocks(
        processed_dir,
        pseudo_registry(registry, placement),
        [PSEUDO_OFFSET + e.event_id for e in placement.events],
        index=index,
        first_day=first_day,
        last_day=last_day,
        tau=tau,
        sample_set="tuning",
        window_of=window_of,
    )
    mine = {PSEUDO_OFFSET + e.event_id: e.weeks for e in placement.events}
    if any(mine[k] != w for k, w in zip(blocks.event_ids, blocks.weeks, strict=True)) or any(
        (why == "fewer_than_five_weeks") != (mine[k] is None) for k, why in blocks.left.items()
    ):
        raise RuntimeError("the period rule's blocks are not the placement's events and weeks")
    period = period_reading(
        blocks,
        c_phi=c_phi,
        n_permutations=n_permutations,
        exploratory_reason=exploratory_reason,
        seed=int_seed(PERIOD_DRAW),
    )
    central5 = central_windows(
        processed_dir, list(zip(windows, placement.phase5, strict=True)), window_of=window_of
    )
    phase5 = run_phase5(
        central5.events,
        central5.baselines,
        B=n_permutations,
        seed=int_seed(P5_DRAW),
        exploratory_reason=exploratory_reason,
        active_set_shortfall_reason=central5.shortfall_reason(),
        null_draws=phase5_null_draws,
        baseline_events=central5.baseline_events,
        null_table=null_table,
    )
    phase5_period = period_phase5_test(
        period_triples(
            processed_dir,
            blocks,
            null_draws=phase5_null_draws,
            exploratory_reason=exploratory_reason,
            null_table=null_table,
            window_of=window_of,
        ),
        n_permutations=n_permutations,
        seed=int_seed(P5_PERIOD_DRAW),
        exploratory_reason=exploratory_reason,
    )
    return ShuffledReplicate(
        replicate=replicate,
        central_p=float(central.p_value),
        keep_p=float(period.p_keep),
        flip_p=float(period.p_flip),
        pair_p=float(period.p_pair),
        combined_p=float(combined_p(central.p_value, period.p_pair)[0]),
        p5_central_p=float(phase5.joint_headline.p_value),
        p5_period_p=float(phase5_period.p),
        p5_combined_p=float(combined_p(phase5.joint_headline.p_value, phase5_period.p)[0]),
        p5_d2_p=float(phase5.second_moment.ran().p_value),
        n_events=len(placement.events),
        n_blocks=len(blocks.event_ids),
        central_only=len(placement.central_only),
        fell_back=len(central5.fell_back),
        redraws=dict(placement.redraws),
        period_tiles=blocks.sharing_record(),
        placement_draws=draws,
    )


def lock_in_echo(*, c_phi: float, event_dates: tuple[date, date]) -> dict[str, Any]:
    """Return the lock-in verdict's echo: the run's construction, at the registered values.

    ``event_dates`` is the placements' span, which the gate holds inside the tuning set; ``c_phi``
    the selected c, which it reads against the event-set verdict's.
    """
    return {
        "synthetic_stand_in": False,
        "c_phi": float(c_phi),
        "seed": int(RNG_SEED),
        "stream": SHUFFLED_STREAM,
        "B": int(B_PREREG),
        "depth": int(HEADLINE_DEPTH),
        "T_seconds": int(HEADLINE_T),
        "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
        "phase5_null_draws": int(NULL_DRAWS),
        "event_dates": {"start": event_dates[0].isoformat(), "end": event_dates[1].isoformat()},
    }
