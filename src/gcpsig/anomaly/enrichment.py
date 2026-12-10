r"""Phase 4 enrichment step: the §6.6 event-aggregated test.

§6.6's enrichment test is the event-aggregated statistic (amendment 2026-09-25, fifth and seventh
entries), read under two window rules combined into one decision over the exact group of whole-week
calendar shifts (amendment 2026-10-10, the Phase-4 combined design). :func:`build_aggregate_score_field`
turns the scan's scores into de-seasonalised normal scores without reading any event,
:func:`aggregate_event_arms` forms the headline event set and its two sensitivity arms, and
:func:`aggregate_enrichment` computes each rule's ``T`` (``full``: every scored window overlapping a
registered window; ``central``: the central window of the registered window holding the event's
median registered second, §5.3), each rule's p and their single-step min-p. A scored window over
§4.2's null-trial bar on its own cells, which the scan records beside its score, is not read for
an event, at the event's own times or at any shift, as an unscored window is not (amendment
2026-12-08, twenty-seventh entry, decided by the owner on 2026-12-09, item 6 (a)). Verified against
a brute-force transcription of §6.6 (``tests/anomaly/test_enrichment_aggregate.py``) and, on the
measured replicates, against the construction the measurements ran (``docs/phase4_diagnostics.md``
2026-10-09). It is composed into
:func:`gcpsig.controls.runners.phase4_anomaly_scan.run_phase4_anomaly_scan`, which has no production
caller yet (registry ``s1-phase4-run-driver``).

**The test it replaced is gone.** The count of events among the 500 highest-scoring windows, judged
against a block bootstrap whose block length §9.3 calibrated, with an event-hit-odds bar, had no
power at the reported size and was replaced on 2026-09-25; §9.3 was retired with it. Its code stayed
until its last callers moved to the aggregate test, and was removed on 2026-10-08 (amendment
2026-10-08, fifth entry). ``tests/anomaly/test_retired_enrichment_api.py`` pins the absence.

The **unblinding** module. Per ``docs/pre_registration.md`` §3.2, this is the only module in
:mod:`gcpsig.anomaly` permitted to import event-registry-related types: the
:data:`tests/anomaly/test_blinding_boundary.py::_UNBLINDING_MODULE` sentinel names ``enrichment``,
and the blinding test enforces "exactly one importer". The analysis functions themselves take a
``Sequence[EventWindow]``; :func:`from_event_registry` is the default adapter from an
:class:`~gcpsig.acquisition.registry.EventRegistry`, and callers with other event sources write their
own.

Overlap semantics
-----------------
An anomaly window ``[window_start, window_start + window_seconds)`` and an event window
``[event.start, event.end)`` overlap iff their half-open intervals intersect, i.e.

    ``window_start < event.end AND window_end > event.start``

Both inequalities strict, so a window whose end equals an event's start (or vice versa) does *not*
overlap. This matches the half-open-interval convention used throughout the project.

References
----------
- ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry, and 2026-10-10); §5.3 (as
  amended 2026-10-08, seventh entry); Appendix A rows "Phase-4 statistic", "Phase-4 null" and
  "Enrichment p-threshold"; §4.2's null-trial bar on each scored window a rule sums (amendment
  2026-12-08, twenty-seventh entry, ``docs/drafts/amendments_2026-12-08_B.md`` on branch
  ``s1-amend-drafts-b``; the owner's decision of 2026-12-09, item 6 (a)).
- ``docs/phase4_diagnostics.md`` 2026-09-20 (the aggregate route's power), 2026-10-07 (second
  entry: weekday structure inflates the whole-day-shift null), 2026-10-08 (both entries: the
  combined design and the weekday remedies measured) and 2026-10-09 (min-p against max-T).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.special import ndtri

from gcpsig.acquisition.registry import EventRegistry, check_include_status_consistency
from gcpsig.anomaly.rank import run_rank
from gcpsig.anomaly.scan import NULL_BAR_COLUMN, STRIDE_SECONDS, WINDOW_SECONDS

__all__ = [
    "AGGREGATE_P_THRESHOLD",
    "NEW_YEAR_EXCLUSION_DATES",
    "PEACE_DAY_EXCLUSION_DATES",
    "SEASONAL_HARMONICS",
    "SHIFT_DAYS",
    "STRUCTURE_MAX_LAG_DAYS",
    "STRUCTURE_Q_BAND",
    "TROPICAL_YEAR_DAYS",
    "WINDOWS_PER_DAY",
    "WINDOW_LAG_CORRELATIONS",
    "AggregateEnrichment",
    "AggregateEventArms",
    "AggregateRule",
    "AggregateScoreField",
    "EventWindow",
    "ReadOnceEvent",
    "aggregate_enrichment",
    "aggregate_event_arms",
    "aggregate_field_from_ranks",
    "aggregate_field_ranks",
    "aggregate_span_days",
    "box_pierce",
    "build_aggregate_score_field",
    "central_grid_position",
    "cross_day_structure",
    "daily_means",
    "empty_days",
    "from_event_registry",
    "has_scored_event",
    "median_second_window",
    "read_identical_windows_once",
    "seasonal_amplitude",
]


@dataclass(frozen=True)
class EventWindow:
    """One time interval associated with a registry event.

    Multi-window events produce multiple ``EventWindow`` entries
    sharing the same ``event_id``; the enrichment functions group
    by ``event_id`` so the union of intervals is treated as the
    event's effective overlap region.

    Attributes
    ----------
    event_id
        Numeric identifier matching the registry's ``Num`` column.
    start, end
        UTC-aware :class:`pandas.Timestamp` bounds of the event
        window. Half-open ``[start, end)``: an anomaly window whose
        end equals ``start`` does *not* overlap.

    Raises
    ------
    ValueError
        If ``start`` or ``end`` is not UTC-aware, or if
        ``start >= end``.
    """

    event_id: int
    start: pd.Timestamp
    end: pd.Timestamp

    def __post_init__(self) -> None:
        """Validate that ``start`` and ``end`` are tz-aware and well-ordered."""
        if self.start.tzinfo is None:
            raise ValueError(
                f"EventWindow.start must be tz-aware; got naive {self.start.isoformat()}"
            )
        if self.end.tzinfo is None:
            raise ValueError(f"EventWindow.end must be tz-aware; got naive {self.end.isoformat()}")
        if self.start >= self.end:
            raise ValueError(
                f"EventWindow.start ({self.start.isoformat()}) must be strictly "
                f"before end ({self.end.isoformat()})"
            )


def _group_event_windows(events: Sequence[EventWindow]) -> dict[int, list[EventWindow]]:
    """Group ``EventWindow`` entries by ``event_id``, preserving insertion order."""
    grouped: dict[int, list[EventWindow]] = {}
    for ew in events:
        grouped.setdefault(ew.event_id, []).append(ew)
    return grouped


def from_event_registry(
    registry: EventRegistry,
    *,
    include_excluded: bool,
) -> list[EventWindow]:
    """Adapter: flatten an :class:`EventRegistry` into ``Sequence[EventWindow]``.

    Default common-case conversion: each non-excluded event contributes
    one :class:`EventWindow` per element of its ``windows`` tuple.
    Multi-window events (e.g. #351 "World Earth Healing Day", eleven
    1-hour windows) expand into multiple entries sharing the same
    ``event_id``; the enrichment functions then group by ``event_id``
    so the union of intervals is treated as the event's effective
    overlap region.

    Parameters
    ----------
    registry
        Source :class:`~gcpsig.acquisition.registry.EventRegistry`.
    include_excluded
        Whether events GCP marked ``No`` enter the contrast. **Required, no
        default — explicit at the call site**, matching
        ``phase4_anomaly_scan``'s ``synthetic_stand_in``.

        *Default removed 2026-09-10.* It was ``False``, so the Phase-4
        contrast silently inherited **GCP's own event curation** — and §4.2
        does not authorise that (the word "Include" occurs in it zero times,
        measured). An unregistered event-set decision on the primary contrast
        is exactly the analytical flexibility this project is defending
        against: post-hoc event curation is one of the four critiques
        ``CLAUDE.md`` names. There is no production caller yet
        (``phase4_anomaly_scan`` takes ``events`` from its caller and only
        mentions this function in prose), so making the choice explicit
        before one exists costs nothing and is the pre-registration
        discipline working rather than being retrofitted.

        **Neither value is the registered answer, because there is no
        registered answer yet.** The fork is written up in
        ``docs/preregistration_design_notes.md`` and registered as
        ``s1-phase4-event-set-curation``. The asymmetry that makes it a real
        question: ``reproduce_stouffer_z`` **must** honour the Include column,
        because §11 asks it to reproduce GCP's *published* Z = 7.31 — that is
        a reproduction, not our analysis. Phase 4's pitch is
        label-independence, and there the same filter is a selection.

        If ``False``, events whose ``include_status`` is
        ``"rejected"`` are skipped. (This read ``is_excluded`` until
        2026-09-09, review finding S3 — the convenience copy rather
        than the field ``EventRecord`` names authoritative.) The
        verdict is derived from **GCP's own
        ``Include`` column**, not from a pre-registered rule: §4.2 does
        not contain the word "Include" (measured), and its fourth bullet
        — "events without a clearly-specified start time, end time, or
        analysis recipe ... are excluded" — is implemented nowhere.
        Honouring GCP's curation column may well be right, but it is an
        unregistered event-set decision on the primary contrast, and
        post-hoc event curation is one of the four critiques ``CLAUDE.md``
        names. Filed as ``s1-unspecified-event-exclusion``.

        *(Attribution corrected 2026-09-09, review finding K3: this read
        "this matches the pre-reg's §4.2 inclusion criteria for the main
        analysis".)* If ``True``, every event is emitted regardless of
        inclusion status, which is the label-independent reading and is
        also what diagnostics / supplementary analyses want.

    Returns
    -------
    list[EventWindow]
        One entry per ``(event, window)`` pair, each converted from the
        registry's **closed** ``[start, end]`` to this module's half-open
        ``[start, end + 1s)`` (review finding S5, 2026-09-09). Order follows
        ``registry.events`` order — which is id-ascending once
        ``apply_window_overrides`` has run, not source order (finding S8) —
        with each event's intervals emitted in the order the record holds. The list is the default
        adapter; callers needing different filtering / time-zone
        handling / event-id remapping can write their own and pass
        the result to :func:`aggregate_event_arms` instead.

    Notes
    -----
    This function exists primarily so the unblinding module
    has a *direct* dependency on
    :mod:`gcpsig.acquisition.registry`, which is what
    ``tests/anomaly/test_blinding_boundary.py::test_enrichment_is_the_only_unblinder``
    detects to enforce the "exactly one importer" invariant from
    chunk 5a forward. Callers who already have an
    ``EventRegistry`` instance get a useful default adapter; callers
    constructing :class:`EventWindow` sequences from other sources
    (e.g. an in-memory test fixture, a Phase 5 supplementary
    analysis) bypass this function entirely. The callable pattern
    is preserved.
    """
    # S3, 2026-09-09: this filtered on `is_excluded`, the convenience copy. `EventRecord`
    # names `include_status` authoritative and `is_excluded` explicitly NOT an invariant of
    # the type — `_event_from_json` reads it straight from the file. Chunk 1's S4 closed the
    # divergence in `validate.py` and did not sweep the other consumer, which is this one:
    # the sole unblinder, feeding the §6.6 enrichment statistic and Outcome 5. Measured on
    # one hand-curated sidecar with two rows, `reproduce_stouffer_z` REFUSED to run while
    # this adapter silently emitted the COMPLEMENT of the intended event set. The guard
    # is now ONE function both consumers call (finding R4), so they cannot drift apart.
    check_include_status_consistency(registry.events)

    out: list[EventWindow] = []
    for event in registry.events:
        if event.include_status == "rejected" and not include_excluded:
            continue
        for start_dt, end_dt in event.windows:
            # S5, 2026-09-09: the registry's window end is INCLUSIVE — `validate.py:747`
            # selects `(ts >= start) & (ts <= end)`, and `registry._check_window_order`
            # argues the point in as many words, allowing `start == end` as a legitimate
            # one-second event. `EventWindow` is half-open. Passing `end` through unchanged
            # dropped every event's final archived second from the overlap region, and a
            # one-second event raised `start must be strictly before end`, killing the
            # adapter for the WHOLE event set rather than that one row.
            #
            # The half-open image of the closed interval `[s, e]` at the archive's
            # one-second resolution is `[s, e + 1s)`.
            out.append(
                EventWindow(
                    event_id=event.id,
                    start=pd.Timestamp(start_dt),
                    end=pd.Timestamp(end_dt) + pd.Timedelta(seconds=1),
                )
            )
    return out


# =============================================================================================
# The event-aggregated test — §6.6 as amended 2026-09-25 (fifth entry)
# =============================================================================================

_SECONDS_PER_DAY: Final[int] = 86_400
_NS_PER_SECOND: Final[int] = 1_000_000_000


def _lag_correlations(window_seconds: int, stride_seconds: int) -> tuple[float, ...]:
    """Return the correlation of two windows' normal scores at each stride lag that overlaps.

    Two scan windows ``L`` strides apart share ``window_seconds - L * stride_seconds`` seconds, and
    the correlation of their scores under the §6.6 standardisation is that share of the window: the
    seconds that overlapping windows share. Derived from the scan's own geometry rather than
    retyped, so the standardisation cannot drift from the windows it standardises.
    """
    out: list[float] = []
    lag = 1
    while window_seconds - lag * stride_seconds > 0:
        out.append((window_seconds - lag * stride_seconds) / window_seconds)
        lag += 1
    return tuple(out)


#: Scan windows per UTC day at the locked stride; :data:`SHIFT_DAYS` of them make one calendar shift.
WINDOWS_PER_DAY: Final[int] = _SECONDS_PER_DAY // STRIDE_SECONDS

#: Correlations of two windows' normal scores one and two strides apart: (2/3, 1/3) at 900/300 s.
WINDOW_LAG_CORRELATIONS: Final[tuple[float, ...]] = _lag_correlations(
    WINDOW_SECONDS, STRIDE_SECONDS
)

#: Year length, in days, of the label-free harmonic de-seasonalisation: the Gregorian calendar's
#: mean year. (This said "the tropical year", whose mean is 365.24219 days. Either leaves 0.0088 of a
#: calendar-locked seasonal swing over the main set, and they differ by about 1e-7 on a noise
#: field of day-mean SD 0.03; the name is kept, being echoed in the lock record. The ``scripts/``
#: round, chunk 2, lens 6, F5.)
TROPICAL_YEAR_DAYS: Final[float] = 365.2425

#: Harmonics of the year removed on day means: annual and semiannual.
SEASONAL_HARMONICS: Final[tuple[int, ...]] = (1, 2)

#: The §6.6 decision threshold: p < 0.01, with no effect-size conjunct. Appendix A row
#: "Enrichment p-threshold".
AGGREGATE_P_THRESHOLD: Final[float] = 0.01

#: The §6.6 null shifts the event calendar by whole weeks, which keeps each event's day of week as
#: well as its time of day: whole-day shifts do not, and weekday structure the archive may carry
#: inflates them (``docs/phase4_diagnostics.md`` 2026-10-07, second entry, and 2026-10-08, second
#: entry). Appendix A row "Phase-4 null" (amendment 2026-10-10).
SHIFT_DAYS: Final[int] = 7

#: The headline exclusion: every event whose run touches one of these UTC calendar dates
#: (month, day) — within three days of 1 January. §6.6, Appendix A "Phase-4 headline event
#: exclusion".
NEW_YEAR_EXCLUSION_DATES: Final[tuple[tuple[int, int], ...]] = (
    (12, 29),
    (12, 30),
    (12, 31),
    (1, 1),
    (1, 2),
    (1, 3),
    (1, 4),
)

#: The second sensitivity arm also excludes runs touching these dates: the International Day of
#: Peace, the one other recurring registration that beats chance. §6.6, Appendix A.
PEACE_DAY_EXCLUSION_DATES: Final[tuple[tuple[int, int], ...]] = ((9, 20), (9, 21), (9, 22))

if _SECONDS_PER_DAY % STRIDE_SECONDS:
    raise RuntimeError("the scan stride must divide a day for whole-week calendar shifts")


@dataclass(frozen=True, eq=False)
class AggregateScoreField:
    """The label-free half of the test: every grid window's de-seasonalised normal score.

    Built by :func:`build_aggregate_score_field` from the scan's scores alone, before any event is
    read. The grid is every ``STRIDE_SECONDS`` position from ``start`` for ``n_days`` UTC days; a
    position the scan did not score — a fit-only holdout window, a window with no active egg, or one
    of the last positions whose window would overrun the span — is absent.

    Attributes
    ----------
    start
        UTC midnight at which the grid starts.
    n_days
        Days in the grid. The null pads them at the end to whole weeks and shifts the calendar
        by every whole number of weeks.
    normal_scores
        ``Phi^-1((n - r + 1/2) / n)`` for the window of rank ``r`` among the ``n`` scored windows
        (rank 1 most anomalous), ``NaN`` where absent. Before de-seasonalisation.
    values
        The normal scores with their day's fitted harmonic removed, ``0.0`` where absent.
    present
        Whether each grid position was scored.
    n_windows_scored
        ``present.sum()``.
    over_null_bar
        Whether each grid position is a scored window over §4.2's null-trial bar on its own cells,
        read from the scan's :data:`~gcpsig.anomaly.scan.NULL_BAR_COLUMN` (amendment 2026-12-08,
        twenty-seventh entry); ``False`` where absent. ``None`` where the scores carried no such
        reading: fields built from scores with no per-egg cells (the §6.8.5 control's score-level
        and kNN archives, :func:`aggregate_field_from_ranks`), which read every scored window. A
        Phase-4 verdict is composed only from a field that carries it
        (:func:`gcpsig.controls.runners.phase4_anomaly_scan.require_null_bar`).
    """

    start: pd.Timestamp
    n_days: int
    normal_scores: npt.NDArray[np.float64]
    values: npt.NDArray[np.float64]
    present: npt.NDArray[np.bool_]
    n_windows_scored: int
    _prefix_values: npt.NDArray[np.float64] = field(repr=False)
    _prefix_present: npt.NDArray[np.int64] = field(repr=False)
    _prefix_pairs: tuple[npt.NDArray[np.int64], ...] = field(repr=False)
    over_null_bar: npt.NDArray[np.bool_] | None = None

    @property
    def n_grid_windows(self) -> int:
        """Return the number of grid positions, scored or not."""
        return self.n_days * WINDOWS_PER_DAY

    @property
    def readable(self) -> npt.NDArray[np.bool_]:
        """Return the grid positions an event's sum reads: scored, and not over §4.2's bar.

        Every scored position where the field carries no reading of the bar.
        """
        if self.over_null_bar is None:
            return self.present
        out: npt.NDArray[np.bool_] = self.present & ~self.over_null_bar
        return out


@dataclass(frozen=True, eq=False)
class AggregateRule:
    """One window rule's statistic over the whole-week-shift group.

    Attributes
    ----------
    statistic
        ``T = sum_e z_e / sqrt(M)`` at the events' own times.
    p_value
        ``(1 + #{shifts with T >= statistic}) / (1 + #shifts)`` over the shifts in the combined
        null (Phipson & Smyth). Reported; the decision reads :attr:`AggregateEnrichment.p_value`.
    n_events
        ``M``: events with at least one scored window under this rule at their own times, not over
        §4.2's null-trial bar.
    n_events_empty
        Events with none, dropped from ``T``: those §4.2's bar left with none among them.
    event_ids, event_z, event_sd
        The ``M`` events in ``event_id`` order, their ``z_e``, and the null standard deviation each
        sum was divided by.
    null_statistics
        ``T`` at every shift in the combined null, in shift order.
    null_bar_event_ids
        Events with a scored window under this rule at their own times, every one over §4.2's
        null-trial bar: dropped by the bar, in ``event_id`` order (amendment 2026-12-08,
        twenty-seventh entry).
    null_bar_windows
        Each scored window over the bar this rule would sum for an event at its own times, as
        ``(event_id, window start in ISO 8601)``, by event and then time: windows left out, the
        event kept if another is read (amendment 2026-12-08, twenty-seventh entry). Empty where the
        field carries no reading of the bar.
    """

    statistic: float
    p_value: float
    n_events: int
    n_events_empty: int
    event_ids: tuple[int, ...]
    event_z: npt.NDArray[np.float64]
    event_sd: npt.NDArray[np.float64]
    null_statistics: npt.NDArray[np.float64]
    null_bar_event_ids: tuple[int, ...] = ()
    null_bar_windows: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True, eq=False)
class AggregateEnrichment:
    """The §6.6 event-aggregated test's result for one event set.

    Attributes
    ----------
    p_value
        The single-step min-p over the whole-week-shift group: with ``m(k)`` the smaller of the two
        rules' p at shift ``k``, ``(1 + #{shifts with m(k) <= m(0)}) / (1 + #shifts)``, ties
        counted against the calendar. The §6.6 decision reads it.
    significant
        ``p_value < AGGREGATE_P_THRESHOLD`` (strict).
    full
        The ``full`` rule: every scored window overlapping one of the event's registered windows.
    central
        The ``central`` rule: the central window of the registered window holding the event's
        median registered second (§5.3).
    n_weeks
        Whole weeks in the circle the calendar is shifted around: the span, padded at its end with
        unscored days to a whole number of weeks.
    n_shifts
        ``n_weeks - 1``.
    n_shifts_without_statistic
        Shifts at which either rule had no event with a scored window; they leave the null.
    n_windows_scored, n_grid_windows
        From the score field.
    """

    p_value: float
    significant: bool
    full: AggregateRule
    central: AggregateRule
    n_weeks: int
    n_shifts: int
    n_shifts_without_statistic: int
    n_windows_scored: int
    n_grid_windows: int


@dataclass(frozen=True)
class AggregateEventArms:
    """The §6.6 event sets: the headline and its two sensitivity arms.

    Attributes
    ----------
    headline
        Every event except those whose run touches 29 December - 4 January.
    all_events
        Every event — a sensitivity arm, deciding nothing.
    headline_minus_peace_day
        The headline set, also excluding runs touching 20-22 September — a sensitivity arm,
        deciding nothing.
    """

    headline: tuple[EventWindow, ...]
    all_events: tuple[EventWindow, ...]
    headline_minus_peace_day: tuple[EventWindow, ...]


def _utc_midnight(value: datetime, name: str) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        raise ValueError(f"{name} must be tz-aware; got naive {ts.isoformat()}")
    ts = ts.tz_convert("UTC")
    if ts != ts.normalize():
        raise ValueError(f"{name} must fall on a UTC midnight; got {ts.isoformat()}")
    return ts


def aggregate_span_days(start_date: datetime, end_date: datetime) -> int:
    """Return the whole UTC days of a span the §6.6 aggregate accepts, refusing any other span.

    The rule :func:`build_aggregate_score_field` applies, factored out so a caller can apply it
    before an expensive scan: the Phase-4 runner refused a bad span only after the fit and the
    scan, about 560 core-hours in at production (review, controls/runners chunk 6, I5).

    Raises
    ------
    ValueError
        If either end is naive, ``start_date`` is not a UTC midnight, or the span is not two or
        more whole days.
    """
    start = _utc_midnight(start_date, "start_date")
    end_ts = pd.Timestamp(end_date)
    if end_ts.tzinfo is None:
        raise ValueError(f"end_date must be tz-aware; got naive {end_ts.isoformat()}")
    span_ns = end_ts.tz_convert("UTC").value - start.value
    day_ns = _SECONDS_PER_DAY * _NS_PER_SECOND
    if span_ns % day_ns or span_ns // day_ns < 2:
        raise ValueError(
            f"the span must be two or more whole days; got {span_ns / day_ns:g} days "
            f"from {start.isoformat()}"
        )
    return int(span_ns // day_ns)


def _harmonic_design(days: npt.NDArray[np.int64]) -> npt.NDArray[np.float64]:
    phase = (days + 0.5) / TROPICAL_YEAR_DAYS
    cols: list[npt.NDArray[np.float64]] = [np.ones(days.size)]
    for h in SEASONAL_HARMONICS:
        cols += [np.cos(2.0 * np.pi * h * phase), np.sin(2.0 * np.pi * h * phase)]
    return np.column_stack(cols)


def _deseasonalise(
    values: npt.NDArray[np.float64], day: npt.NDArray[np.int64], n_days: int
) -> npt.NDArray[np.float64]:
    """Remove each value's day's fitted annual + semiannual harmonic, fitted on day means.

    Ordinary least squares over the days that have at least one value; days with none do not enter
    the fit. Label-free: it reads the calendar, never the event registry.
    """
    counts = np.bincount(day, minlength=n_days)
    sums = np.bincount(day, weights=values, minlength=n_days)
    days = np.flatnonzero(counts)
    beta, *_ = np.linalg.lstsq(_harmonic_design(days), sums[days] / counts[days], rcond=None)
    fitted = _harmonic_design(np.arange(n_days, dtype=np.int64)) @ beta
    out: npt.NDArray[np.float64] = values - fitted[day]
    return out


def build_aggregate_score_field(
    scores: pd.DataFrame, *, start_date: datetime, end_date: datetime
) -> AggregateScoreField:
    r"""Build the label-free score field the §6.6 aggregate reads.

    Implements the first two steps of §6.6 as amended 2026-09-25 (fifth entry): the scan's scores
    become normal scores from the ranking alone, and each has its day's fitted annual + semiannual
    harmonic removed. No event is read.

    Parameters
    ----------
    scores
        The scan's output, :attr:`gcpsig.anomaly.scan.ScanResult.scores` — columns ``window_start``
        (UTC-aware) and ``score``; a ranked frame from :func:`gcpsig.anomaly.run_rank` also serves.
        Every ``window_start`` must lie on the grid. Its boolean
        :data:`~gcpsig.anomaly.scan.NULL_BAR_COLUMN`, where present, becomes the field's
        :attr:`AggregateScoreField.over_null_bar` (amendment 2026-12-08, twenty-seventh entry); it
        changes no score.
    start_date, end_date
        The scan's span: UTC-aware, ``start_date`` a UTC midnight, and at least two whole days.

    Returns
    -------
    AggregateScoreField

    Raises
    ------
    ValueError
        If the span is naive, not on a UTC midnight, not whole days or shorter than two days; if a
        ``window_start`` is off the stride grid, outside the span, or repeated; if the null-bar
        column is not boolean; and — through :func:`gcpsig.anomaly.run_rank` — if a column is
        missing or a score is ``NaN``.

    Notes
    -----
    The ranking is :func:`gcpsig.anomaly.run_rank`'s, so ties — saturated ``+inf`` windows — go to
    the earlier window, which receives the higher normal score. For distinct scores the formula is
    the one the synthetic measurements used (``docs/phase4_diagnostics.md`` 2026-09-20).

    References
    ----------
    - ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry).
    - ``docs/phase4_diagnostics.md`` 2026-09-19 (second entry: the harmonic de-seasonalisation),
      2026-09-20, 2026-09-23 and 2026-09-25.
    - Hazen, A. (1914). Storage to be provided in impounding reservoirs for municipal water supply.
      *Transactions of the ASCE* 77, 1539–1640 — the plotting position (r − ½)/n behind the normal
      scores Φ⁻¹((n − r + ½)/n); Beasley, T. M., Erickson, S. & Allison, D. B. (2009). Rank-based
      inverse normal transformations are increasingly used, but are they merited? *Behavior
      Genetics* 39, 580–595, for the family (Blom, Tukey, van der Waerden, rankit) it belongs to.
      The de-seasonalisation is ordinary least squares on day means with an annual and a
      semiannual harmonic (``docs/test_provenance_audit.md`` §12.1).
    """
    start = _utc_midnight(start_date, "start_date")
    n_days = aggregate_span_days(start_date, end_date)
    n_grid = n_days * WINDOWS_PER_DAY

    ranked = run_rank(scores)
    if len(ranked) and ranked["window_start"].dt.tz is None:
        raise ValueError("window_start must be tz-aware")
    stride_ns = STRIDE_SECONDS * _NS_PER_SECOND
    offset = _offsets_ns(ranked["window_start"], start)
    if np.any(offset % stride_ns):
        raise ValueError(f"every window_start must lie on the {STRIDE_SECONDS}-s grid from start")
    idx = offset // stride_ns
    if np.any((idx < 0) | (idx >= n_grid)):
        raise ValueError(f"every window_start must lie within the {n_days}-day span")
    if np.unique(idx).size != idx.size:
        raise ValueError("window_start values must be unique")

    over_null_bar: npt.NDArray[np.bool_] | None = None
    if NULL_BAR_COLUMN in scores.columns:
        flags = scores[NULL_BAR_COLUMN]
        if flags.dtype != np.bool_:
            raise ValueError(f"the {NULL_BAR_COLUMN} column must be boolean; got {flags.dtype}")
        # The same rows as ``ranked``'s, in the scan's order: placed by their own window starts.
        over_null_bar = np.zeros(n_grid, dtype=bool)
        over_null_bar[_offsets_ns(scores["window_start"], start) // stride_ns] = flags.to_numpy()

    return _field_from_ranked(
        start,
        int(n_days),
        idx,
        ranked["rank"].to_numpy(dtype=np.float64),
        over_null_bar=over_null_bar,
    )


def _offsets_ns(window_start: pd.Series, start: pd.Timestamp) -> npt.NDArray[np.int64]:
    """Return each window start's offset from ``start`` in nanoseconds."""
    # asi8 is in the index's own unit, and pandas infers microseconds from datetime objects —
    # the scan's output is datetime64[us, UTC] — so fix nanoseconds before any arithmetic.
    out: npt.NDArray[np.int64] = (
        pd.DatetimeIndex(window_start).tz_convert(None).as_unit("ns").to_numpy().astype(np.int64)
        - start.value
    )
    return out


def _field_from_ranked(
    start: pd.Timestamp,
    n_days: int,
    idx: npt.NDArray[np.int64],
    rank: npt.NDArray[np.float64],
    *,
    over_null_bar: npt.NDArray[np.bool_] | None = None,
) -> AggregateScoreField:
    """Build the field from the scored windows' grid positions and ranks, both in rank order.

    The one place the normal scores and the de-seasonalisation are computed, so a field rebuilt from
    stored ranks (:func:`aggregate_field_from_ranks`) runs the same arithmetic in the same order as
    the one built from scores.
    """
    n_grid = n_days * WINDOWS_PER_DAY
    n = idx.size
    normal = ndtri((n - rank + 0.5) / n) if n else np.empty(0)
    day = idx // WINDOWS_PER_DAY
    deseasonalised = _deseasonalise(normal, day, n_days) if n else np.empty(0)

    normal_grid = np.full(n_grid, np.nan)
    values = np.zeros(n_grid)
    present = np.zeros(n_grid, dtype=bool)
    normal_grid[idx] = normal
    values[idx] = deseasonalised
    present[idx] = True
    pairs = tuple(
        np.concatenate([[0], np.cumsum(present & np.roll(present, -lag), dtype=np.int64)])
        for lag in range(1, len(WINDOW_LAG_CORRELATIONS) + 1)
    )
    return AggregateScoreField(
        start=start,
        n_days=n_days,
        normal_scores=normal_grid,
        values=values,
        present=present,
        n_windows_scored=int(n),
        _prefix_values=np.concatenate([[0.0], np.cumsum(values)]),
        _prefix_present=np.concatenate([[0], np.cumsum(present, dtype=np.int64)]),
        _prefix_pairs=pairs,
        over_null_bar=over_null_bar,
    )


def aggregate_field_ranks(field: AggregateScoreField) -> npt.NDArray[np.int32]:
    """Return each grid position's rank among the scored windows (1 most anomalous; 0 if unscored).

    Read off the normal scores, which decrease strictly with rank, so the ranks are recovered
    exactly. With :func:`aggregate_field_from_ranks` they store a field in 4 bytes a window and
    rebuild it bit for bit: the §6.8.5 kNN cross-check keeps its archives' fields this way, so a
    later change to the statistic re-reads them rather than regenerating them.
    """
    present = np.flatnonzero(field.present)
    order = present[np.argsort(-field.normal_scores[present], kind="stable")]
    ranks = np.zeros(field.n_grid_windows, dtype=np.int32)
    ranks[order] = np.arange(1, order.size + 1, dtype=np.int32)
    return ranks


def aggregate_field_from_ranks(
    ranks: npt.NDArray[np.integer[Any]], *, start_date: datetime, end_date: datetime
) -> AggregateScoreField:
    """Rebuild a field from :func:`aggregate_field_ranks`'s output, as :func:`build_aggregate_score_field` built it.

    The scored windows are taken in rank order and passed to the same code that builds a field from
    scores, so the rebuilt field is identical to the original, bit for bit.

    Raises
    ------
    ValueError
        If the span is refused as :func:`build_aggregate_score_field` refuses it, ``ranks`` is not one
        entry per grid position, or its non-zero entries are not exactly ``1 .. n``.
    """
    start = _utc_midnight(start_date, "start_date")
    n_days = aggregate_span_days(start_date, end_date)
    r = np.asarray(ranks)
    if r.shape != (n_days * WINDOWS_PER_DAY,):
        raise ValueError(f"ranks must hold one entry per grid position; got shape {r.shape}")
    idx = np.flatnonzero(r)
    order = idx[np.argsort(r[idx], kind="stable")]
    if not np.array_equal(r[order], np.arange(1, idx.size + 1)):
        raise ValueError("the non-zero ranks must be exactly 1 .. n")
    return _field_from_ranked(start, n_days, order.astype(np.int64), r[order].astype(np.float64))


def _runs(indices: npt.NDArray[np.int64]) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Split sorted unique indices into contiguous runs: ``(starts, lengths)``."""
    if indices.size == 0:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)
    breaks = np.flatnonzero(np.diff(indices) > 1) + 1
    first = np.concatenate([[0], breaks])
    last = np.concatenate([breaks, [indices.size]])
    return indices[first], (last - first).astype(np.int64)


def _circular_run_sums(
    prefix: npt.NDArray[Any],
    starts: npt.NDArray[np.int64],
    lengths: npt.NDArray[np.int64],
    offsets: npt.NDArray[np.int64],
) -> npt.NDArray[np.float64]:
    """Sum a circular grid over every run moved by every offset: shape ``(offsets, runs)``."""
    n = prefix.size - 1
    a = (starts[None, :] + offsets[:, None]) % n
    e = a + lengths[None, :]
    wrap = e > n
    straight = prefix[np.minimum(e, n)] - prefix[a]
    wrapped = prefix[n] - prefix[a] + prefix[np.where(wrap, e - n, 0)]
    out: npt.NDArray[np.float64] = np.where(wrap, wrapped, straight).astype(np.float64)
    return out


def _event_grid_indices(
    windows: list[EventWindow], field: AggregateScoreField
) -> npt.NDArray[np.int64]:
    """Grid positions whose window overlaps any of an event's intervals, clipped to the grid.

    Window ``w`` covers ``[w * stride, w * stride + window)`` from the grid's start and overlaps a
    half-open ``[s, t)`` iff ``w * stride < t`` and ``w * stride + window > s``.
    """
    stride_ns = STRIDE_SECONDS * _NS_PER_SECOND
    window_ns = WINDOW_SECONDS * _NS_PER_SECOND
    parts = []
    for ew in windows:
        s = ew.start.value - field.start.value
        t = ew.end.value - field.start.value
        lo = max(0, (s - window_ns) // stride_ns + 1)
        hi = min(field.n_grid_windows - 1, (t - 1) // stride_ns)
        if lo <= hi:
            parts.append(np.arange(lo, hi + 1, dtype=np.int64))
    if not parts:
        return np.empty(0, dtype=np.int64)
    return np.unique(np.concatenate(parts))


def median_second_window(windows: Sequence[EventWindow]) -> EventWindow:
    """Return the registered window holding the event's median registered second (§5.3).

    The windows in ``(start, end)`` order, each ``end - start`` seconds long (half-open, so the
    registry's inclusive length), and the ``ceil(S/2)``-th of their ``S`` seconds: the window
    :func:`gcpsig.paths.window.centred_window_start` centres an event's T-window on (amendment
    2026-10-08, seventh entry). For one window, that window.

    Raises
    ------
    ValueError
        If ``windows`` is empty.
    """
    if not windows:
        raise ValueError("an event needs at least one registered window")
    ordered = sorted(windows, key=lambda w: (w.start, w.end))
    lengths = [int((w.end - w.start).total_seconds()) for w in ordered]
    median = (sum(lengths) + 1) // 2
    seen = 0
    for w, n in zip(ordered, lengths, strict=True):
        seen += n
        if seen >= median:
            return w
    raise AssertionError("unreachable: the median second lies inside the registered seconds")


def central_grid_position(window: EventWindow, start: pd.Timestamp, n_grid_windows: int) -> int:
    """Return the grid window centred nearest a registered window's midpoint, clipped to the grid.

    The midpoint is ``(s + t) // 2`` in whole seconds from the grid's ``start``; the grid window
    ``w`` covers ``[w * stride, w * stride + window)`` and is centred at ``w * stride + window / 2``.
    A midpoint equidistant from two centres goes to the even position (Python's ``round``), as the
    §6.8.5 control and every measurement of the ``central`` rule placed it
    (``docs/phase4_diagnostics.md`` 2026-09-20, 2026-10-07 third entry, 2026-10-08, 2026-10-09).
    """
    s = int((window.start - start).total_seconds())
    t = int((window.end - start).total_seconds())
    mid = (s + t) // 2
    return int(min(n_grid_windows - 1, max(0, round((mid - WINDOW_SECONDS / 2) / STRIDE_SECONDS))))


def _grid_start(field: AggregateScoreField, position: int) -> pd.Timestamp:
    """Return the start of the grid window at ``position``."""
    return field.start + pd.Timedelta(seconds=position * STRIDE_SECONDS)


def _central_indices(
    windows: list[EventWindow], field: AggregateScoreField
) -> npt.NDArray[np.int64]:
    """Return the ``central`` rule's one grid position for an event (§5.3's window, §6.6)."""
    window = median_second_window(windows)
    return np.array(
        [central_grid_position(window, field.start, field.n_grid_windows)], dtype=np.int64
    )


def has_scored_event(field: AggregateScoreField, events: Sequence[EventWindow]) -> bool:
    """Report whether both rules have an event with a scored window at the events' own times.

    Exactly the condition :func:`aggregate_enrichment` needs to define both statistics at the
    observed position, so a caller can tell an arm it may skip from one it may not without catching
    the aggregate's ``ValueError`` (review, controls/runners chunk 6, I4). A window over §4.2's
    null-trial bar is not one (:attr:`AggregateScoreField.readable`).
    """
    readable = field.readable
    grouped = _group_event_windows(events).values()
    full = any(bool(readable[_event_grid_indices(ws, field)].any()) for ws in grouped)
    central = any(bool(readable[_central_indices(ws, field)].any()) for ws in grouped)
    return full and central


def _group_p_values(t: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:
    """Each position's p within the group: ``#{j : t_j >= t_k} / G``, ties counted against.

    Entry 0, the registered calendar, is ``(1 + #{null >= observed}) / (1 + B)``.

    References
    ----------
    - Phipson, B. & Smyth, G. K. (2010). Permutation p-values should never be zero. *Statistical
      Applications in Genetics and Molecular Biology* 9(1), Article 39.
    """
    ordered = np.sort(t)
    at_least = t.size - np.searchsorted(ordered, t, side="left")
    out: npt.NDArray[np.float64] = at_least / t.size
    return out


def _minp_p_value(t_full: npt.NDArray[np.float64], t_central: npt.NDArray[np.float64]) -> float:
    """Return the single-step min-p over the group, ties counted against; entry 0 is the calendar.

    ``m(k) = min(p_full(k), p_central(k))``, and the p-value is ``#{k : m(k) <= m(0)} / G``. Exact
    under the invariance the shift null rests on, and never above twice the smaller rule's p.

    References
    ----------
    - Westfall, P. H. & Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley.
    """
    m = np.minimum(_group_p_values(t_full), _group_p_values(t_central))
    return float(np.count_nonzero(m <= m[0]) / m.size)


def _rule_statistics(
    sets: list[npt.NDArray[np.int64]],
    prefix_values: npt.NDArray[np.float64],
    prefix_present: npt.NDArray[np.int64],
    prefix_pairs: tuple[npt.NDArray[np.int64], ...],
    offsets: npt.NDArray[np.int64],
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.bool_],
]:
    """``T``, each event's ``z`` and sd, and which events have a scored window, at every offset.

    Each event's grid positions are moved rigidly by each offset around the circle the prefix sums
    describe; its sum over the scored positions is divided by ``sqrt(n + 2 sum_L rho_L p_L)``.
    """
    n_ev = len(sets)
    run_start, run_len, run_event = [], [], []
    pair_runs: list[tuple[list[npt.NDArray[np.int64]], list[npt.NDArray[np.int64]], list[int]]] = [
        ([], [], []) for _ in WINDOW_LAG_CORRELATIONS
    ]
    for e, idx in enumerate(sets):
        s, n = _runs(idx)
        run_start.append(s)
        run_len.append(n)
        run_event += [e] * s.size
        for lag, (ps, pn, pe) in enumerate(pair_runs, start=1):
            a, b = _runs(idx[np.isin(idx + lag, idx)])
            ps.append(a)
            pn.append(b)
            pe += [e] * a.size

    def per_event(
        prefix: npt.NDArray[Any],
        starts: list[npt.NDArray[np.int64]],
        lengths: list[npt.NDArray[np.int64]],
        owner: list[int],
    ) -> npt.NDArray[np.float64]:
        out = np.zeros((offsets.size, n_ev))
        if owner:
            sums = _circular_run_sums(
                prefix, np.concatenate(starts), np.concatenate(lengths), offsets
            )
            indicator = np.zeros((len(owner), n_ev))
            indicator[np.arange(len(owner)), owner] = 1.0
            out = sums @ indicator
        return out

    total = per_event(prefix_values, run_start, run_len, run_event)
    count = per_event(prefix_present, run_start, run_len, run_event)
    var = count.copy()
    for rho, prefix, (ps, pn, pe) in zip(
        WINDOW_LAG_CORRELATIONS, prefix_pairs, pair_runs, strict=True
    ):
        var += 2.0 * rho * per_event(prefix, ps, pn, pe)
    has = count >= 1
    sd = np.sqrt(np.where(has, var, 1.0))
    z = np.where(has, total / sd, 0.0)
    m = has.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        t = np.where(m > 0, z.sum(axis=1) / np.sqrt(m), np.nan)
    return t, z, sd, has


def aggregate_enrichment(
    field: AggregateScoreField, events: Sequence[EventWindow]
) -> AggregateEnrichment:
    r"""Run the §6.6 event-aggregated test on one event set.

    Implements §6.6 as amended 2026-09-25 (fifth entry) and 2026-10-10. Two window rules, each
    summing an event's de-seasonalised scores over its scored windows and dividing by that sum's
    null standard deviation, ``sqrt(n + 2 sum_L rho_L p_L)`` for its ``n`` scored windows and
    ``p_L`` scored pairs ``L`` strides apart (:data:`WINDOW_LAG_CORRELATIONS`):

    - ``full``: every scored window that overlaps one of the event's registered windows;
    - ``central``: the grid window centred on the registered window holding the event's median
      registered second (:func:`median_second_window`, :func:`central_grid_position`; §5.3).

    Across the ``M`` events with a scored window under a rule, ``T = sum z_e / sqrt(M)``. The null
    recomputes both statistics with the event calendar shifted rigidly by every whole number of
    weeks around the span padded at its end with unscored days to whole weeks — all
    ``n_weeks - 1`` shifts, enumerated exactly — and the decision is ``p < 0.01`` on their
    single-step min-p (:func:`_minp_p_value`).

    An event with no scored window under a rule at a given position — at its own times, or where a
    shift puts it — is dropped there for that rule; a shift at which either rule has no event with a
    scored window leaves the null for both. A scored window over §4.2's null-trial bar on its own
    cells (:attr:`AggregateScoreField.over_null_bar`) is not read for the event, as an unscored
    window is not, at every position alike, so the null stays exact; the events and windows it
    leaves out at the events' own times are reported by rule (:attr:`AggregateRule.null_bar_event_ids`,
    :attr:`AggregateRule.null_bar_windows`; amendment 2026-12-08, twenty-seventh entry).

    Parameters
    ----------
    field
        From :func:`build_aggregate_score_field`.
    events
        The event set: one entry per registered window; entries sharing an ``event_id`` form one
        event. Use :func:`aggregate_event_arms` for the headline and its sensitivity arms.

    Returns
    -------
    AggregateEnrichment

    Raises
    ------
    ValueError
        If either rule has no event with a scored window at the events' own times, so its ``T`` is
        undefined (:func:`has_scored_event` tells the caller first).

    Notes
    -----
    The span is laid on a circle of ``n_weeks`` whole weeks; the padding days are unscored, so a
    shifted event over them loses those windows, and windows either side of the padding share no
    pair. With no padding the circle is the span itself, as the whole-day null's was
    (``docs/phase4_diagnostics.md`` 2026-09-20).

    References
    ----------
    - ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry, and 2026-10-10), §5.3,
      §6.8 item 5, §7.4 Outcome 13; ``docs/amendments.md`` 2026-09-25 (fifth entry), 2026-10-08
      (seventh entry) and 2026-10-10.
    - ``docs/phase4_diagnostics.md`` 2026-09-20 (the route and its power), 2026-09-23 (the
      exclusion), 2026-10-08 (the combined design and its weekday remedy), 2026-10-09 (min-p).
    - Lemercier, M., et al. (2025), arXiv:2511.08855 — label-free signature scores combined over
      groups of windows; Magnani, E., Sesia, M. & Solari, A. (2023), arXiv:2308.05534 — combining
      per-unit evidence from a label-free score. The route the owner commissioned the search for.
    - Westfall & Young (1993), for the min-p (:func:`_minp_p_value`); Phipson & Smyth (2010), for
      each p (:func:`_group_p_values`).
    """
    grouped = _group_event_windows(events)
    ids = sorted(grouped)
    full_sets = [_event_grid_indices(grouped[eid], field) for eid in ids]
    central_sets = [_central_indices(grouped[eid], field) for eid in ids]

    n_weeks = -(-field.n_days // SHIFT_DAYS)
    n_circle = n_weeks * SHIFT_DAYS * WINDOWS_PER_DAY
    offsets = np.arange(n_weeks, dtype=np.int64) * SHIFT_DAYS * WINDOWS_PER_DAY
    # §4.2's bar: a scored window over it is read as an unscored one is, at every offset.
    readable = field.readable
    values = np.zeros(n_circle)
    present = np.zeros(n_circle, dtype=bool)
    values[: field.n_grid_windows] = np.where(readable, field.values, 0.0)
    present[: field.n_grid_windows] = readable
    prefix_values = np.concatenate([[0.0], np.cumsum(values)])
    prefix_present = np.concatenate([[0], np.cumsum(present, dtype=np.int64)])
    prefix_pairs = tuple(
        np.concatenate([[0], np.cumsum(present & np.roll(present, -lag), dtype=np.int64)])
        for lag in range(1, len(WINDOW_LAG_CORRELATIONS) + 1)
    )
    prefixes = (prefix_values, prefix_present, prefix_pairs, offsets)
    t_full, z_full, sd_full, has_full = _rule_statistics(full_sets, *prefixes)
    t_cen, z_cen, sd_cen, has_cen = _rule_statistics(central_sets, *prefixes)

    if not (has_full[0].any() and has_cen[0].any()):
        raise ValueError(
            "a rule has no event with a scored window at the events' own times, so its T is "
            "undefined"
        )
    group = np.isfinite(t_full) & np.isfinite(t_cen)
    group[0] = True
    p_full = _group_p_values(t_full[group])
    p_cen = _group_p_values(t_cen[group])
    p = _minp_p_value(t_full[group], t_cen[group])

    over_bar = (
        np.zeros(field.n_grid_windows, dtype=bool)
        if field.over_null_bar is None
        else field.present & field.over_null_bar
    )

    def rule(
        t: npt.NDArray[np.float64],
        z: npt.NDArray[np.float64],
        sd: npt.NDArray[np.float64],
        has: npt.NDArray[np.bool_],
        p_rule: float,
        sets: list[npt.NDArray[np.int64]],
    ) -> AggregateRule:
        keep = has[0]
        left_out = [idx[over_bar[idx]] for idx in sets]
        return AggregateRule(
            statistic=float(t[0]),
            p_value=p_rule,
            n_events=int(keep.sum()),
            n_events_empty=int(keep.size - keep.sum()),
            event_ids=tuple(eid for eid, k in zip(ids, keep, strict=True) if k),
            event_z=z[0, keep],
            event_sd=sd[0, keep],
            null_statistics=t[1:][group[1:]],
            null_bar_event_ids=tuple(
                eid for eid, k, out in zip(ids, keep, left_out, strict=True) if out.size and not k
            ),
            null_bar_windows=tuple(
                (eid, _grid_start(field, int(w)).isoformat())
                for eid, out in zip(ids, left_out, strict=True)
                for w in out
            ),
        )

    return AggregateEnrichment(
        p_value=p,
        significant=p < AGGREGATE_P_THRESHOLD,
        full=rule(t_full, z_full, sd_full, has_full, float(p_full[0]), full_sets),
        central=rule(t_cen, z_cen, sd_cen, has_cen, float(p_cen[0]), central_sets),
        n_weeks=int(n_weeks),
        n_shifts=int(n_weeks - 1),
        n_shifts_without_statistic=int((~group[1:]).sum()),
        n_windows_scored=field.n_windows_scored,
        n_grid_windows=field.n_grid_windows,
    )


def _touches(windows: list[EventWindow], dates: frozenset[tuple[int, int]]) -> bool:
    """Whether any interval covers a UTC calendar date in ``dates`` (half-open at its end)."""
    one_ns = pd.Timedelta(1, "ns")
    for ew in windows:
        day = ew.start.tz_convert("UTC").normalize()
        last = (ew.end.tz_convert("UTC") - one_ns).normalize()
        while day <= last:
            if (day.month, day.day) in dates:
                return True
            day += pd.Timedelta(days=1)
    return False


def aggregate_event_arms(events: Sequence[EventWindow]) -> AggregateEventArms:
    """Split an event set into the §6.6 headline set and its two sensitivity arms.

    An event leaves a set whole — every one of its windows — if any of them touches an excluded UTC
    calendar date. The rule reads event dates only, never an outcome.

    Parameters
    ----------
    events
        One entry per registered window, as for :func:`aggregate_enrichment`.

    Returns
    -------
    AggregateEventArms

    References
    ----------
    - ``docs/pre_registration.md`` §6.6 (as amended 2026-09-25, fifth entry); Appendix A rows
      "Phase-4 headline event exclusion" and "Phase-4 sensitivity arms".
    - ``docs/preregistration_design_notes.md`` 2026-09-21 (why the recurring New-Year registrations
      are excluded) and 2026-09-25 (the date lists).
    """
    grouped = _group_event_windows(events)
    new_year = frozenset(NEW_YEAR_EXCLUSION_DATES)
    peace = frozenset(PEACE_DAY_EXCLUSION_DATES)
    drop_ny = {eid for eid, ws in grouped.items() if _touches(ws, new_year)}
    drop_peace = {eid for eid, ws in grouped.items() if _touches(ws, peace)}
    return AggregateEventArms(
        headline=tuple(e for e in events if e.event_id not in drop_ny),
        all_events=tuple(events),
        headline_minus_peace_day=tuple(e for e in events if e.event_id not in drop_ny | drop_peace),
    )


@dataclass(frozen=True)
class ReadOnceEvent:
    """An event an earlier event registers identically: its windows are read once, by the earlier.

    The first event in registry order keeps the windows; this one is reported and read nowhere in
    the arm (§4.2's read-once rule, the owner's decision of 2026-12-08, item 25 (a); for Phase 4's
    Include-ignoring arm, the owner's decision of 2026-12-09, item 2 (a)).
    """

    event_id: int
    #: The first event in registry order whose registered windows are this event's.
    read_by: int


def read_identical_windows_once(
    events: Sequence[EventWindow],
) -> tuple[tuple[EventWindow, ...], tuple[ReadOnceEvent, ...]]:
    """Read a window two events register identically once, by the first in registry order.

    §4.2's read-once rule (the owner's decision of 2026-12-08, item 25 (a), amendment 2026-12-08,
    sixteenth entry), as :func:`gcpsig.eventset.plan.plan_event_windows` applies it to the plan
    Phases 3 and 5, the null controls and the battery read: of two events whose registered windows
    are the same, the first in registry order (ascending id) keeps them and the other is reported
    and read nowhere. Phase 4 reads its calendar, not that plan, and the owner's decision of
    2026-12-09 (item 2 (a)) puts its arm with the Include column ignored, §6.6's sensitivity arm
    (iii), under the rule too: on the registered calendar #116 registers the whole UTC day of
    2002-09-11 that #115 registers, and the arm, which restores the rejected events, would read that
    day twice. Each event's registration is the set of its intervals, compared exactly; windows that
    only partly overlap are each kept.

    Parameters
    ----------
    events
        One entry per registered window, as for :func:`aggregate_enrichment`.

    Returns
    -------
    tuple
        The entries of the events kept, in the order given, and each event read through an earlier
        one, in registry order.

    References
    ----------
    - ``docs/pre_registration.md`` §4.2 and §6.6, sensitivity arm (iii); amendment 2026-12-08,
    sixteenth entry
      (``s1-amend-drafts-a``) and the owner's decisions of 2026-12-08 (item 25 (a)) and 2026-12-09
      (item 2 (a)).
    """
    grouped = _group_event_windows(events)
    first_with: dict[tuple[tuple[pd.Timestamp, pd.Timestamp], ...], int] = {}
    read_once: list[ReadOnceEvent] = []
    for eid in sorted(grouped):
        registration = tuple(sorted((w.start, w.end) for w in grouped[eid]))
        kept = first_with.setdefault(registration, eid)
        if kept != eid:
            read_once.append(ReadOnceEvent(event_id=eid, read_by=kept))
    dropped = {r.event_id for r in read_once}
    return tuple(e for e in events if e.event_id not in dropped), tuple(read_once)


# ------------------------------------------------------------------ structure across days (Outcome 5)

#: Day lags the cross-day structure statistic reads: one week.
STRUCTURE_MAX_LAG_DAYS: Final[int] = 7

#: The 99th percentile of the single-field statistic on a stationary field with the scan's geometry,
#: measured on the production score path over 2,000 fields (χ²₇'s is 18.48;
#: ``docs/phase4_diagnostics.md`` 2026-09-26). Outcome 5's criterion (§7.4, amendment 2026-09-26,
#: third entry), and the single-replicate band of §6.8.5 (a-iv).
STRUCTURE_Q_BAND: Final[float] = 18.42


def daily_means(field: AggregateScoreField) -> npt.NDArray[np.float64]:
    """Each day's mean de-seasonalised normal score over its scored windows; NaN if it has none."""
    values = np.where(field.present, field.values, 0.0).reshape(field.n_days, WINDOWS_PER_DAY)
    counts = field.present.reshape(field.n_days, WINDOWS_PER_DAY).sum(axis=1)
    out: npt.NDArray[np.float64] = np.full(field.n_days, np.nan)
    has = counts > 0
    out[has] = values[has].sum(axis=1) / counts[has]
    return out


def empty_days(field: AggregateScoreField) -> int:
    """Count the days with no scored window, which Q leaves out.

    :func:`daily_means` gives such a day no value; the count is reported beside Q (amendment
    2026-10-21, fourth entry).
    """
    per_day = field.present.reshape(field.n_days, WINDOWS_PER_DAY)
    return int(np.count_nonzero(~per_day.any(axis=1)))


def box_pierce(daily: npt.NDArray[np.float64], max_lag: int = STRUCTURE_MAX_LAG_DAYS) -> float:
    """Box–Pierce Q = D · Σ_{l=1..max_lag} r_l² of a daily series, days with no value left out.

    ``r_l`` is the lag-l autocorrelation about the series' mean, over the D days with a value. For
    independent days each ``r_l`` is noise of order 1/√D and Q is close to χ² on ``max_lag``
    degrees of freedom; days that resemble their neighbours — persistent structure — make Q large.

    A day with no value (NaN: :func:`daily_means` gives one to a day with no scored window) leaves
    every pair it is in out of its lag's sum, and each lag's *squared* correlation is scaled by the
    pairs a gap-free series of D days has, D − l, over the pairs present. Under independent days a
    lag sum over n pairs has variance n·σ⁴ whatever the gaps, so this keeps every ``r_l`` at its
    gap-free null variance: it is Parzen's (1963) pair-normalised autocorrelation weighted by its own
    pairs, the standardisation of Dunsmuir & Robinson (1981). Scaling the sum instead would square
    the factor and over-reject under gaps (0.073 against 18.42 at 30% of days missing at random, the
    ``scripts/`` round, chunk 2, lens 6, F1). With no day missing the factor is exactly 1, so Q is the
    classical statistic bit for bit, as the §6.8.5 and Outcome 5 bands were sized. Before this
    scaling, scattered missing days shrank each ``r_l`` by the share of pairs lost and so pushed Q
    toward "no structure": a stationary series' mean Q fell from 7.0 to 6.4 with 10% of its days
    missing at random, and a strong drift read Q = 0 with nine scattered days scored (amendment
    2026-10-21, fourth entry, corrected 2026-10-22; ``docs/phase4_diagnostics.md`` 2026-10-21, third
    entry).

    Raises
    ------
    ValueError
        If fewer than ``max_lag + 2`` days have a value, they do not vary, or no two valued days
        are a lag apart for some lag.

    References
    ----------
    Box, G. E. P. & Pierce, D. A. (1970). Distribution of residual autocorrelations in
    autoregressive-integrated moving average time series models. *JASA* 65, 1509–1526.

    Parzen, E. (1963). On spectral analysis with missing observations and amplitude modulation.
    *Sankhyā A* 25, 383–392.

    Dunsmuir, W. & Robinson, P. M. (1981). Asymptotic theory for time series containing missing and
    amplitude modulated observations. *Sankhyā A* 43, 260–281.
    """
    finite = np.isfinite(daily)
    d = int(finite.sum())
    if d < max_lag + 2:
        raise ValueError(f"{d} days with a value cannot carry {max_lag} lags")
    x = np.where(finite, daily - daily[finite].mean(), np.nan)
    denom = float(np.nansum(x * x))
    if denom == 0.0:
        raise ValueError("the daily series does not vary")
    q = 0.0
    for lag in range(1, max_lag + 1):
        products = x[lag:] * x[:-lag]
        pairs = int(np.count_nonzero(np.isfinite(products)))
        if pairs == 0:
            raise ValueError(f"no two days {lag} apart both have a value")
        q += ((d - lag) / pairs) * (float(np.nansum(products)) / denom) ** 2
    return d * q


def cross_day_structure(field: AggregateScoreField) -> float | None:
    """Outcome 5's statistic on a score field: Q over :data:`STRUCTURE_MAX_LAG_DAYS` day lags.

    ``None`` when too few days carry scores to read the lags — a span far shorter than any
    production run — or no two scored days are a lag apart. Days with no scored window are left
    out; :func:`empty_days` counts them.
    """
    try:
        return box_pierce(daily_means(field))
    except ValueError:
        return None


def seasonal_amplitude(field: AggregateScoreField) -> float:
    """Half the range of the fitted annual + semiannual harmonic, in normal-score units.

    The harmonic the de-seasonalisation removed, recovered as each scored day's mean of
    ``normal_scores - values``; reported with Outcome 5, which does not count it.
    """
    fitted = np.where(field.present, field.normal_scores - field.values, 0.0).reshape(
        field.n_days, WINDOWS_PER_DAY
    )
    counts = field.present.reshape(field.n_days, WINDOWS_PER_DAY).sum(axis=1)
    has = counts > 0
    if not has.any():
        return 0.0
    per_day = fitted[has].sum(axis=1) / counts[has]
    return float((per_day.max() - per_day.min()) / 2.0)
