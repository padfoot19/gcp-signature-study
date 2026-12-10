"""§4.5's baseline matcher: for one analysed window, ten non-event windows matched on six criteria.

The third piece of the event-set layer (``docs/preregistration_design_notes.md`` 2026-11-14,
step 5). It reads the archive index (:mod:`gcpsig.eventset.index`), never a window's trials.

**The criteria** (§4.5), each read on the window being contrasted, and on the candidate's own
start (amendment 2026-11-14):
1. time of day within ±1 hour, read circularly, so 23:40 is 50 minutes from 00:30;
2. the same weekday, the candidate's start date's;
3. active eggs within ±2;
4. calendar season within ±45 days. The distance is calendar days from the candidate's start
   date to the nearest date carrying the window's day-of-year number, in the candidate's year or
   the year either side;
5. coverage within ±0.10, compared exactly from each window's integer cell counts, so a difference
   of exactly 0.10 passes whatever the two coverages are (round 12, I5: compared in floating point,
   0.8 against 0.7 failed and 1.0 against 0.9 passed);
6. the share of complete sub-paths within ±0.05, at τ_s = 3 s and at τ_s = 15 s, whichever scale
   the contrast runs (amendment 2026-11-28). A share is the count of a window's complete disjoint
   τ_s-second sub-paths over their number, compared exactly (as fractions), so a difference of one
   sub-path in twenty passes.

A candidate with no complete sub-path at the τ_s being run is passed over (§4.5, §5.1).

**The pool** (amendment 2026-11-14):
- **Its set.** The candidate window lies wholly in the given span: the event's §4.3 set.
- **The grid.** It starts every minute, on the second within the minute at which the matched
  window starts.
- **Non-event time.** It overlaps no interval of the occupancy: every registered window of every
  parsed event, and every baseline already drawn for the contrast. No two baselines of a
  contrast therefore share a second.

**The draw.** Up to :data:`N_BASELINE` baselines, uniformly at random from the candidates the draw
reads (the pool, or under Phase 5's preference its exact-set candidates) and one at a time, each
from the candidates that overlap none drawn before it. They are returned in time order. If the
draw finds fewer than ten, those it finds are used and flagged, and none leaves the window
unmatched (§4.5 as amended 2026-12-09, sixth entry; §10). The pool's size without criterion 5,
and without criterion 6, are returned too: each is the count of candidates meeting every other
criterion.

**Why a window is short** (§4.5 reports the events short of ten because of criteria 5 and 6;
the owner's decision of 2026-12-09, item 20 (a); amendment 2026-12-09, sixth entry). A count of
candidates does not say whether ten baselines could be drawn: the candidates sit a minute apart,
so one day's ±1 h band at T = 900 s holds 121 of them and room for at most nine that do not
overlap. What could be drawn is a set of candidates' *capacity*, the most non-overlapping windows
of the matched length that fit among them (:func:`capacity`; exact for windows of one length, by
taking the earliest-ending candidate each time). It is kept for the pool, for the pool without
criterion 5 and for the pool without criterion 6, and under Phase 5's preference for the
exact-set candidates of each of the three. A short window's cause is read from the capacities of
the candidates the draw read and would read (:class:`MatchedWindow`): short **because of
criterion c** when at most nine fit among the candidates the draw read and ten or more among
those it would read with c alone lifted; short **by the draw's order** when ten fit among the
candidates the draw read and the random order found fewer. The capacities are recorded and
decide nothing: the draw reads its candidates as it did, the same random stream consumed the same
way.

**Phase 5's preference** (§6.7; ``docs/preregistration_design_notes.md`` 2026-06-14, def-4).
Phase 5's baselines prefer an exact active-egg-set match: with ``prefer_exact_active_set``, a
window whose pool holds any candidate whose active eggs are the window's own draws from those
candidates only, short of ten if they are fewer; a window whose pool holds none falls back to the
pool, and the fallback is recorded on the window (:attr:`MatchedWindow.exact_active_set`), so the
share of events on each is auditable. Without it the draw is §4.5's, the same random stream
consumed the same way. §4.5's three causes read the candidates the draw would read, the
preference applied with and without the criterion (amendment 2026-12-09, sixth entry): with
every criterion, the exact-set candidates where any exist and the pool otherwise; with criterion
c lifted, the exact-set candidates meeting every criterion but c where any exist, and the pool
without c otherwise. An event short only because the exact set is thin counts under none of the
three, however much room the pool holds.

**The era-augmented match** (§7.8-D2, mitigation (ii)). When the era check fails in any epoch,
the frozen roster epoch is added to the match before the headline run: with ``epochs``, a
candidate is kept only if it starts in the epoch the window starts in
(:data:`gcpsig.eventset.epochs.WINDOW_EPOCH_RULE`), a seventh criterion read before the others.
Without it the match is §4.5's, the candidates and the random stream unchanged.

References
----------
- ``docs/pre_registration.md`` §4.5, §5.1, §7.8-D2 (ii), Appendix A (N_baseline = 10).
- ``docs/amendments.md`` 2026-11-14 and 2026-11-28 (criterion 6); registry entries
  ``s1-baseline-matching``, ``s1-sixth-criterion-share`` and ``s1-phase5-exact-active-set-baseline``.
- The owner's decision of 2026-12-09 on item 20 (a) (``.review-wip/drafting/owner_questions.md``,
  question 20): a short window's cause read from the capacities; ``docs/amendments.md``
  2026-12-09 (sixth entry): in Phase 5 each count reads the candidates the draw would read, the
  preference applied with and without the criterion. The code followed the ±2 pool's capacities
  there until the delta round's PB-K1, which the owner decided on 2026-12-11 for the text, with
  no protocol edit.
- Kleinberg, J. & Tardos, É. (2006). *Algorithm Design*, §4.1 (interval scheduling): taking the
  compatible interval that ends earliest each time leaves a largest set of pairwise disjoint
  intervals (:func:`capacity`).
- ``docs/phase3_diagnostics.md`` 2026-11-18, the measurement behind criterion 6's tolerance.
- ``docs/phase3_diagnostics.md`` 2026-11-14 and 2026-12-06: the matcher's price at the main set's
  scale, before and after a candidate's read unpacked only its own bytes
  (:meth:`gcpsig.eventset.index.DayCells.valid`; ``docs/optimization_ledger.md`` row 24).
"""

from __future__ import annotations

import bisect
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from fractions import Fraction
from typing import Final

import numpy as np

from gcpsig.acquisition.registry import EventRegistry
from gcpsig.eventset.epochs import RosterEpochs
from gcpsig.eventset.index import DAY_SECONDS, ArchiveIndex, WindowCells
from gcpsig.paths.features import complete_subpaths

#: §4.5's tolerances and count (Appendix A).
TIME_OF_DAY_TOLERANCE_SECONDS: Final[int] = 3600
ACTIVE_EGG_TOLERANCE: Final[int] = 2
SEASON_TOLERANCE_DAYS: Final[int] = 45
#: Criterion 5's tolerance, exact. A coverage is a ratio of integer cell counts
#: (:func:`coverage_fraction`), so the inclusive bound reads the same for every pair exactly 0.10
#: apart. Until 2026-12-09 it was the float ``0.10`` against float coverages, where 0.8 − 0.7 is
#: 0.10000000000000009: 38,388 of 170,106 exact-boundary pairs at T = 900 s failed (round 12, I5).
COVERAGE_TOLERANCE: Final[Fraction] = Fraction(1, 10)
#: Criterion 6 (amendment 2026-11-28): the share of complete sub-paths, within ±0.05, read at
#: each of these scales whatever τ_s the contrast runs. Exact, so one sub-path in twenty passes.
SHARE_TOLERANCE: Final[Fraction] = Fraction(1, 20)
SHARE_SCALES: Final[tuple[int, ...]] = (3, 15)
N_BASELINE: Final[int] = 10
#: The candidate grid (amendment 2026-11-14): one start a minute.
GRID_SECONDS: Final[int] = 60

_EPOCH: Final[datetime] = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _seconds(t: datetime) -> int:
    if t.tzinfo is None:
        raise ValueError(f"{t} is naive; times must be timezone-aware")
    return int((t - _EPOCH).total_seconds())


def _at(seconds: int) -> datetime:
    return _EPOCH + timedelta(seconds=seconds)


def _day_of_year_date(year: int, day_of_year: int) -> date:
    return date(year, 1, 1) + timedelta(days=day_of_year - 1)


def season_distance(candidate: date, day_of_year: int) -> int:
    """Calendar days from ``candidate`` to the nearest date carrying ``day_of_year``.

    That is the date numbered ``day_of_year`` in the candidate's year, the year before or the year
    after (amendment 2026-11-14). Day 366 of a non-leap year falls on the next year's 1 January.
    """
    return min(
        abs((candidate - _day_of_year_date(year, day_of_year)).days)
        for year in (candidate.year - 1, candidate.year, candidate.year + 1)
    )


class Occupancy:
    """Half-open second intervals no baseline may overlap: registered windows, and drawn baselines."""

    def __init__(self, intervals: Iterable[tuple[int, int]] = ()) -> None:
        self._starts: list[int] = []
        self._stops: list[int] = []
        for start, stop in sorted(intervals):
            self.add(start, stop)

    def add(self, start: int, stop: int) -> None:
        """Add ``[start, stop)``, merging it with any interval it touches."""
        if stop <= start:
            raise ValueError(f"an interval must be non-empty; got [{start}, {stop})")
        i = bisect.bisect_left(self._stops, start)
        j = bisect.bisect_right(self._starts, stop)
        if i < j:
            start = min(start, self._starts[i])
            stop = max(stop, self._stops[j - 1])
        self._starts[i:j] = [start]
        self._stops[i:j] = [stop]

    def overlaps(self, start: int, stop: int) -> bool:
        """Whether ``[start, stop)`` shares a second with any interval held."""
        i = bisect.bisect_right(self._stops, start)
        return i < len(self._starts) and self._starts[i] < stop


def registered_occupancy(registry: EventRegistry) -> Occupancy:
    """Return every registered window of every parsed event, accepted or rejected.

    Non-event time is its complement (§4.5, amendment 2026-11-14). A registered end is inclusive.
    """
    return Occupancy(
        (_seconds(start), _seconds(end) + 1)
        for event in registry.events
        for start, end in event.windows
    )


def candidate_starts(
    window_start: datetime, duration_seconds: int, first_day: date, last_day: date
) -> list[int]:
    """Every candidate start for a window, by criteria 1, 2 and 4, on the grid, inside the span.

    Returns epoch seconds, ascending. The span is the event's §4.3 set, first and last day
    inclusive; a candidate whose last second falls after ``last_day`` is not in it.
    """
    start = _seconds(window_start)
    second_of_day = start % DAY_SECONDS
    weekday = _at(start).date().weekday()
    day_of_year = _at(start).date().timetuple().tm_yday
    reach = TIME_OF_DAY_TOLERANCE_SECONDS // GRID_SECONDS
    # Times of day on the grid within an hour, circularly, ascending within a day.
    times = sorted(
        {(second_of_day + k * GRID_SECONDS) % DAY_SECONDS for k in range(-reach, reach + 1)}
    )
    lo = _seconds(datetime.combine(first_day, datetime.min.time(), tzinfo=timezone.utc))
    hi = (
        _seconds(datetime.combine(last_day, datetime.min.time(), tzinfo=timezone.utc)) + DAY_SECONDS
    )
    out: list[int] = []
    day = first_day
    while day <= last_day:
        if day.weekday() == weekday and season_distance(day, day_of_year) <= SEASON_TOLERANCE_DAYS:
            base = lo + (day - first_day).days * DAY_SECONDS
            out.extend(base + t for t in times if base + t + duration_seconds <= hi)
        day += timedelta(days=1)
    return out


def _has_complete_subpath(cells: WindowCells, tau: int) -> bool:
    return bool(complete_subpaths(cells.reported, tau=tau).any())


def complete_shares(cells: WindowCells) -> tuple[Fraction, ...]:
    """Return a window's share of complete sub-paths at each of :data:`SHARE_SCALES`, exactly.

    Raises
    ------
    ValueError
        If the window is shorter than a scale, so it has no sub-path there to count.
    """
    out: list[Fraction] = []
    for tau in SHARE_SCALES:
        flags = complete_subpaths(cells.reported, tau=tau)
        if flags.size == 0:
            raise ValueError(f"a window of {cells.reported.size} s has no {tau}-s sub-path")
        out.append(Fraction(int(flags.sum()), int(flags.size)))
    return tuple(out)


def _shares_match(a: tuple[Fraction, ...], b: tuple[Fraction, ...]) -> bool:
    return all(abs(x - y) <= SHARE_TOLERANCE for x, y in zip(a, b, strict=True))


def coverage_fraction(cells: WindowCells) -> Fraction:
    """Return a window's coverage exactly: valid cells over (second, active egg) cells.

    The value :attr:`~gcpsig.eventset.index.WindowCells.coverage` rounds to a float, read as a
    fraction of the integer counts it is computed from; ``0`` with no active egg, as there.
    Criterion 5 compares these (§4.5).
    """
    if not cells.active_egg_ids:
        return Fraction(0)
    return Fraction(cells.valid_cells, cells.duration_seconds * len(cells.active_egg_ids))


def _coverage_matches(a: Fraction, b: Fraction) -> bool:
    return abs(a - b) <= COVERAGE_TOLERANCE


def active_eggs_match(window_eggs: int, candidate_eggs: int) -> bool:
    """Criterion 3: the candidate's active eggs within ±2 of the window's, inclusive (§4.5).

    The one reading of the tolerance :func:`match_window` applies, and §9.4's battery calibration
    applies to its drawn candidates (``scripts/study1_battery_calibration.py``; the owner's
    decision of 2026-12-09 on option 1).
    """
    return abs(candidate_eggs - window_eggs) <= ACTIVE_EGG_TOLERANCE


def capacity(starts: Iterable[int], duration_seconds: int) -> int:
    """Return the most pairwise non-overlapping ``duration_seconds`` windows among ``starts``.

    Windows are half-open, ``[s, s + duration_seconds)``, so two whose starts differ by exactly the
    duration do not overlap, as the draw reads them. Every window has the one length, so the one
    ending earliest starts earliest: taking, in start order, each that overlaps none taken before
    leaves a largest disjoint set (earliest-end greedy, exact for interval scheduling; Kleinberg &
    Tardos 2006, §4.1). The count is what any draw from the candidates could reach at most.

    Raises
    ------
    ValueError
        If ``duration_seconds`` is not positive.
    """
    if duration_seconds <= 0:
        raise ValueError(f"duration_seconds must be positive; got {duration_seconds}")
    count = 0
    free_from: int | None = None
    for start in sorted(starts):
        if free_from is None or start >= free_from:
            count += 1
            free_from = start + duration_seconds
    return count


def _preferred(exact: int | None, pool: int | None) -> int | None:
    """Phase 5's preference on capacities: the exact set's where any candidate is, else the pool's.

    A capacity is at least one exactly where a candidate exists, so ``exact > 0`` reads "any
    exist". ``None`` where the exact-set capacity is unknown.
    """
    if exact is None:
        return None
    return exact if exact > 0 else pool


@dataclass(frozen=True)
class MatchedWindow:
    """One analysed window's baselines, with what the report reads beside them."""

    window_start: datetime
    duration_seconds: int
    tau: int
    #: The drawn baselines' starts, in time order.
    baselines: tuple[datetime, ...]
    #: Candidates meeting every criterion and free of the occupancy when this window was matched.
    pool_size: int
    #: Those meeting every criterion but 5, for §4.5's report of events short of ten because of it.
    pool_size_without_coverage: int
    #: Those meeting every criterion but 6, for the same report of criterion 6 (amendment
    #: 2026-11-28).
    pool_size_without_share: int
    #: Phase 5's exact active-egg-set preference (§6.7): ``None`` where it was not applied,
    #: ``True`` where the baselines were drawn from the candidates whose active eggs are the
    #: window's, ``False`` where the pool held none and the draw fell back to it.
    exact_active_set: bool | None = None
    #: The pool's candidates whose active eggs are the window's; ``None`` where not applied.
    exact_pool_size: int | None = None
    #: The most non-overlapping windows of this length that fit among the pool's candidates
    #: (:func:`capacity`): what any draw from the pool could reach at most. ``None`` only on a
    #: window built by hand; :func:`match_window` always sets the pool's three capacities, and
    #: under Phase 5's preference the exact set's three (the owner's decision of 2026-12-09, item
    #: 20 (a); amendment 2026-12-09, sixth entry).
    pool_capacity: int | None = None
    #: The same among the candidates meeting every criterion but 5.
    pool_capacity_without_coverage: int | None = None
    #: The same among the candidates meeting every criterion but 6.
    pool_capacity_without_share: int | None = None
    #: The same among the exact-set candidates (Phase 5's preference); ``None`` where not applied.
    exact_pool_capacity: int | None = None
    #: The same among the exact-set candidates meeting every criterion but 5: where any exist,
    #: what Phase 5's draw would read with criterion 5 lifted (§4.5, amendment 2026-12-09, sixth
    #: entry). ``None`` where the preference was not applied.
    exact_pool_capacity_without_coverage: int | None = None
    #: The same among the exact-set candidates meeting every criterion but 6; ``None`` where the
    #: preference was not applied.
    exact_pool_capacity_without_share: int | None = None

    @property
    def short(self) -> bool:
        """Fewer than ten baselines: the record lists the event by its registry id.

        Reported and deciding nothing (the owner's decision of 2026-12-08, item 2(a), amendment
        2026-12-08, ninth entry).
        """
        return len(self.baselines) < N_BASELINE

    def _capacities(self) -> tuple[int, int, int]:
        """Return the capacities of the candidates the draw read and would read.

        With every criterion, with criterion 5 lifted and with criterion 6 lifted. §4.5's match
        reads the pool. Phase 5's preference (:attr:`exact_active_set` not ``None``) reads the
        exact-set candidates where any exist and the pool otherwise, applied with and without the
        criterion (amendment 2026-12-09, sixth entry): with criterion c lifted, the exact-set
        candidates meeting every criterion but c where any exist (capacity at least one), and the
        pool without c otherwise.

        Raises
        ------
        ValueError
            If a capacity the reading needs is ``None``: a window built by hand, or read from a
            record frozen before the capacities were kept.
        """
        pool = (
            self.pool_capacity,
            self.pool_capacity_without_coverage,
            self.pool_capacity_without_share,
        )
        caps: tuple[int | None, ...] = pool
        if self.exact_active_set is not None:
            caps = (
                self.exact_pool_capacity if self.exact_active_set else pool[0],
                _preferred(self.exact_pool_capacity_without_coverage, pool[1]),
                _preferred(self.exact_pool_capacity_without_share, pool[2]),
            )
        with_all, without_5, without_6 = caps
        if with_all is None or without_5 is None or without_6 is None or None in pool:
            raise ValueError(
                "the window carries no pool capacities, so why it is short cannot be read: "
                "match_window sets them"
            )
        return with_all, without_5, without_6

    def _short_because_of(self, without: int) -> bool:
        """Short, at most nine fitting among the candidates the draw read, ten among ``without``."""
        read = self._capacities()[0]
        return self.short and read < N_BASELINE and without >= N_BASELINE

    @property
    def short_because_of_coverage(self) -> bool:
        """Short of ten because of criterion 5: at most nine fit with it, and ten or more without.

        Read from the capacities, not the candidate counts (the owner's decision of 2026-12-09,
        item 20 (a)): until then a pool of ten or more candidates without criterion 5 flagged the
        window, though a day's 121 candidates hold at most nine disjoint windows at T = 900 s.
        Read on the candidates the draw read and would read (:meth:`_capacities`), so in Phase 5
        on the exact-set candidates where the draw read them (amendment 2026-12-09, sixth entry;
        until the delta round's PB-K1 it read the ±2 pool there).
        """
        return self._short_because_of(self._capacities()[1])

    @property
    def short_because_of_share(self) -> bool:
        """Short of ten because of criterion 6: at most nine fit with it, and ten or more without.

        Read as :attr:`short_because_of_coverage` is, on the candidates the draw read and would
        read with criterion 6 lifted.
        """
        return self._short_because_of(self._capacities()[2])

    @property
    def short_by_draw_order(self) -> bool:
        """Short of ten although ten fit among the candidates the draw read: the order found fewer.

        The candidates the draw read are the exact-set ones where Phase 5's preference drew from
        them (:attr:`exact_active_set` true), and the pool otherwise. A third cause, reported beside
        the two criteria's (the owner's decision of 2026-12-09, item 20 (a)).
        """
        return self.short and self._capacities()[0] >= N_BASELINE


def short_causes(match: MatchedWindow) -> dict[str, bool | int | None]:
    """Return why a window is short of ten baselines, and the pool capacities that say so.

    §4.5's two causes and the draw's order, as :class:`MatchedWindow` reads them from the
    capacities of the candidates the draw read and would read (the owner's decision of
    2026-12-09, item 20 (a); amendment 2026-12-09, sixth entry), with the pool's capacities beside
    them. Phase 3's record (:func:`gcpsig.supervised.phase3.reports.exclusion_report`) lists each
    short event with these. Phase 5's (:func:`gcpsig.network.phase5_run.baseline_shortfall`)
    lists them with the exact-set capacities beside them too, since where its draw read the
    exact-set candidates the causes are read from those. Reported, deciding nothing.
    """
    return {
        "because_of_criterion_5": match.short_because_of_coverage,
        "because_of_criterion_6": match.short_because_of_share,
        "by_draw_order": match.short_by_draw_order,
        "pool_capacity": match.pool_capacity,
        "pool_capacity_without_criterion_5": match.pool_capacity_without_coverage,
        "pool_capacity_without_criterion_6": match.pool_capacity_without_share,
    }


def match_window(
    window_start: datetime,
    duration_seconds: int,
    *,
    tau: int,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    occupancy: Occupancy,
    rng: np.random.Generator,
    prefer_exact_active_set: bool = False,
    epochs: RosterEpochs | None = None,
) -> MatchedWindow:
    """Draw one analysed window's baselines, and add them to ``occupancy``.

    Parameters
    ----------
    window_start, duration_seconds
        The window being contrasted: §5.3's T-window, or §6.4's perturbed window.
    tau
        The sub-path scale being run, τ_s; a candidate with no complete τ-second sub-path is
        passed over.
    index
        The set's archive index, on the primary analysis's cells.
    first_day, last_day
        The event's §4.3 set.
    occupancy
        Registered windows and the contrast's baselines drawn so far; updated with this draw.
    rng
        The contrast's seeded stream.
    prefer_exact_active_set
        Phase 5's preference (§6.7): draw from the pool's candidates whose active eggs are the
        window's, where any is, and fall back to the pool where none is.
    epochs
        §7.8-D2's era-augmented match: the frozen (merged) roster epochs, and a candidate must
        start in the epoch the window starts in. ``None``, the default, is §4.5's match.

    Raises
    ------
    ValueError
        If ``tau`` is below 2, the window reads outside the index's span, or, with ``epochs``,
        the window starts outside the epochs' span.
    """
    if tau < 2:
        raise ValueError(f"tau must be at least 2; got {tau}")
    era: tuple[int, int] | None = None
    if epochs is not None:
        lo, hi = epochs.bounds(epochs.index_of(window_start))
        era = (_seconds(lo), _seconds(hi))
    target = index.window(window_start, duration_seconds)
    n_target = len(target.active_egg_ids)
    target_shares = complete_shares(target)
    target_coverage = coverage_fraction(target)
    without_coverage: list[int] = []
    without_share: list[int] = []
    pool: list[int] = []
    exact: list[int] = []
    # The exact-set candidates with criterion 5, or 6, lifted: what Phase 5's draw would read
    # without that criterion (§4.5, amendment 2026-12-09, sixth entry). Recorded only.
    exact_without_coverage: list[int] = []
    exact_without_share: list[int] = []
    for start in candidate_starts(window_start, duration_seconds, first_day, last_day):
        if era is not None and not era[0] <= start < era[1]:
            continue
        if occupancy.overlaps(start, start + duration_seconds):
            continue
        cells = index.window(_at(start), duration_seconds)
        if not active_eggs_match(n_target, len(cells.active_egg_ids)):
            continue
        if not _has_complete_subpath(cells, tau):
            continue
        coverage_ok = _coverage_matches(coverage_fraction(cells), target_coverage)
        share_ok = _shares_match(complete_shares(cells), target_shares)
        same_set = cells.active_egg_ids == target.active_egg_ids
        if share_ok:
            without_coverage.append(start)
            if same_set:
                exact_without_coverage.append(start)
        if coverage_ok:
            without_share.append(start)
            if same_set:
                exact_without_share.append(start)
        if coverage_ok and share_ok:
            pool.append(start)
            if same_set:
                exact.append(start)
    on_exact = prefer_exact_active_set and bool(exact)
    drawn_from = exact if on_exact else pool
    chosen: list[int] = []
    for i in rng.permutation(len(drawn_from)).tolist():
        if len(chosen) == N_BASELINE:
            break
        start = drawn_from[i]
        if any(start < c + duration_seconds and c < start + duration_seconds for c in chosen):
            continue
        chosen.append(start)
    for start in chosen:
        occupancy.add(start, start + duration_seconds)
    return MatchedWindow(
        window_start=window_start,
        duration_seconds=duration_seconds,
        tau=tau,
        baselines=tuple(_at(s) for s in sorted(chosen)),
        pool_size=len(pool),
        pool_size_without_coverage=len(without_coverage),
        pool_size_without_share=len(without_share),
        exact_active_set=on_exact if prefer_exact_active_set else None,
        exact_pool_size=len(exact) if prefer_exact_active_set else None,
        # Read after the draw, from the candidate lists alone: they decide nothing (item 20 (a)).
        pool_capacity=capacity(pool, duration_seconds),
        pool_capacity_without_coverage=capacity(without_coverage, duration_seconds),
        pool_capacity_without_share=capacity(without_share, duration_seconds),
        exact_pool_capacity=(
            capacity(exact, duration_seconds) if prefer_exact_active_set else None
        ),
        exact_pool_capacity_without_coverage=(
            capacity(exact_without_coverage, duration_seconds) if prefer_exact_active_set else None
        ),
        exact_pool_capacity_without_share=(
            capacity(exact_without_share, duration_seconds) if prefer_exact_active_set else None
        ),
    )


def match_contrast(
    windows: Sequence[tuple[datetime, int]],
    *,
    tau: int,
    index: ArchiveIndex,
    first_day: date,
    last_day: date,
    registry: EventRegistry,
    rng: np.random.Generator,
    prefer_exact_active_set: bool = False,
    epochs: RosterEpochs | None = None,
) -> tuple[MatchedWindow, ...]:
    """Match one contrast's windows in the order given: the plan's registry order.

    Each window draws from what the baselines drawn before it leave, so no two baselines of the
    contrast share a second (amendment 2026-11-14). ``prefer_exact_active_set`` is Phase 5's
    preference, and ``epochs`` §7.8-D2's era-augmented match (:func:`match_window`).
    """
    occupancy = registered_occupancy(registry)
    return tuple(
        match_window(
            start,
            duration,
            tau=tau,
            index=index,
            first_day=first_day,
            last_day=last_day,
            occupancy=occupancy,
            rng=rng,
            prefer_exact_active_set=prefer_exact_active_set,
            epochs=epochs,
        )
        for start, duration in windows
    )
