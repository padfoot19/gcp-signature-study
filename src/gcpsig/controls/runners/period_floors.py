r"""§9.2's period floors at lock: each reading's 80%-power point found, and its medians read there.

Implements amendment 2026-11-30 (first entry). Each period reading of §5.3 has its own floor, the
median of its statistic at its own 80%-power point, on synthetic sets on the main-set events the
archive's period rule reads, read through the rule's tiles and shadows, at the locked c and N_cal:

**The events** (amendment 2026-12-08, twenty-ninth entry): "§9.2's period floors are drawn on the
main-set events the archive's period rule reads, which are the 467 windows above, through the
rule's tiles and shadows as §5.3 builds them". They are read through the archive's own code
(:func:`registry_geometry`): the event plan's main-set windows at T = 900 s
(:func:`gcpsig.supervised.phase3.period.headline_period_event_ids`), then their schedules, shadow
weeks and read-once pass (:func:`gcpsig.supervised.phase3.period.schedule_geometry`), every day
taken as held. On the pinned registry snapshot that is 414 of the 467 events and 17,958 tile
positions: #223 left for want of five admissible weeks and 52 by the read-once pass, which takes
5,359 of the 466 blocks' 23,317 positions (``docs/amendments.md`` 2026-12-08, twenty-ninth entry,
and 2026-12-09, seventh entry; ``docs/phase3_diagnostics.md`` 2026-12-09, second and third
entries). Until
that entry was built the sets read "the main set's calendar", Phase 4's 465 accepted events
(:func:`read_once_tiles`, still read by the dated measurements made on it).

- **The search.** Each injection runs at :data:`GRID_POINTS` multiples log-spaced from half to twice
  its provisional point (:data:`PROVISIONAL_POINTS`), :data:`SEARCH_SETS` sets a multiple. The gate
  does not read the search.
- **The crossing.** The first multiple at which the period rule's pair rejects at 0.05 in 0.80 of
  its sets, by linear interpolation in the logarithm of the multiple between the two bracketing
  points (:func:`gcpsig.controls.runners.event_set_calibration.interpolate_crossing`, the rule
  §6.8.7 registers for ρ*).
- **The final run.** :data:`FINAL_SETS` fresh sets at each point give the floors: on the spread the
  sign-keeping half's median statistic, Test C's period AUC median and Phase 5's period block
  statistic median; on the push the sign-flipping half's median.
- **The checks.** A point passes if 0.80 lies in the 95% Wilson interval of the pair's rate over its
  final sets, and each median's relative standard error from its quartiles is at most 5%
  (§6.8's median rule, :func:`gcpsig.controls.calibration_utils.median_relative_se`).
- **One refinement.** A failed point's final run joins its curve, the crossing is read again, and
  one more final run decides. Where no crossing lies in the grid, :data:`EXTENSION` more multiples
  at the same spacing are searched on the side it falls short of. A second failure fails the
  producer, and lock-in is refused under §10.

**A set.** Every event the period rule reads, at the positions it keeps
(:func:`registry_read_once_tiles`): an event with fewer than five admissible shadow weeks is read by
the central rule alone (amendment 2026-11-25, item 2; on the pinned registry #223), and each tile
is read once, a position holding a tile an earlier kept position reads taken out of its block and
a block left with none leaving the rule (amendment 2026-12-09, seventh entry, whose draft's point 7
sizes the floors on this geometry); its tiles are cut by production's rule (:func:`event_tiles`,
:func:`gcpsig.supervised.period_rule.schedule_tile_starts`), with five shadow schedules of the same
tiles. Each tile's ``(900, N)`` trial sums are drawn, its §5.1 feature computed by production
(:func:`gcpsig.paths.features.stack_window_features`) and its registered M_b triple
(:func:`gcpsig.network.phase5.registered_triple`; all-valid windows at one egg count, the
standardised construction's limit, amendment 2026-11-27). The readings are production's: the
period rule's pair and halves (:func:`gcpsig.supervised.period_rule.run_period_test`), Test C on
the rule's contrast (:func:`gcpsig.supervised.phase3.period.period_test_c_contrast`), and Phase 5's
period block statistic (:func:`gcpsig.network.period.period_phase5_test`).

**The injections**, on each event's registered seconds alone, its shadows at the same generator's
null so that with no effect event and shadow schedules are identically distributed:

- *spread*: generator (ii)'s equicorrelation at ρ = multiple · ρ_w(N, S_e), S_e the event's
  registered seconds, the claimed per-event total spread evenly over them; its construction at a
  per-second ρ, so at a constant ρ :class:`gcpsig.controls.synthetic.InterEggCorrelationGenerator`
  bit for bit;
- *push*: generator (i), every egg's mean raised by multiple · Z₀ / √(N · S_e) trial-sum SD a
  second, so the event's mean network z over its registered seconds is multiple · Z₀; at a
  constant shift :class:`gcpsig.controls.synthetic.MeanShiftGenerator` bit for bit.

**A departure from the design run, stated** (``docs/phase3_diagnostics.md`` 2026-11-23, third
entry). That run drew the push cell's shadows from generator (ii)'s Gaussian null beside binomial
events; here each set's shadows are its own injection's null.

References
----------
- ``docs/pre_registration.md`` §9.2 (the period readings' floors), §6.8 ("Replicate counts"), §5.3.
- ``docs/amendments.md`` 2026-11-25; 2026-11-27; 2026-11-30 (first entry).
- Reed, L. J. & Muench, H. (1938), log-dose interpolation; Wilson, E. B. (1927), the score interval.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, Literal

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import (
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.acquisition.registry import EventRegistry, load_event_registry
from gcpsig.anomaly.enrichment import EventWindow, from_event_registry
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls.anchor import GCP_ANCHOR_Z0, rho_window_equivalent
from gcpsig.controls.calibration_utils import MEDIAN_RELATIVE_SE, median_relative_se
from gcpsig.controls.runners.event_set_calibration import interpolate_crossing, wilson_ci
from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.eventset.matching import Occupancy
from gcpsig.mmd.permutation import B_PREREG
from gcpsig.network.period import period_phase5_test
from gcpsig.network.phase5 import registered_triple
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    require_feature_form,
    stack_features,
)
from gcpsig.supervised import period_rule as pr
from gcpsig.supervised.phase3.period import (
    PERIOD_DEPTH,
    PeriodBlocks,
    ScheduleGeometry,
    headline_period_event_ids,
    period_test_c_contrast,
    schedule_geometry,
)
from gcpsig.supervised.phase3.run import groups_for_test_c
from gcpsig.supervised.test_c import run_test_c_on_features

F32 = npt.NDArray[np.float32]
F64 = npt.NDArray[np.float64]
Injection = Literal["spread", "push"]

#: The form this harness computes its tiles' §5.1 feature in (amendment 2026-12-10, sixth
#: entry): the exact polynomial form, since its trials are drawn in memory. A harness whose check
#: against iisignature fails computes it through iisignature, and this is where that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL

#: The lock-in verdict's control id.
CONTROL_ID: Final[str] = "§9.2 (period floors)"
#: The run's seed stream, apart from every other.
PERIOD_FLOORS_STREAM: Final[int] = 9_201
INJECTIONS: Final[tuple[Injection, Injection]] = ("spread", "push")
#: Each injection's provisional point (``docs/phase3_diagnostics.md`` 2026-11-23, third entry):
#: the spread at 0.708 of the claimed total, the push at 0.493 of Z₀.
PROVISIONAL_POINTS: Final[Mapping[str, float]] = {"spread": 0.708, "push": 0.493}
GRID_POINTS: Final[int] = 7
#: The grid spans half to twice the provisional point: exponents -3..3 of 2^(1/3).
GRID_STEP: Final[float] = 2.0 ** (1.0 / 3.0)
EXTENSION: Final[int] = 2
SEARCH_SETS: Final[int] = 200
FINAL_SETS: Final[int] = 400
TARGET: Final[float] = 0.80
ALPHA: Final[float] = 0.05
TILE: Final[int] = pr.TILE_SECONDS
#: The floors each injection gives (amendment 2026-11-30): registered.yaml's keys.
FLOORS_OF: Final[Mapping[str, tuple[str, ...]]] = {
    "spread": ("period_keep", "period_test_c_auc", "period_phase5"),
    "push": ("period_flip",),
}
#: The record field each floor is the median of.
FLOOR_FIELD: Final[Mapping[str, str]] = {
    "period_keep": "statistic_keep",
    "period_flip": "statistic_flip",
    "period_test_c_auc": "test_c_auc",
    "period_phase5": "phase5_statistic",
}
_TRIAL_STD: Final[float] = math.sqrt(TRIAL_THEORETICAL_VARIANCE)


# ---------------------------------------------------------------------------
# The calendar's tiles: the geometry before amendment 2026-12-08 (twenty-ninth entry), read now
# by the dated measurements made on it, their pilots and the [G-2] check; the lock-in runs read the
# archive's events (below)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class EventTiles:
    """One event's tiles as §5.3 cuts them, and which of each tile's seconds are registered."""

    event_id: int
    #: S_e: the event's registered seconds over all its windows.
    registered_seconds: int
    starts: tuple[datetime, ...]
    #: ``(tiles, 900)``: whether each second of each tile lies in a registered window.
    registered: npt.NDArray[np.bool_]


#: Why an event leaves the period rule before any archive is read: production's reasons
#: (:data:`gcpsig.supervised.phase3.period.LeftReason`). Fewer than five admissible weeks
#: (:func:`admitted_calendar`); every position in the set holding a tile an earlier kept position
#: reads (amendment 2026-12-09, seventh entry, :func:`read_once_positions`); no position whose every
#: tile lies in the set. Production's other cause of the third, §4.2's bar or the sub-path failing
#: every position, needs the archive, and a synthetic tile always passes.
FEWER_THAN_FIVE_WEEKS: Final[str] = "fewer_than_five_weeks"
TILES_READ_ONCE: Final[str] = "tiles_read_once"
NO_KEPT_POSITION: Final[str] = "no_kept_position"


class _EveryDay:
    """Every day held: the synthetic sets' archive has no gap."""

    def __contains__(self, day: object) -> bool:
        return isinstance(day, date)


def _schedule(windows: Sequence[EventWindow]) -> tuple[datetime, ...]:
    """Return an event's tiles by production's rule; a calendar window's end is exclusive."""
    one = timedelta(seconds=1)
    ordered = sorted(windows, key=lambda w: (w.start, w.end))
    return tuple(pr.schedule_tile_starts([(w.start, w.end - one) for w in ordered]))


def _by_event(calendar: Sequence[EventWindow]) -> dict[int, list[EventWindow]]:
    if not calendar:
        raise ValueError("the calendar holds no event")
    by_event: dict[int, list[EventWindow]] = {}
    for window in calendar:
        by_event.setdefault(window.event_id, []).append(window)
    return dict(sorted(by_event.items()))


def _shadow_weeks(
    calendar: Sequence[EventWindow], rejected: Sequence[EventWindow]
) -> dict[int, tuple[int, ...] | None]:
    """Return each event's five shadow weeks, ``None`` where it has fewer, in event order."""
    occupancy = Occupancy(
        (round(w.start.timestamp()), round(w.end.timestamp())) for w in (*calendar, *rejected)
    )
    return {
        event_id: pr.shadow_weeks(_schedule(windows), occupancy=occupancy, held_days=_EveryDay())
        for event_id, windows in _by_event(calendar).items()
    }


def admitted_calendar(
    calendar: Sequence[EventWindow], *, rejected: Sequence[EventWindow]
) -> tuple[list[EventWindow], dict[int, str]]:
    """Return the calendar's windows of the events with five shadow weeks, and those it leaves.

    Production's first step (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`): an
    event leaves when :func:`gcpsig.supervised.period_rule.shadow_weeks` finds fewer than five
    weeks at which every tile of its moved schedule lies in the main set and off registered time.
    Registered time is every window of the calendar's events and of the events its calendar step
    rejected (``rejected``), as the registry's occupancy reads it. Every day is held: the sets are
    synthetic and have no gap, so the rule is read on the calendar alone. On the archive a missing
    day can only remove weeks; on the registered calendar it removes no event the calendar alone
    keeps (``docs/phase3_diagnostics.md`` 2026-11-25, second entry: 464 of 465 with the archive's
    28 missing days counted, #223 the one left, by its own windows).

    This is the first step only: the tiles the rule reads are :func:`read_once_tiles`', which reads
    each tile once after it (amendment 2026-12-09, seventh entry).

    Raises
    ------
    ValueError
        If the calendar is empty.
    """
    weeks = _shadow_weeks(calendar, rejected)
    left = {event_id: FEWER_THAN_FIVE_WEEKS for event_id, w in weeks.items() if w is None}
    return [w for w in calendar if w.event_id not in left], left


def event_tiles(calendar: Sequence[EventWindow]) -> tuple[EventTiles, ...]:
    """Return every event's tiles, every position of its schedule, in event order.

    A calendar window's end is exclusive; the registry's is inclusive, as
    :func:`gcpsig.supervised.period_rule.schedule_tile_starts` reads it. Every position: the tiles
    the rule reads are :func:`read_once_tiles`'.

    Raises
    ------
    ValueError
        If the calendar is empty.
    """
    return tuple(
        _tiles_of(event_id, given, _schedule(given))
        for event_id, given in _by_event(calendar).items()
    )


def _tiles_of(
    event_id: int, windows: Sequence[EventWindow], starts: Sequence[datetime]
) -> EventTiles:
    """Return an event's tiles at ``starts``, each second marked where a window registers it."""
    ordered = sorted(windows, key=lambda w: (w.start, w.end))
    registered = np.zeros((len(starts), TILE), dtype=np.bool_)
    for t, start in enumerate(starts):
        for w in ordered:
            lo = max(0, round((w.start - start).total_seconds()))
            hi = min(TILE, round((w.end - start).total_seconds()))
            if lo < hi:
                registered[t, lo:hi] = True
    seconds = sum(round((w.end - w.start).total_seconds()) for w in ordered)
    return EventTiles(event_id, seconds, tuple(starts), registered)


def read_once_positions(
    calendar: Sequence[EventWindow], *, rejected: Sequence[EventWindow]
) -> tuple[dict[int, npt.NDArray[np.bool_]], dict[int, str]]:
    """Return each event's positions the period rule keeps on the calendar, and those it leaves.

    Production's geometry (:func:`gcpsig.supervised.phase3.period.prepare_period_blocks`): the
    events with five shadow weeks (:func:`admitted_calendar`), then amendment 2026-12-09 (seventh
    entry)'s pass on their schedules alone, the main set's span
    (:func:`gcpsig.supervised.period_rule. positions_in_span`), registry order and time order, each
    tile read once (:func:`gcpsig.supervised.period_rule.read_once`). A synthetic tile passes §4.2's
    bar and the sub-path, so the positions the pass keeps are the positions read. An event left with
    no position leaves with production's reason.

    Returns
    -------
    tuple
        Each event the rule reads, in event order, with its kept positions over its whole schedule
        (:func:`event_tiles`); and each event it leaves, with the reason.

    Raises
    ------
    ValueError
        If the calendar is empty.
    """
    weeks = _shadow_weeks(calendar, rejected)
    left: dict[int, str] = {e: FEWER_THAN_FIVE_WEEKS for e, w in weeks.items() if w is None}
    by_event = _by_event(calendar)
    ids: list[int] = []
    schedules: list[list[tuple[datetime, ...]]] = []
    for event_id, w in weeks.items():
        if w is None:
            continue
        starts = _schedule(by_event[event_id])
        ids.append(event_id)
        schedules.append([starts, *(pr.moved(starts, k) for k in w)])
    first_day, last_day = MAIN_SET
    spans = [pr.positions_in_span(s, first_day, last_day) for s in schedules]
    once = pr.read_once(ids, schedules, spans)
    kept: dict[int, npt.NDArray[np.bool_]] = {}
    for event_id, span, mask in zip(ids, spans, once.kept, strict=True):
        if mask.any():
            kept[event_id] = mask
        else:
            left[event_id] = TILES_READ_ONCE if span.any() else NO_KEPT_POSITION
    return kept, dict(sorted(left.items()))


def kept_tiles(tiles: EventTiles, kept: npt.NDArray[np.bool_]) -> EventTiles:
    """Return an event's tiles at its kept positions; S_e, its registered seconds, is unchanged.

    S_e is the event's: an injection spreads the claimed per-event total over every registered
    second (:func:`injection_profile`), and the rule reads the part of it its kept tiles hold.

    Raises
    ------
    ValueError
        If ``kept`` is not a mask over the event's positions.
    """
    mask = np.asarray(kept)
    if mask.dtype != np.bool_ or mask.shape != (len(tiles.starts),):
        raise ValueError(f"event {tiles.event_id}: a mask over its {len(tiles.starts)} positions")
    return EventTiles(
        tiles.event_id,
        tiles.registered_seconds,
        tuple(t for t, k in zip(tiles.starts, mask, strict=True) if k),
        tiles.registered[mask],
    )


def read_once_tiles(
    calendar: Sequence[EventWindow], *, rejected: Sequence[EventWindow]
) -> tuple[tuple[EventTiles, ...], dict[int, str]]:
    """Return the tiles the period rule reads on the calendar, in event order, and who it leaves.

    The geometry §9.2's period floors, §6.8.6's period arm and §6.8.7's period reading were sized
    on before amendment 2026-12-08 (twenty-ninth entry) moved them to the archive's events
    (:func:`registry_read_once_tiles`), and the dated measurements made on it still read
    (amendment 2026-12-09, seventh entry; draft [D-7], point 7): :func:`read_once_positions`'
    kept positions of :func:`event_tiles`. The tiles left are each read once; two may still partly
    overlap, and each is drawn on its own (a departure, stated in ``docs/phase3_diagnostics.md``
    2026-12-09, third entry).

    Raises
    ------
    ValueError
        If the calendar is empty.
    """
    kept, left = read_once_positions(calendar, rejected=rejected)
    reads = [w for w in calendar if w.event_id in kept]
    tiles = tuple(kept_tiles(t, kept[t.event_id]) for t in event_tiles(reads)) if reads else ()
    return tiles, left


# ---------------------------------------------------------------------------
# The archive's events: amendment 2026-12-08, twenty-ninth entry
# ---------------------------------------------------------------------------


def load_pinned_registry(path: Path) -> tuple[EventRegistry, str]:
    """Read the pinned registry snapshot and return it with its sha256, refusing any other file.

    The events the period rule reads are "every event of the 2026-09-26 snapshot that §4.3 places
    in the main set" (amendment 2026-12-08, twenty-ninth entry), so the file is held to the
    snapshot's pin (:data:`gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`), and read with
    the override table at the run's commit (:func:`gcpsig.acquisition.registry.
    load_event_registry`), as Phase 3's driver reads it.

    Raises
    ------
    ValueError
        If the file's sha256 is not the pinned snapshot's.
    """
    sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    if sha != REGISTRY_SNAPSHOT_SHA256:
        raise ValueError(f"registry sha256 {sha} is not the pinned {REGISTRY_SNAPSHOT_SHA256}")
    return load_event_registry(path), sha


def registry_geometry(registry: EventRegistry) -> ScheduleGeometry:
    """Return the archive's period geometry on the main set, read on the schedules, every day held.

    Amendment 2026-12-08 (twenty-ninth entry): the floors, §6.8.6's period arm and §6.8.7's period
    reading read "the main-set events the archive's period rule reads ... through the rule's tiles
    and shadows as §5.3 builds them", and the count it states is "on the pinned registry, every day
    taken as held". So this is the archive's own code with every day held: the event plan's
    main-set windows at the headline T (:func:`gcpsig.supervised.phase3.period.
    headline_period_event_ids`, which reads a window two events register identically once), then
    :func:`gcpsig.supervised.phase3.period.schedule_geometry` over the main set's span. A
    synthetic tile passes §4.2's bar and the sub-path, so the positions it keeps are the positions
    the sets read; on the archive a day not held can only remove a week.
    """
    first_day, last_day = MAIN_SET
    return schedule_geometry(
        registry,
        headline_period_event_ids(registry, sample_set="main"),
        held_days=_EveryDay(),
        first_day=first_day,
        last_day=last_day,
        sample_set="main",
    )


def registry_windows(
    registry: EventRegistry, event_ids: Sequence[int]
) -> dict[int, list[EventWindow]]:
    """Return each event's registered windows, end exclusive, in the order of ``event_ids``.

    The registry's own adapter (:func:`gcpsig.anomaly.enrichment.from_event_registry`, every
    event whatever its Include column says, as §4.3's main set reads them).

    Raises
    ------
    KeyError
        If an event has no window in ``registry``.
    """
    by_event: dict[int, list[EventWindow]] = {}
    for window in from_event_registry(registry, include_excluded=True):
        by_event.setdefault(window.event_id, []).append(window)
    return {event_id: by_event[event_id] for event_id in event_ids}


def registry_read_once_positions(
    geometry: ScheduleGeometry,
) -> tuple[dict[int, npt.NDArray[np.bool_]], dict[int, str]]:
    """Return each event's positions the period rule keeps, and those it leaves, from ``geometry``.

    :func:`read_once_positions` on the archive's geometry (:func:`registry_geometry`): each block
    the read-once pass keeps a position of, in registry order, with its kept positions over its
    whole schedule; and each event the rule leaves, with production's reason, a block with no
    position in the span as ``"no_kept_position"`` (production's data rules leave it so).
    """
    kept = {b.event_id: b.read for b in geometry.blocks if b.read.any()}
    left = {int(k): str(v) for k, v in geometry.left.items()}
    left.update({b.event_id: NO_KEPT_POSITION for b in geometry.blocks if not b.read.any()})
    return kept, dict(sorted(left.items()))


def registry_event_tiles(
    registry: EventRegistry, geometry: ScheduleGeometry
) -> tuple[EventTiles, ...]:
    """Return the tiles of every block of ``geometry``, every position, in registry order.

    Each block's tiles are the archive's own schedule (:attr:`gcpsig.supervised.phase3.period.
    ScheduledBlock.schedules`' first), marked where the event's registered windows hold each second
    (:func:`registry_windows`).
    """
    windows = registry_windows(registry, [b.event_id for b in geometry.blocks])
    return tuple(
        _tiles_of(b.event_id, windows[b.event_id], b.schedules[0]) for b in geometry.blocks
    )


def registry_read_once_tiles(
    registry: EventRegistry,
) -> tuple[tuple[EventTiles, ...], dict[int, str]]:
    """Return the tiles the period rule reads on the main set, in registry order, and who it leaves.

    The geometry §9.2's period floors, §6.8.6's period arm and §6.8.7's period reading are drawn
    on (amendment 2026-12-08, twenty-ninth entry): :func:`registry_geometry`'s kept positions
    (:func:`registry_read_once_positions`) of its blocks' tiles (:func:`registry_event_tiles`).
    On the pinned registry snapshot, 414 events and 17,958 tiles, #223 and 52 others left. The
    tiles left are each read once; two may still partly overlap, and each is drawn on its own (a
    departure, stated in ``docs/phase3_diagnostics.md`` 2026-12-09, third entry).
    """
    geometry = registry_geometry(registry)
    kept, left = registry_read_once_positions(geometry)
    tiles = tuple(
        kept_tiles(t, kept[t.event_id])
        for t in registry_event_tiles(registry, geometry)
        if t.event_id in kept
    )
    return tiles, left


# ---------------------------------------------------------------------------
# The grid
# ---------------------------------------------------------------------------


def multiple_at(injection: str, exponent: int) -> float:
    """Return the multiple ``exponent`` grid steps from the injection's provisional point."""
    return float(PROVISIONAL_POINTS[injection] * GRID_STEP**exponent)


def grid_exponents() -> tuple[int, ...]:
    """Return the search grid's exponents: half to twice the provisional point."""
    half = GRID_POINTS // 2
    return tuple(range(-half, half + 1))


def extension_exponents(searched: Sequence[int], side: Literal["up", "down"]) -> tuple[int, ...]:
    """Return the :data:`EXTENSION` exponents beyond the searched grid on ``side``."""
    if side == "up":
        top = max(searched)
        return tuple(range(top + 1, top + 1 + EXTENSION))
    low = min(searched)
    return tuple(range(low - EXTENSION, low))


# ---------------------------------------------------------------------------
# Draws
# ---------------------------------------------------------------------------


def injection_profile(injection: str, multiple: float, tiles: EventTiles, n_eggs: int) -> F64:
    """Return the ``(tiles, 900)`` per-second ρ (spread) or mean shift in SD (push) of an event.

    Raises
    ------
    ValueError
        If the injection is not one of :data:`INJECTIONS`, or the multiple is negative.
    """
    if injection not in INJECTIONS:
        raise ValueError(f"unknown injection {injection!r}")
    if not (np.isfinite(multiple) and multiple >= 0.0):
        raise ValueError(f"a multiple is finite and non-negative; got {multiple}")
    s_e = float(tiles.registered_seconds)
    level = (
        multiple * rho_window_equivalent(n_eggs, s_e)
        if injection == "spread"
        else multiple * GCP_ANCHOR_Z0 / math.sqrt(n_eggs * s_e)
    )
    return np.where(tiles.registered, level, 0.0).astype(np.float64)


def draw_seconds(injection: str, profile: F64, n_eggs: int, seed: np.random.SeedSequence) -> F32:
    """Draw ``(seconds, eggs)`` trial sums at a per-second ρ (spread) or shift (push).

    Generator (ii)'s construction (a common Gaussian factor a second) or generator (i)'s (a
    binomial at 0.5 + shift · √50 / 200), with the parameter a function of the second.
    """
    flat = np.asarray(profile, dtype=np.float64).reshape(-1)
    rng = np.random.default_rng(seed)
    if injection == "spread":
        common = rng.standard_normal((flat.size, 1))
        idiosyncratic = rng.standard_normal((flat.size, n_eggs))
        z = np.sqrt(flat)[:, None] * common + np.sqrt(1.0 - flat)[:, None] * idiosyncratic
        return np.asarray((TRIAL_THEORETICAL_MEAN + _TRIAL_STD * z).astype(np.float32))
    rate = 0.5 + flat * _TRIAL_STD / TRIAL_SIZE
    sums = rng.binomial(TRIAL_SIZE, np.repeat(rate[:, None], n_eggs, axis=1))
    return np.asarray(sums, dtype=np.float32)


def _tile_windows(trials: F32) -> list[Any]:
    """Return a schedule's tiles as all-valid windows; ``trials`` is ``(tiles, 900, eggs)``."""
    return _windows_from_trial_sums(np.ascontiguousarray(trials.transpose(1, 0, 2)))


def tile_features(
    trials: F32, *, depth: int, tau: int, feature_form: str = FEATURE_FORM_IISIGNATURE
) -> F64:
    """Return a schedule's ``(tiles, D)`` §5.1 features, by production's feature map.

    ``trials`` is ``(tiles, 900, eggs)``. The features :func:`tile_readings` returns beside the
    triples, and the one path to them: §6.8.6's and §6.8.7's period arms read the features alone
    (``genuineness_validation_period.event_block_sums``, ``period_reading.event_block``), and
    until 2026-12-10 computed every tile's registered triple to discard it
    (``docs/optimization_ledger.md`` row 29).

    ``feature_form`` is the form the feature is computed in
    (:func:`gcpsig.paths.polynomial_feature.stack_features`; amendment 2026-12-10, sixth entry).
    The tiles' trials are drawn in memory, so the lock-in's runs pass the polynomial form; the
    default, iisignature, is the map every caller read before the amendment.
    """
    windows = _tile_windows(trials)
    return np.asarray(
        stack_features(windows, tau=tau, depth=depth, form=feature_form), dtype=np.float64
    )


def tile_readings(
    trials: F32, *, depth: int, tau: int, feature_form: str = FEATURE_FORM_IISIGNATURE
) -> tuple[F64, F64]:
    """Return a schedule's ``(tiles, D)`` §5.1 features and ``(tiles, 3)`` registered triples.

    ``trials`` is ``(tiles, 900, eggs)``. The features are :func:`tile_features`', in
    ``feature_form``.
    """
    features = tile_features(trials, depth=depth, tau=tau, feature_form=feature_form)
    triples = np.stack([registered_triple(w) for w in _tile_windows(trials)])
    return features, triples


# ---------------------------------------------------------------------------
# One set
# ---------------------------------------------------------------------------


def set_seed(stage: int, injection: str, key: int, replicate: int) -> np.random.SeedSequence:
    """Return one set's seed: the run's stream, its stage, injection, grid key and replicate."""
    return np.random.SeedSequence(
        RNG_SEED,
        spawn_key=(PERIOD_FLOORS_STREAM, stage, INJECTIONS.index(injection), key, replicate),
    )


def run_set(
    events: Sequence[EventTiles],
    injection: str,
    multiple: float,
    *,
    c_phi: float,
    n_eggs: int,
    seed: np.random.SeedSequence,
    n_permutations: int = B_PREREG,
    exploratory_reason: str | None = None,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> dict[str, Any]:
    """Draw one set and read it through production's period readings.

    Returns the record the composition reads: the pair's p and its carrying half, each half's
    statistic, Test C's period AUC and Phase 5's period block statistic, and the form the tiles'
    §5.1 feature was computed in with the map's digest (``feature_form``, ``feature_digest``;
    amendment 2026-12-10, sixth entry). The form moves no draw.
    """
    require_feature_form(feature_form)
    draws, readings = seed.spawn(2)
    per_event = draws.spawn(len(events))
    features: list[F64] = []
    triples: list[F64] = []
    for tiles, event_seed in zip(events, per_event, strict=True):
        schedule_seeds = event_seed.spawn(1 + pr.N_SHADOWS)
        f_rows, t_rows = [], []
        for j, schedule_seed in enumerate(schedule_seeds):
            profile = (
                injection_profile(injection, multiple, tiles, n_eggs)
                if j == 0
                else np.zeros(tiles.registered.shape, dtype=np.float64)
            )
            trials = draw_seconds(injection, profile, n_eggs, schedule_seed).reshape(
                profile.shape[0], TILE, n_eggs
            )
            f, t = tile_readings(
                trials, depth=PERIOD_DEPTH, tau=SUBPATH_TAU_HEADLINE, feature_form=feature_form
            )
            f_rows.append(f)
            t_rows.append(t)
        features.append(np.stack(f_rows))
        triples.append(np.stack(t_rows))
    raw = pr.block_sums(features, pr.feature_groups(PERIOD_DEPTH))
    seeds = [int(s.generate_state(1)[0]) for s in readings.spawn(3)]
    period = pr.run_period_test(
        raw.at_c(c_phi, depth=PERIOD_DEPTH),
        depth=PERIOD_DEPTH,
        n_permutations=n_permutations,
        seed=seeds[0],
        exploratory_reason=exploratory_reason,
    )
    blocks = PeriodBlocks(
        event_ids=tuple(t.event_id for t in events),
        weeks=tuple(tuple(range(1, 1 + pr.N_SHADOWS)) for _ in events),
        tile_starts=tuple(t.starts for t in events),
        kept=tuple(np.ones(len(t.starts), dtype=np.bool_) for t in events),
        sums=raw,
    )
    contrast = period_test_c_contrast(blocks)
    events_c, baselines_c = contrast.at_depth(PERIOD_DEPTH)
    test_c = run_test_c_on_features(
        events_c, baselines_c, depth=PERIOD_DEPTH, seed=seeds[1], groups=groups_for_test_c(contrast)
    )
    phase5 = period_phase5_test(
        triples,
        n_permutations=n_permutations,
        seed=seeds[2],
        exploratory_reason=exploratory_reason,
    )
    return {
        "injection": injection,
        "multiple": float(multiple),
        "p_pair": float(period.p_pair),
        "p_keep": float(period.p_keep),
        "p_flip": float(period.p_flip),
        "carrying_half": period.carrying_half,
        "statistic_keep": float(period.statistic_keep),
        "statistic_flip": float(period.statistic_flip),
        "test_c_auc": float(test_c.full_signature_auc),
        "phase5_statistic": float(phase5.statistic),
        **feature_form_echo(feature_form, tau=SUBPATH_TAU_HEADLINE),
    }


# ---------------------------------------------------------------------------
# The composition
# ---------------------------------------------------------------------------


def rejections(records: Sequence[Mapping[str, Any]]) -> int:
    """Return how many sets the pair rejects at 0.05."""
    return sum(float(r["p_pair"]) < ALPHA for r in records)


@dataclass(frozen=True)
class Crossing:
    """One injection's curve and where it reaches 0.80."""

    #: ``(multiple, rejections, sets)`` in ascending multiple.
    curve: tuple[tuple[float, int, int], ...]
    #: The interpolated point, or ``None`` where the curve stays below 0.80.
    point: float | None
    #: Where no crossing lies inside the curve: ``"up"`` if it stays below, ``"down"`` if its
    #: first point already reaches 0.80; ``None`` where it crosses inside.
    short: Literal["up", "down"] | None


def read_crossing(curve: Sequence[tuple[float, int, int]]) -> Crossing:
    """Return the first upward crossing of 0.80 on a curve, linear in log₁₀ of the multiple.

    Raises
    ------
    ValueError
        If the curve is empty, its multiples are not strictly ascending, or a point has no set.
    """
    points = tuple(sorted((float(m), int(k), int(n)) for m, k, n in curve))
    if not points:
        raise ValueError("an empty curve")
    if any(b[0] <= a[0] for a, b in pairwise(points)):
        raise ValueError("a curve's multiples are distinct")
    if any(n < 1 for _, _, n in points):
        raise ValueError("a curve point holds no set")
    point, at_floor = interpolate_crossing(
        [m for m, _, _ in points], [k / n for _, k, n in points], target=TARGET
    )
    if point is None:
        return Crossing(points, None, "up")
    if at_floor:
        return Crossing(points, None, "down")
    return Crossing(points, point, None)


@dataclass(frozen=True)
class FinalCheck:
    """A final run at one point: the pair's rate, its interval, and each floor's median."""

    multiple: float
    rejections: int
    sets: int
    wilson: tuple[float, float]
    medians: dict[str, float]
    relative_se: dict[str, float]
    passed: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)


def final_check(
    injection: str, multiple: float, records: Sequence[Mapping[str, Any]]
) -> FinalCheck:
    """Read a final run: the pair's rate against 0.80 and the medians against §6.8's rule.

    Raises
    ------
    ValueError
        If ``records`` hold fewer than :data:`FINAL_SETS` sets, or a set of another injection or
        multiple.
    """
    if len(records) < FINAL_SETS:
        raise ValueError(f"a final run holds {FINAL_SETS} sets; got {len(records)}")
    if any(r["injection"] != injection or float(r["multiple"]) != multiple for r in records):
        raise ValueError("a final run's sets are of its own injection and multiple")
    k, n = rejections(records), len(records)
    lo, hi = wilson_ci(k, n)
    medians, rse, reasons = {}, {}, []
    if not lo <= TARGET <= hi:
        reasons.append(
            f"0.80 lies outside the pair rate's 95% Wilson interval [{lo:.3f}, {hi:.3f}]"
        )
    for floor in FLOORS_OF[injection]:
        values = [float(r[FLOOR_FIELD[floor]]) for r in records]
        median = float(statistics.median(values))
        q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
        relative = median_relative_se(median, q1, q3, n)
        medians[floor], rse[floor] = median, relative
        if not relative <= MEDIAN_RELATIVE_SE:
            reasons.append(f"{floor}'s median has a relative standard error of {relative:.1%}")
    return FinalCheck(multiple, k, n, (lo, hi), medians, rse, not reasons, tuple(reasons))


@dataclass(frozen=True)
class InjectionResult:
    """One injection's search, its final runs, and the floors it gives."""

    injection: str
    curve: tuple[tuple[float, int, int], ...]
    finals: tuple[FinalCheck, ...]
    extended: bool
    refined: bool
    passed: bool
    floors: dict[str, float]
    failure: str | None = None


@dataclass(frozen=True)
class PeriodFloorsResult:
    """The lock-in verdict's result: both injections, the four floors, and what they ran at."""

    c_phi: float
    n_eggs: int
    m_events: int
    n_permutations: int
    search_sets: int
    final_sets: int
    calendar_sha256: str
    injections: dict[str, InjectionResult]
    #: registered.yaml's four keys, present only where every injection passed.
    floors: dict[str, float] | None
    passed: bool


def compose_injection(
    injection: str,
    curve: Sequence[tuple[float, int, int]],
    finals: Sequence[tuple[float, Sequence[Mapping[str, Any]]]],
    *,
    extended: bool,
) -> InjectionResult:
    """Read one injection's runs by the refinement rule: one failure allowed, the second fails it.

    ``finals`` are the final runs in the order they ran, each ``(multiple, records)``; the first at
    the first crossing, a second (if any) at the crossing read again with the first final's point
    in the curve.
    """
    crossing = read_crossing(curve)
    if not finals:
        failure = "no crossing in the grid" if crossing.point is None else "no final run"
        return InjectionResult(injection, crossing.curve, (), extended, False, False, {}, failure)
    if len(finals) > 2:
        raise ValueError("at most one refinement: two final runs")
    checks = tuple(final_check(injection, m, recs) for m, recs in finals)
    last = checks[-1]
    refined = len(checks) == 2 or extended
    if last.passed:
        return InjectionResult(
            injection, crossing.curve, checks, extended, refined, True, dict(last.medians)
        )
    failure = "; ".join(last.reasons)
    return InjectionResult(injection, crossing.curve, checks, extended, refined, False, {}, failure)


def refined_curve(
    curve: Sequence[tuple[float, int, int]], first_final: FinalCheck
) -> tuple[tuple[float, int, int], ...]:
    """Return the curve with a failed final run's point in it, for the crossing to be read again."""
    others = [p for p in curve if float(p[0]) != first_final.multiple]
    return tuple(
        sorted([*others, (first_final.multiple, first_final.rejections, first_final.sets)])
    )


# ---------------------------------------------------------------------------
# The schedule of runs, and the verdict
# ---------------------------------------------------------------------------

Stage = Literal["search", "extension", "final"]
#: Each stage's seed code.
STAGE_CODES: Final[Mapping[str, int]] = {"search": 1, "extension": 2, "final": 3}


@dataclass(frozen=True)
class RunSpec:
    """One run to make: a stage of one injection, at one multiple, its sets."""

    stage: Stage
    injection: str
    #: The grid exponent (search, extension) or the attempt, 0 or 1 (final).
    key: int
    multiple: float
    sets: int

    @property
    def name(self) -> str:
        """The run's stem in the records."""
        return f"{self.stage}_{self.injection}_{self.key:+d}"

    def seed(self, replicate: int) -> np.random.SeedSequence:
        """Return one of its sets' seeds."""
        return set_seed(STAGE_CODES[self.stage], self.injection, self.key + 50, replicate)


Runs = Mapping[str, Sequence[Mapping[str, Any]]]


def _curve(injection: str, runs: Runs) -> tuple[tuple[float, int, int], ...]:
    points = []
    for name, records in runs.items():
        stage, inj, _ = name.split("_")
        if inj == injection and stage in ("search", "extension"):
            points.append((float(records[0]["multiple"]), rejections(records), len(records)))
    return tuple(sorted(points))


def _finals(injection: str, runs: Runs) -> list[tuple[float, Sequence[Mapping[str, Any]]]]:
    finals = sorted(
        (int(name.split("_")[2]), records)
        for name, records in runs.items()
        if name.startswith(f"final_{injection}_")
    )
    return [(float(records[0]["multiple"]), records) for _, records in finals]


def _extended(injection: str, runs: Runs) -> bool:
    return any(name.startswith(f"extension_{injection}_") for name in runs)


def injection_next(injection: str, runs: Runs) -> list[RunSpec] | None:
    """Return the runs of one injection now due by the rule, or ``None`` where its reading is final.

    The search first; then, where its curve crosses 0.80, a final run at the crossing; where it
    does not, the extension on the short side. One refinement in all: after the extension the next
    final run decides, and after a failed first final, one more at the crossing read again with
    that final in the curve.
    """
    exponents = grid_exponents()
    searched = [k for k in exponents if f"search_{injection}_{k:+d}" in runs]
    if len(searched) < len(exponents):
        return [
            RunSpec("search", injection, k, multiple_at(injection, k), SEARCH_SETS)
            for k in exponents
            if k not in searched
        ]
    curve = _curve(injection, runs)
    crossing = read_crossing(curve)
    extended = _extended(injection, runs)
    finals = _finals(injection, runs)
    if crossing.short is not None:
        if extended:
            return None
        return [
            RunSpec("extension", injection, k, multiple_at(injection, k), SEARCH_SETS)
            for k in extension_exponents(exponents, crossing.short)
        ]
    assert crossing.point is not None
    if not finals:
        return [RunSpec("final", injection, 0, crossing.point, FINAL_SETS)]
    first = final_check(injection, *finals[0])
    if first.passed or extended or len(finals) == 2:
        return None
    again = read_crossing(refined_curve(curve, first))
    if again.point is None:
        return None
    return [RunSpec("final", injection, 1, again.point, FINAL_SETS)]


def next_runs(runs: Runs) -> list[RunSpec]:
    """Return every run now due, over both injections; ``[]`` where every reading is final."""
    return [spec for inj in INJECTIONS for spec in (injection_next(inj, runs) or [])]


def _injection_result(injection: str, runs: Runs) -> InjectionResult:
    curve = _curve(injection, runs)
    finals = _finals(injection, runs)
    result = compose_injection(injection, curve, finals, extended=_extended(injection, runs))
    if not result.passed and result.failure is None:
        return InjectionResult(
            injection,
            result.curve,
            result.finals,
            result.extended,
            result.refined,
            False,
            {},
            "the refined crossing lies outside the curve",
        )
    return result


#: The echo of a lock-in run at the registered construction; the gate audits a verdict's echo
#: against it (``aggregator.PREREGISTERED_DEFAULTS``). The c, N and events are the run's own and
#: are checked against the event-set verdict and the pinned registry snapshot instead.
REGISTERED_ECHO: Final[dict[str, Any]] = {
    "seed": int(RNG_SEED),
    "stream": PERIOD_FLOORS_STREAM,
    "n_permutations": int(B_PREREG),
    "search_sets": SEARCH_SETS,
    "final_sets": FINAL_SETS,
    "grid_points": GRID_POINTS,
    "extension": EXTENSION,
    "target": TARGET,
    "alpha": ALPHA,
    "depth": int(PERIOD_DEPTH),
    "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
    "provisional_points": dict(PROVISIONAL_POINTS),
    # The form every set's tile features were computed in and the map's digest (amendment
    # 2026-12-10, sixth entry), as the sets' records state them: a verdict without them, or at
    # another digest, is refused by the gate's config audit.
    **feature_form_echo(DEFAULT_FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
}


@dataclass(frozen=True)
class PeriodFloorsVerdict:
    """The lock-in verdict's result: its echo, every run's records, and what they give."""

    config_echo: dict[str, Any]
    #: Every run, by :attr:`RunSpec.name`, its sets' records in replicate order.
    runs: dict[str, list[dict[str, Any]]]
    injections: dict[str, InjectionResult]
    #: registered.yaml's four floors, where both injections passed; ``None`` otherwise.
    floors: dict[str, float] | None
    passed: bool


def compose_period_floors(
    runs: Runs,
    *,
    c_phi: float,
    n_eggs: int,
    m_events: int,
    registry_sha256: str,
    left: Mapping[int, str],
) -> PeriodFloorsVerdict:
    """Compose the verdict from every run's records, refusing while a run is still due.

    ``m_events`` is the events the sets read, ``registry_sha256`` the registry snapshot they were
    read from, and ``left`` the events the period rule leaves to the central rule, with why
    (:func:`registry_read_once_tiles`, amendment 2026-12-08, twenty-ninth entry); all are echoed.
    The echo said ``calendar_sha256`` until that entry was built, when the sets read Phase 4's
    calendar.

    Raises
    ------
    ValueError
        If a run is still due by the rule (:func:`next_runs`), or a run is one the rule did not
        schedule.
    """
    due = next_runs(runs)
    if due:
        raise ValueError(f"runs still due: {[s.name for s in due]}")
    unscheduled = sorted(set(runs) - set(_scheduled(runs)))
    if unscheduled:
        raise ValueError(f"runs the rule did not schedule: {unscheduled}")
    injections: dict[str, InjectionResult] = {
        inj: _injection_result(inj, runs) for inj in INJECTIONS
    }
    passed = all(r.passed for r in injections.values())
    floors = (
        {k: v for inj in INJECTIONS for k, v in injections[inj].floors.items()} if passed else None
    )
    echo = {
        **REGISTERED_ECHO,
        **records_feature_form(runs),
        "c_phi": float(c_phi),
        "n_eggs": int(n_eggs),
        "m_events": int(m_events),
        "registry_sha256": registry_sha256,
        "left": {str(event_id): str(why) for event_id, why in sorted(left.items())},
    }
    return PeriodFloorsVerdict(
        config_echo=echo,
        runs={name: [dict(r) for r in records] for name, records in sorted(runs.items())},
        injections=injections,
        floors=floors,
        passed=passed,
    )


def records_feature_form(runs: Runs) -> dict[str, Any]:
    """Return the ``feature_form`` and ``feature_digest`` every set of ``runs`` states.

    A set recorded before amendment 2026-12-10 (sixth entry) states neither, and reads as ``None``;
    the gate's config audit then refuses the verdict.

    Raises
    ------
    ValueError
        If the sets state more than one form or digest: one verdict is read in one form.
    """
    stated = {
        (r.get("feature_form"), r.get("feature_digest"))
        for records in runs.values()
        for r in records
    }
    if len(stated) > 1:
        raise ValueError(f"the sets state more than one feature form: {sorted(map(str, stated))}")
    form, digest = next(iter(stated), (None, None))
    return {"feature_form": form, "feature_digest": digest}


def _scheduled(runs: Runs) -> list[str]:
    """Return the runs the rule would have made, replayed stage by stage from the records."""
    made: dict[str, Sequence[Mapping[str, Any]]] = {}
    order: list[str] = []
    while True:
        due = next_runs(made)
        if not due:
            return order
        for spec in due:
            if spec.name not in runs:
                return [*order, spec.name]
            made[spec.name] = runs[spec.name]
            order.append(spec.name)


def period_floors_verdict_failures(
    envelope: Mapping[str, Any], *, c_phi: float | None, n_eggs: int | None
) -> list[str]:
    """Return every way ``envelope`` is not a verdict :func:`compose_period_floors` wrote.

    Its control id is :data:`CONTROL_ID`. Its runs are exactly those the rule schedules, replayed
    from their own records; each run holds the sets its stage names, each set of that run's
    injection and multiple with every field the readings give. The injections, floors and
    ``passed`` are what the records compose to. Its c and N are the event-set verdict's (``c_phi``,
    ``n_eggs``; ``None`` where that verdict is absent, which the gate refuses elsewhere). Empty if
    none. The echo's agreement with the registered construction is the gate's config audit.
    """
    if envelope.get("control_id") != CONTROL_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    echo, runs = result.get("config_echo"), result.get("runs")
    if not isinstance(echo, Mapping) or not isinstance(runs, Mapping):
        return ["its result lacks the echo or the runs"]
    failures: list[str] = []
    if c_phi is not None and echo.get("c_phi") != c_phi:
        failures.append(f"it ran at c = {echo.get('c_phi')}, not the selected c = {c_phi}")
    if n_eggs is not None and echo.get("n_eggs") != n_eggs:
        failures.append(f"it ran at N = {echo.get('n_eggs')}, not N_cal = {n_eggs}")
    fields = ("injection", "multiple", "p_pair", *FLOOR_FIELD.values())
    for name, records in runs.items():
        stage = name.split("_")[0]
        want = FINAL_SETS if stage == "final" else SEARCH_SETS
        if not isinstance(records, list) or len(records) != want:
            failures.append(
                f"{name}: it holds {len(records) if isinstance(records, list) else 0} sets, not {want}"
            )
            continue
        if any(not isinstance(r, Mapping) or any(f not in r for f in fields) for r in records):
            failures.append(f"{name}: a set lacks a reading")
            continue
        if len({(r["injection"], float(r["multiple"])) for r in records}) != 1:
            failures.append(f"{name}: its sets are of more than one injection or multiple")
        if [r.get("replicate") for r in records] != list(range(want)):
            failures.append(f"{name}: its sets are not replicates 0 to {want - 1} in order")
    if failures:
        return failures
    try:
        scheduled = _scheduled(runs)
        recomposed = compose_period_floors(
            runs,
            c_phi=float(echo["c_phi"]),
            n_eggs=int(echo["n_eggs"]),
            m_events=int(echo["m_events"]),
            registry_sha256=str(echo["registry_sha256"]),
            left={int(k): str(v) for k, v in dict(echo["left"]).items()},
        )
    except (KeyError, ValueError, TypeError) as unreadable:
        return [f"its runs cannot be composed ({unreadable})"]
    # A run the rule did not schedule is refused by the composition above.
    for spec_name in scheduled:
        stage, inj, key = spec_name.split("_")
        records = runs[spec_name]
        if stage in ("search", "extension"):
            if float(records[0]["multiple"]) != multiple_at(inj, int(key)):
                failures.append(f"{spec_name}: its multiple is not the grid's")
    stored = _plain(asdict_result(recomposed))
    for key in ("injections", "floors", "passed"):
        if _plain(result.get(key)) != stored[key]:
            failures.append(f"its {key} are not what its runs compose to")
    # The echo states the form the sets were computed in; the gate's config audit reads the echo,
    # so it must be the sets' own (amendment 2026-12-10, sixth entry).
    for key in ("feature_form", "feature_digest"):
        if echo.get(key) != stored["config_echo"][key]:
            failures.append(f"its echo's {key} is not what its sets state")
    return failures


def asdict_result(verdict: PeriodFloorsVerdict) -> dict[str, Any]:
    """Return the verdict's result as the envelope stores it."""
    return asdict(verdict)


def _plain(value: Any) -> Any:
    """Return ``value`` as JSON reads it back: tuples as lists, floats as floats."""
    return json.loads(json.dumps(value))
