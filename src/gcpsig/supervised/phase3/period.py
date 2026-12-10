r"""Phase 3's second window rule on an archive: its blocks, its reading, its locus and Test D.

§5.3's rule (amendment 2026-11-25 and its second and third entries) needs the archive in three
places, which this module holds; the statistic itself is :mod:`gcpsig.supervised.period_rule`'s.

- :func:`prepare_period_blocks` builds each event's block: its tiles, its five shadow weeks, the
  positions every schedule's tile admits (§4.2's bar and §5.1's complete sub-path, read on the
  archive index) and no earlier block reads a second of (:func:`gcpsig.supervised.period_rule.
  read_once`), and each schedule's sums over its kept tiles' unweighted §5.1 features at
  τ_s\* = 3 and L = 5. An event with fewer than five admissible weeks, or with no position left,
  leaves the rule, and the reason is kept; the pairs of events sharing tiles are kept too. Its
  first part, which reads no cell, is :func:`schedule_geometry`, and the events it is given at the
  headline are :func:`headline_period_event_ids`': the lock-in's synthetic period runs read both
  (amendment 2026-12-08, twenty-ninth entry).
- :func:`period_reading` runs the rule at the selected c, and :func:`period_locus_result` reads
  §7.6's locus on one row a schedule at c = 0.5, through Test B's own entry point.
- :func:`period_arm_blocks` reads the blocks on one of §8's out-of-bound and error-list arms:
  the primary analysis's events, weeks and kept positions, the arm's trials (amendment
  2026-11-26, second entry).
- :func:`period_test_d` moves every tile of every block by each of §6.4's twelve perturbations,
  admits a moved position where every moved tile reads only main-set days the archive holds, no
  moved shadow tile shares a second with registered time, and every moved tile passes §4.2's bar
  and has a complete sub-path; it returns the pair's p at each.

**Choices made here, stated.** The events are the plan's events of the set at the headline T,
before the central window's admission and matching, so an event whose central window fails its own
rules still enters this one with its own positions. A tile that would read outside the archive
index's span reads as having no cell, so its position fails §4.2's bar: the span is the set's, and
§5.3 reads only the set's days. Each tile's feature is built from the archive one window at a time,
as :func:`gcpsig.supervised.phase3.features.contrast_features` builds the central contrasts'.

References
----------
- ``docs/pre_registration.md`` §5.3, §6.4, §7.6.
- ``docs/amendments.md`` 2026-11-25 and its second and third entries; 2026-11-26, second entry.
- ``docs/phase3_diagnostics.md`` 2026-11-25 and its second and third entries; 2026-12-09, third
  entry (the read-once rule's null rates before and after, and its cost in positions).
- The owner's decision of 2026-12-09 on item 21 (b): a second is read once in the rule, by the
  first event in registry order (review round 12, protocol lens K1 and behaviour lens I1).
"""

from __future__ import annotations

from collections.abc import Container, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import UNSYNCHRONISED_EGGS
from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset.index import ArchiveIndex, WindowCells
from gcpsig.eventset.matching import Occupancy, registered_occupancy
from gcpsig.eventset.plan import LOCKED_DURATIONS, plan_event_windows
from gcpsig.eventset.sets import sets_read
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, NoCompleteSubpathError, window_feature
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.features import (
    ArmLeftNoSubpathError,
    ContrastFeatures,
    WindowSource,
    arm_window,
)
from gcpsig.supervised.phase3.reports import reported_netvar
from gcpsig.supervised.phase3.run import HEADLINE_T, PERIOD_ARM
from gcpsig.supervised.test_b import TestBResult, run_test_b_on_features
from gcpsig.supervised.test_d import PERTURBATION_LABELS, perturbation_spec, perturbed_span

#: The depth the rule reads (§5.3: the headline's).
PERIOD_DEPTH: Final[int] = 5

LeftReason = Literal["fewer_than_five_weeks", "no_kept_position", "tiles_read_once"]
Span = tuple[datetime, int]


@dataclass(frozen=True, eq=False)
class PeriodBlocks:
    """The rule's blocks on one set: who is in, with which weeks and positions, and their sums."""

    #: The events in the rule, in block order.
    event_ids: tuple[int, ...]
    #: Each event's five shadow weeks, nearest first.
    weeks: tuple[tuple[int, ...], ...]
    #: Each event's schedule: every tile's start, before the data rules.
    tile_starts: tuple[tuple[datetime, ...], ...]
    #: Each block's kept positions, unperturbed.
    kept: tuple[npt.NDArray[np.bool_], ...]
    #: Each schedule's sums over its kept tiles' unweighted features (:meth:`BlockSums.at_c`).
    sums: pr.BlockSums
    #: The events that left the rule, with the reason: fewer than five admissible weeks; every
    #: position in the set holding a tile an earlier kept position reads (``"tiles_read_once"``,
    #: :func:`gcpsig.supervised.period_rule.read_once`); or no position the pass keeps that every
    #: schedule's tile admits.
    left: dict[int, LeftReason] = field(default_factory=dict)
    #: The positions the read-once pass took out, each with the blocks that read its tiles first
    #: (:class:`gcpsig.supervised.period_rule.TakenOut`; amendment 2026-12-09, seventh entry), in
    #: the pass's order.
    taken_out: tuple[pr.TakenOut, ...] = ()
    #: The pairs of blocks whose kept tiles partly overlap, with the seconds they share
    #: (:class:`gcpsig.supervised.period_rule.TileOverlap`).
    overlaps: tuple[pr.TileOverlap, ...] = ()
    #: Each schedule's sum over its kept tiles of the tile's netvar, ``(blocks, 6)``: the mean of
    #: z_net(t)² over the seconds some egg reports (:func:`gcpsig.supervised.phase3.reports.
    #: reported_netvar`; amendment 2026-12-08, eighth entry), which §7.4's S reads where the rule
    #: carries Test A (:meth:`schedule_netvars`). ``None`` on blocks built without the archive's
    #: seconds, a calibration's, which read no S.
    netvars: npt.NDArray[np.float64] | None = None

    def sharing_record(self) -> dict[str, list[dict[str, Any]]]:
        """Return what the read-once pass took out and kept twice, as a record states it.

        Amendment 2026-12-08 (sixteenth entry)'s disclosure of the central windows
        (``window_sharing``'s ``read_once`` and ``partial_overlaps``,
        :meth:`gcpsig.eventset.plan.EventWindowPlan.window_sharing`) for the period rule's tiles,
        amendment 2026-12-09, seventh entry: "The record lists each position taken out with the
        block that read its tile first, and each pair of blocks whose kept tiles share seconds, with
        how many."
        """
        return {
            "read_once": [t.record() for t in self.taken_out],
            "partial_overlaps": [o.record() for o in self.overlaps],
        }

    def schedule_netvars(self) -> npt.NDArray[np.float64]:
        """Return each schedule's mean tile netvar, ``(blocks, 6)``: S's one row a schedule.

        Raises
        ------
        ValueError
            If the blocks hold no netvars.
        """
        if self.netvars is None:
            raise ValueError("these blocks were built without their tiles' netvars")
        return np.asarray(self.netvars / self.sums.n_tiles[:, None], dtype=np.float64)


def _cells(
    index: ArchiveIndex, start: datetime, duration: int, first_day: date, last_day: date
) -> WindowCells | None:
    if not pr.in_span(start, first_day, last_day, duration=duration):
        return None
    return index.window(start, duration)


def _blocks_read_once(
    registry: EventRegistry,
    event_ids: Sequence[int],
    *,
    held_days: Container[date],
    first_day: date,
    last_day: date,
    sample_set: str,
) -> tuple[
    list[tuple[int, tuple[int, ...], list[tuple[datetime, ...]]]],
    pr.ReadOnce,
    dict[int, LeftReason],
]:
    """Return each block's weeks and schedules, the read-once pass over them, and who left before it.

    §5.3's shadow weeks, then amendment 2026-12-09 (seventh entry)'s pass on the schedules alone,
    before any cell is read: the positions in the span
    (:func:`gcpsig.supervised.period_rule.positions_in_span`) taken in registry order, then time
    order (:func:`gcpsig.supervised.period_rule.read_once`).
    """
    by_id = {e.id: e for e in registry.events}
    occupancy = registered_occupancy(registry)
    planned: list[tuple[int, tuple[int, ...], list[tuple[datetime, ...]]]] = []
    left: dict[int, LeftReason] = {}
    for event_id in event_ids:
        starts = pr.schedule_tile_starts(by_id[event_id].windows)
        weeks = pr.shadow_weeks(
            starts, occupancy=occupancy, held_days=held_days, sample_set=sample_set
        )
        if weeks is None:
            left[event_id] = "fewer_than_five_weeks"
            continue
        planned.append((event_id, weeks, [starts, *(pr.moved(starts, k) for k in weeks)]))
    once = pr.read_once(
        [p[0] for p in planned],
        [p[2] for p in planned],
        [pr.positions_in_span(p[2], first_day, last_day) for p in planned],
    )
    return planned, once, left


@dataclass(frozen=True, eq=False)
class ScheduledBlock:
    """One block read on its schedules alone, before any cell: who, which weeks, which positions."""

    event_id: int
    #: The event's five shadow weeks, nearest first.
    weeks: tuple[int, ...]
    #: The event's schedule, then each shadow's, in week order: every tile's start.
    schedules: tuple[tuple[datetime, ...], ...]
    #: The positions the read-once pass keeps (:func:`gcpsig.supervised.period_rule.read_once`):
    #: in the span, and no tile read at a position already kept.
    read: npt.NDArray[np.bool_]


@dataclass(frozen=True, eq=False)
class ScheduleGeometry:
    """The rule's blocks on the schedules alone: §5.3's shadow weeks and the read-once pass."""

    #: The events the geometry was built for, in the order given (registry order).
    event_ids: tuple[int, ...]
    #: Each block still in the rule after the pass, in registry order; one with no position in the
    #: span is here too, with no position read, and leaves at the data rules.
    blocks: tuple[ScheduledBlock, ...]
    #: The pass itself: what it took out, and the partial overlaps of the tiles it kept.
    once: pr.ReadOnce
    #: The events that left before any cell is read: ``"fewer_than_five_weeks"``, or
    #: ``"tiles_read_once"`` where every position in the span holds a tile already read.
    left: dict[int, LeftReason]


def schedule_geometry(
    registry: EventRegistry,
    event_ids: Sequence[int],
    *,
    held_days: Container[date],
    first_day: date,
    last_day: date,
    sample_set: str = "main",
) -> ScheduleGeometry:
    """Return the rule's blocks for ``event_ids`` read on the schedules alone (§5.3, item 2).

    The part of :func:`prepare_period_blocks` that reads no cell: each event's schedule and its
    five shadow weeks on ``held_days``, then amendment 2026-12-09 (seventh entry)'s read-once pass
    (:func:`_blocks_read_once`), and the events either leaves. §4.2's bar and the sub-path then
    read only the positions a block's :attr:`ScheduledBlock.read` holds. A synthetic calibration
    whose every tile passes both reads this geometry as the archive's, every day held (amendment
    2026-12-08, twenty-ninth entry: §9.2's period floors, §6.8.6's period arm and §6.8.7's period
    reading, through :func:`gcpsig.controls.runners.period_floors.registry_geometry`).

    Raises
    ------
    KeyError
        If an event is not in ``registry``.
    """
    planned, once, left = _blocks_read_once(
        registry,
        event_ids,
        held_days=held_days,
        first_day=first_day,
        last_day=last_day,
        sample_set=sample_set,
    )
    blocks: list[ScheduledBlock] = []
    for (event_id, weeks, schedules), read in zip(planned, once.kept, strict=True):
        in_span = pr.positions_in_span(schedules, first_day, last_day)
        if in_span.any() and not read.any():
            left[event_id] = "tiles_read_once"
            continue
        blocks.append(ScheduledBlock(event_id, weeks, tuple(tuple(s) for s in schedules), read))
    return ScheduleGeometry(
        event_ids=tuple(int(e) for e in event_ids), blocks=tuple(blocks), once=once, left=left
    )


def _passes(cells: WindowCells | None, tau: int) -> bool:
    return cells is not None and pr.tile_passes(cells, tau=tau)


#: §8's arms the period rule is re-run on (amendment 2026-11-26, second entry).
PERIOD_ARMS: Final[tuple[str, ...]] = ("out_of_bound_excluded", "error_list")


def _tile_reading(
    processed_dir: Path | None,
    start: datetime,
    duration: int,
    tau: int,
    excluded_eggs: frozenset[int],
    arm: str,
    window_of: WindowSource | None = None,
) -> tuple[npt.NDArray[np.float64], float]:
    """Return one tile's feature and its netvar, its out-of-bound trials removed on that arm.

    Both from the one window read: the §5.1 feature over the tile's complete sub-paths, and the
    mean of z_net(t)² over the seconds some egg reports, which §7.4's S reads (amendment
    2026-12-08, eighth entry; :func:`gcpsig.supervised.phase3.reports.reported_netvar`).

    Raises
    ------
    ValueError
        On the primary analysis, if the tile has no complete sub-path, which the index read it to
        have.
    ArmLeftNoSubpathError
        On an arm, if its removal leaves the tile with no complete sub-path (§8).
    """
    # The arm's trials are the central rule's decision (round 1, reuse R3: this was a copy).
    window = arm_window(processed_dir, start, duration, arm, excluded_eggs, window_of)
    try:
        feature = window_feature(window, tau=tau, depth=PERIOD_DEPTH)
    except NoCompleteSubpathError as exc:
        if arm == "primary":
            raise ValueError(
                f"the tile at {start.isoformat()} has no complete {tau}-second sub-path, which the "
                "index read it to have: the archive differs from the index"
            ) from exc
        raise ArmLeftNoSubpathError(arm, "tile", start.isoformat(), tau, "the tile") from exc
    return feature, reported_netvar(window.network_z_series(), window.reported_seconds())


def _schedule_sums(
    processed_dir: Path | None,
    spans: Sequence[Span],
    tau: int,
    groups: Sequence[npt.NDArray[np.intp]],
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    arm: str = "primary",
    window_of: WindowSource | None = None,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], float]:
    """Return one schedule's feature sum, per-group squared-norm sums and netvar sum over its tiles."""
    total: npt.NDArray[np.float64] | None = None
    squares = np.zeros(len(groups), dtype=np.float64)
    netvar = 0.0
    for start, duration in spans:
        f, v = _tile_reading(processed_dir, start, duration, tau, excluded_eggs, arm, window_of)
        total = f.copy() if total is None else total + f
        squares += np.asarray([float(f[g] @ f[g]) for g in groups])
        netvar += v
    if total is None:
        raise ValueError("a schedule with no kept tile has no sum")
    return total, squares, netvar


def _block(
    processed_dir: Path | None,
    schedules: Sequence[Sequence[Span]],
    keep: npt.NDArray[np.bool_],
    tau: int,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    arm: str = "primary",
    window_of: WindowSource | None = None,
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    groups = pr.feature_groups(PERIOD_DEPTH)
    rows = [
        _schedule_sums(
            processed_dir,
            [s for s, k in zip(spans, keep, strict=True) if k],
            tau,
            groups,
            excluded_eggs,
            arm,
            window_of,
        )
        for spans in schedules
    ]
    return (
        np.stack([r[0] for r in rows]),
        np.stack([r[1] for r in rows]),
        np.asarray([r[2] for r in rows], dtype=np.float64),
    )


def prepare_period_blocks(
    processed_dir: Path | str | None,
    registry: EventRegistry,
    event_ids: Sequence[int],
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    tau: int,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
    sample_set: str = "main",
    window_of: WindowSource | None = None,
) -> PeriodBlocks:
    """Build the rule's blocks for ``event_ids`` from the archive (§5.3, items 1 and 2).

    ``excluded_eggs`` are read as absent from every tile: §4.2's seven by default, one more for
    §6.8.6's leave-one-egg re-run, with an ``index`` derived without them too
    (:meth:`gcpsig.eventset.index.ArchiveIndex.without_egg`). ``sample_set`` is the set the
    shadows are weeks of: the main set, or the tuning set for §6.8.1's and §6.8.2's controls
    (amendment 2026-11-26, fourth entry). ``window_of`` is where the trials come from in place of
    ``processed_dir``, a calibration's synthetic archive
    (:data:`gcpsig.supervised.phase3.features.WindowSource`); production leaves it out.

    **A tile is read once** (amendment 2026-12-09, seventh entry, §5.3 item 2): after the shadow
    weeks and before any cell is read, the blocks in registry order and their positions in time
    order, a position in the span one of whose six tiles starts at the same second as a tile at a
    position already kept, an earlier block's or its own, is taken out of the whole block
    (:func:`gcpsig.supervised.period_rule.read_once`). It reads the schedules alone, so whether a
    position is kept does not depend on the data; §4.2's bar and the sub-path then read only the
    positions it keeps. A block it leaves with no position leaves the rule as
    ``"tiles_read_once"``. The positions taken out and the partial overlaps of kept tiles are kept
    (:meth:`PeriodBlocks.sharing_record`). Every reading of the rule reads the positions kept here:
    its p, Test C, Test D, Phase 5, §8's arms, the battery and §7.8-A1 read
    :attr:`PeriodBlocks.kept`.

    Raises
    ------
    KeyError
        If an event is not in ``registry``.
    ValueError
        If no event keeps a position, or a tile the index admits has no feature on the archive.
    """
    directory = None if processed_dir is None else Path(processed_dir)
    geometry = schedule_geometry(
        registry,
        event_ids,
        held_days=index.days,
        first_day=first_day,
        last_day=last_day,
        sample_set=sample_set,
    )
    once, left = geometry.once, dict(geometry.left)
    ids: list[int] = []
    weeks_of: list[tuple[int, ...]] = []
    starts_of: list[tuple[datetime, ...]] = []
    kept_of: list[npt.NDArray[np.bool_]] = []
    sums: list[npt.NDArray[np.float64]] = []
    squares: list[npt.NDArray[np.float64]] = []
    netvars: list[npt.NDArray[np.float64]] = []
    tiles: list[int] = []
    for block in geometry.blocks:
        event_id, weeks, schedules, read = block.event_id, block.weeks, block.schedules, block.read
        # §4.2's bar and §5.1's sub-path, on the positions the pass keeps: a position it keeps can
        # still leave here, as before (amendment 2026-12-09, seventh entry).
        keep = np.asarray(
            [
                bool(read[i])
                and all(
                    _passes(_cells(index, s[i], pr.TILE_SECONDS, first_day, last_day), tau)
                    for s in schedules
                )
                for i in range(len(schedules[0]))
            ],
            dtype=bool,
        )
        if not keep.any():
            left[event_id] = "no_kept_position"
            continue
        spans = [[(t, pr.TILE_SECONDS) for t in s] for s in schedules]
        block_sum, block_squares, block_netvars = _block(
            directory, spans, keep, tau, excluded_eggs, window_of=window_of
        )
        ids.append(event_id)
        weeks_of.append(weeks)
        starts_of.append(schedules[0])
        kept_of.append(keep)
        sums.append(block_sum)
        squares.append(block_squares)
        netvars.append(block_netvars)
        tiles.append(int(keep.sum()))
    if not ids:
        raise ValueError("no event keeps a position in the period rule")
    return PeriodBlocks(
        event_ids=tuple(ids),
        weeks=tuple(weeks_of),
        tile_starts=tuple(starts_of),
        kept=tuple(kept_of),
        sums=pr.BlockSums(
            sums=np.stack(sums),
            squares=np.stack(squares),
            n_tiles=np.asarray(tiles, dtype=np.int64),
        ),
        left=dict(sorted(left.items())),
        taken_out=once.taken_out,
        overlaps=once.overlaps,
        netvars=np.stack(netvars),
    )


def headline_period_event_ids(
    registry: EventRegistry, *, sample_set: str = "main"
) -> tuple[int, ...]:
    """Return the events the rule's blocks are built for: a set's planned windows at the headline T.

    The event plan's windows of the set at T = 900 s (:func:`gcpsig.eventset.plan.
    plan_event_windows`), in registry order: every event §4.3 places in the set, whatever GCP's
    Include column says, and a window two events register identically read once (amendment
    2026-12-08, sixteenth entry). On the pinned registry's main set they are 467, §6.8.7's M. The
    one definition :func:`headline_period_blocks` builds the archive's blocks for, and the
    lock-in's synthetic period geometry reads (amendment 2026-12-08, twenty-ninth entry;
    :func:`gcpsig.controls.runners.period_floors.registry_read_once_positions`).
    """
    plan = plan_event_windows(registry, durations=LOCKED_DURATIONS)
    return tuple(w.event_id for w in plan.of(sample_set, HEADLINE_T))  # type: ignore[arg-type]


def headline_period_blocks(
    processed_dir: Path | str,
    registry: EventRegistry,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    sample_set: str = "main",
) -> PeriodBlocks:
    """Build the rule's blocks for a set's planned events at the headline T and τ_s.

    The one definition of the blocks the headline reads: Phase 3's driver
    (:func:`gcpsig.supervised.phase3.driver.prepare_phase3`) and Phase 5's job
    (``scripts/study1_phase5_run.py``) both call it, so Test A's and Phase 5's period readings
    read the same tiles and shadows (§5.3, §6.7; amendment 2026-11-25). The events are
    :func:`headline_period_event_ids`'.
    """
    return prepare_period_blocks(
        processed_dir,
        registry,
        headline_period_event_ids(registry, sample_set=sample_set),
        index=index,
        first_day=first_day,
        last_day=last_day,
        tau=SUBPATH_TAU_HEADLINE,
        sample_set=sample_set,
    )


def period_arm_blocks(
    primary: PeriodBlocks,
    processed_dir: Path | str,
    *,
    arm: str,
    tau: int,
    excluded_eggs: frozenset[int] = UNSYNCHRONISED_EGGS,
) -> PeriodBlocks:
    """Return the period rule's blocks on one of §8's arms (amendment 2026-11-26, second entry).

    The events, their shadow weeks and their kept positions are the primary analysis's, so the
    rule's admission reads the primary's cells, as §8 reads the arm's events and matches. Each kept
    tile's feature is read from ``processed_dir``: the primary archive with the tile's
    out-of-bound trials removed on ``"out_of_bound_excluded"``, the error-list arm's own archive
    on ``"error_list"``; shadows alike.

    Raises
    ------
    ValueError
        If ``arm`` is not one of :data:`PERIOD_ARMS`.
    ArmLeftNoSubpathError
        If the arm's removal leaves a kept tile with no complete sub-path: the arm's run is
        refused, as a window's is (§8).
    """
    if arm not in PERIOD_ARMS:
        raise ValueError(f"§8 re-runs the period rule on {PERIOD_ARMS}; got {arm!r}")
    directory = Path(processed_dir)
    sums: list[npt.NDArray[np.float64]] = []
    squares: list[npt.NDArray[np.float64]] = []
    netvars: list[npt.NDArray[np.float64]] = []
    for starts, weeks, keep in zip(primary.tile_starts, primary.weeks, primary.kept, strict=True):
        schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
        spans = [[(t, pr.TILE_SECONDS) for t in s] for s in schedules]
        block_sum, block_squares, block_netvars = _block(
            directory, spans, keep, tau, excluded_eggs, arm
        )
        sums.append(block_sum)
        squares.append(block_squares)
        netvars.append(block_netvars)
    # The arm's own netvars, so no field of the primary's is carried onto the arm's trials.
    return replace(
        primary,
        sums=pr.BlockSums(
            sums=np.stack(sums),
            squares=np.stack(squares),
            n_tiles=primary.sums.n_tiles.copy(),
        ),
        netvars=np.stack(netvars),
    )


def period_reading(
    blocks: PeriodBlocks,
    *,
    c_phi: float,
    n_permutations: int,
    exploratory_reason: str | None,
    seed: int | None = None,
) -> pr.PeriodResult:
    """Run the rule at the selected c (§5.3, items 3–5), on the harness's seed rule.

    ``seed`` replaces that rule for a caller whose replicates must draw their own permutations:
    §6.8.2's, whose placements share one archive (``docs/preregistration_design_notes.md``
    2026-11-28, second entry).
    """
    return pr.run_period_test(
        blocks.sums.at_c(c_phi, depth=PERIOD_DEPTH),
        depth=PERIOD_DEPTH,
        n_permutations=n_permutations,
        seed=seed,
        exploratory_reason=exploratory_reason,
    )


def period_locus_result(
    blocks: PeriodBlocks,
    *,
    c_phi: float,
    n_permutations: int,
    tau: int,
    exploratory_reason: str | None,
) -> TestBResult:
    """Return Test B on one row a schedule, each schedule's mean tile feature: §7.6's input.

    Events against their shadows, at ``c_phi`` (§7.6 reads c = 0.5) and τ_s = ``tau``, through
    Test B's own entry point, so the shares, the persistence share and the odd share are its.
    """
    means = blocks.sums.schedule_means()
    return run_test_b_on_features(
        means[:, 0, :],
        means[:, 1:, :].reshape(-1, means.shape[2]),
        depth=PERIOD_DEPTH,
        T_seconds=pr.TILE_SECONDS,
        c_phi=c_phi,
        B=n_permutations,
        seed=None,
        exploratory_reason=exploratory_reason,
        tau=tau,
    )


@dataclass(frozen=True)
class PeriodMove:
    """The rule under one of Test D's perturbations: its pair p and what the move kept."""

    p_pair: float
    #: The blocks with a position left, and the positions they kept.
    n_blocks: int
    n_positions: int


def period_test_c_contrast(blocks: PeriodBlocks, *, arm: str = PERIOD_ARM) -> ContrastFeatures:
    """Return the period reading's Test C contrast: one row a schedule, its mean tile feature.

    Events in block order, then each block's five shadows in week order, each row owned by its
    event, so Test C keeps an event's block whole and permutes within it (§6.3, amendment
    2026-11-25; :func:`gcpsig.supervised.phase3.run.groups_for_test_c`). The features are depth 5's,
    unweighted, as Test C reads them; the contrast has no whole-window echo.
    """
    means = blocks.sums.schedule_means()
    n, width = means.shape[0], means.shape[2]
    empty = np.zeros((0, width), dtype=np.float64)
    return ContrastFeatures(
        duration_seconds=pr.TILE_SECONDS,
        tau=3,
        arm=arm,
        event_ids=tuple(blocks.event_ids),
        baseline_event_ids=tuple(e for e in blocks.event_ids for _ in range(pr.N_SHADOWS)),
        events=np.ascontiguousarray(means[:, 0, :]),
        baselines=np.ascontiguousarray(means[:, 1:, :].reshape(n * pr.N_SHADOWS, width)),
        echo_event_rows=(),
        echo_baseline_rows=(),
        echo_events=empty,
        echo_baselines=empty,
    )


def moved_span(start: datetime, label: str) -> Span:
    """Return a tile's span under one of §6.4's perturbations: Test D's own geometry.

    A start shift moves it; a duration change of scale f makes it round(900 f) seconds long about
    its centre. Read from :func:`gcpsig.supervised.test_d.perturbed_span`, so the tiles move as
    Test D moves a window; until round 1 (reuse R1) this re-typed the arithmetic and the anchor.
    """
    kind, magnitude = perturbation_spec(label)
    return perturbed_span(start, pr.TILE_SECONDS, kind, magnitude)


def _moved_admitted(
    span: Span,
    *,
    shadow: bool,
    occupancy: Occupancy,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    tau: int,
) -> bool:
    start, duration = span
    if sets_read(start, duration) != frozenset({"main"}):
        return False
    first = int(start.timestamp())
    if shadow and occupancy.overlaps(first, first + duration):
        return False
    day = start.astimezone(UTC).date()
    last = (start + timedelta(seconds=duration - 1)).astimezone(UTC).date()
    while day <= last:
        if day not in index.days:
            return False
        day += timedelta(days=1)
    return _passes(_cells(index, start, duration, first_day, last_day), tau)


def period_test_d(
    processed_dir: Path | str,
    blocks: PeriodBlocks,
    registry: EventRegistry,
    *,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    tau: int,
    c_phi: float,
    n_permutations: int,
    exploratory_reason: str | None,
) -> dict[str, PeriodMove]:
    """Return the rule's pair p under each of §6.4's twelve perturbations (amendment 2026-11-25).

    Every tile of every block, the event's and its shadows', moves the same way. A moved position
    is read where every moved tile of it is admitted (third entry); a block left with none leaves
    that perturbation only.

    **Only the positions the unperturbed reading keeps are moved** (``blocks.kept``), as the central
    rule's perturbations read only the events its unperturbed contrast holds
    (:func:`gcpsig.supervised.test_d._admit_perturbed`): a position §5.3 took out of the unperturbed
    reading is read under no perturbation, whatever its moved tiles. Until 2026-12-09 each
    perturbation admitted its positions afresh, so a dropped position came back where its moved
    tiles passed: on a synthetic archive three of the four deciding perturbations read four
    positions where the reading they perturb kept three, and at +60 s the pair's p was 0.498
    against 0.896 confined (round 1, invariants I1). The owner's decision of 2026-12-08, item 5(a);
    its amendment is 2026-12-08's twelfth entry (drafted in
    ``docs/drafts/amendments_2026-12-08_A.md``).

    Raises
    ------
    ValueError
        If a perturbation leaves fewer than two blocks: it has no contrast, and the run stops, as
        §6.4 stops on a perturbation that admits no event.
    """
    directory = Path(processed_dir)
    occupancy = registered_occupancy(registry)
    out: dict[str, PeriodMove] = {}
    for label in PERTURBATION_LABELS:
        sums: list[npt.NDArray[np.float64]] = []
        squares: list[npt.NDArray[np.float64]] = []
        tiles: list[int] = []
        for starts, weeks, kept in zip(blocks.tile_starts, blocks.weeks, blocks.kept, strict=True):
            schedules = [starts, *(pr.moved(starts, k) for k in weeks)]
            spans = [[moved_span(t, label) for t in s] for s in schedules]
            # A position the unperturbed reading dropped is not moved (amendment 2026-12-08, twelfth
            # entry).
            keep = np.asarray(
                [
                    bool(kept[i])
                    and all(
                        _moved_admitted(
                            spans[j][i],
                            shadow=j > 0,
                            occupancy=occupancy,
                            index=index,
                            first_day=first_day,
                            last_day=last_day,
                            tau=tau,
                        )
                        for j in range(len(spans))
                    )
                    for i in range(len(starts))
                ],
                dtype=bool,
            )
            if not keep.any():
                continue
            # Test D reads the pair, not S, so the moved tiles' netvars are not kept.
            block_sum, block_squares, _ = _block(directory, spans, keep, tau)
            sums.append(block_sum)
            squares.append(block_squares)
            tiles.append(int(keep.sum()))
        if len(tiles) < 2:
            raise ValueError(f"perturbation {label} leaves {len(tiles)} block(s): no contrast")
        result = pr.run_period_test(
            pr.BlockSums(
                sums=np.stack(sums),
                squares=np.stack(squares),
                n_tiles=np.asarray(tiles, dtype=np.int64),
            ).at_c(c_phi, depth=PERIOD_DEPTH),
            depth=PERIOD_DEPTH,
            n_permutations=n_permutations,
            seed=None,
            exploratory_reason=exploratory_reason,
        )
        out[label] = PeriodMove(result.p_pair, len(tiles), int(sum(tiles)))
    return out
