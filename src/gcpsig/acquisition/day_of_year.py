"""§6.6's day-of-year diagnostic: whether the window the headline removes carries archive structure.

Implements ``docs/pre_registration.md`` §6.6, "Also reported, deciding nothing — the real archive's
day-of-year structure" (amendment 2026-10-21, second entry): a label-free Phase-1 profile of the
archive by calendar date, pooled across the main set's years, giving the departure of 29 December –
4 January from the rest of the year in the units of the design measurements' fixed-date model,
against the tolerances those measurements set for the replaced test. The headline's exclusion of the
window is unconditional, so nothing here decides anything.

The construction
----------------
1. **A day's statistic.** For each UTC day of the span, the network z-series of the day
   (:meth:`gcpsig.paths.window.Window.network_z_series`, ``Z_net = Σ z / √N`` over the eggs that
   report, §4.2's unsynchronised eggs excluded as every Phases 3–5 reader excludes them), on the
   seconds at least one egg reports (:meth:`~gcpsig.paths.window.Window.reported_seconds`): the
   sum of ``Z_net²`` and the count of those seconds. Under the null ``Z_net`` has unit variance in
   every second.
2. **The window.** The days within three days of 1 January by calendar date, ``min(doy − 1,
   L − doy + 1) ≤ 3`` with ``L`` the year's length (:func:`in_new_year_window`): §6.6's headline
   exclusion, and the fixed-date model's days (``scripts/study1_phase4_seasonal_fixes.py``,
   ``extra_multiplier``).
3. **The departure.** ``V_W`` and ``V_R``, the pooled mean of ``Z_net²`` over the window's seconds
   and over every other second of the span (:data:`BASELINE`); ``r = V_W / V_R − 1``.
4. **Its units.** The fixed-date model multiplies a window day's per-second network variance by
   ``1 + s·A_W`` (the design measurements' model, cited below), so ``s = r / A_W``. The unit
   ``A_W`` is the caller's (``fixed_date_unit``), read from ``configs/registered.yaml``
   (the owner's decision, ``docs/preregistration_design_notes.md`` 2026-12-05, item 7). Its caller
   is Phase 1's day-of-year step, :func:`gcpsig.acquisition.phase1_run.day_of_year_diagnostic`,
   which reads it from K's file and writes the record the main-set outcome composer reads beside
   §6.6 (the owner's decision of 2026-12-06, ``docs/preregistration_design_notes.md`` fourth
   entry, item 1). The design scripts build it from GCP's published
   effect size (``A_W`` in ``scripts/study1_phase4_targeted_power.py``), which §7.8-D3 lets reach
   the real-data analysis only through the calibration outputs frozen in
   ``configs/registered.yaml``; this module holds no copy of it and imports nothing that reaches
   ``gcpsig.controls.anchor``.
5. **Its interval.** The delta method on the two ratio estimators, a day the independent unit
   (:data:`CLUSTER`): a day's seconds share its egg roster and any day-level structure, so the
   seconds are not independent draws.
6. **The reading** against each tolerance τ (:data:`TOLERANCES`): ``"within"`` when the 95%
   interval lies inside ``(−τ, τ)``, ``"beyond"`` when it lies wholly outside ``[−τ, τ]``,
   ``"unresolved"`` otherwise (:data:`READING`).

Also reported: each season's departure (the window around one 1 January against the same baseline)
and the calendar-date profile (:func:`calendar_profile`).

The three named constants are choices the binding documents do not settle; each is the owner's,
built as recommended and refusing any other value.

References
----------
- ``docs/pre_registration.md`` §6.6; ``docs/amendments.md`` 2026-10-21 (second entry).
- ``docs/phase4_diagnostics.md`` 2026-09-20 (the full rule's tolerance, below 0.3×) and 2026-09-23
  (the unrepaired all-events test's, below 0.1×).
- The registry entry ``s1-phase4-day-of-year-diagnostic``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import NormalDist
from typing import Final

import numpy as np

from gcpsig.paths.window import build_window

#: What the window is compared with; DECIDED 2026-12-05 by the owner, as recommended
#: (``docs/preregistration_design_notes.md`` 2026-12-05, item 5). Every other day of the span,
#: pooled, is built (the fixed-date model multiplies the window's days against all others). The alternative is the
#: flanking weeks only, which would not read slow seasonal structure as a New-Year departure but
#: rests the baseline on a few weeks a year. Any other value is refused.
BASELINE: Final[str] = "rest_of_span"

#: The interval's independent unit; DECIDED 2026-12-05 by the owner, as recommended
#: (``docs/preregistration_design_notes.md`` 2026-12-05, item 6). A day is built. Seconds would
#: under-cover under any day-level structure (shown in the tests); a year would leave 16 units for
#: the window.
CLUSTER: Final[str] = "day"

#: How the departure is read against a tolerance; DECIDED 2026-12-05 by the owner, as recommended
#: (``docs/preregistration_design_notes.md`` 2026-12-05, item 6): by its 95% interval, two-sided
#: (within, beyond or unresolved). The alternative is the point estimate alone, which reads noise
#: as a verdict.
READING: Final[str] = "interval_in_band"

#: The tolerances the design measurements set for the replaced test, in units of the fixed-date
#: model: ``docs/phase4_diagnostics.md`` 2026-09-20 (a fixed-date bump under the full rule, below
#: 0.3×) and 2026-09-23 (the unrepaired all-events test, below 0.1×). None was measured for the
#: adopted test.
TOLERANCES: Final[Mapping[str, float]] = {"full_rule_2026_09_20": 0.3, "all_events_2026_09_23": 0.1}

#: The window's reach either side of 1 January, in days (§6.6, "within three days of 1 January").
WINDOW_REACH_DAYS: Final[int] = 3

#: A UTC day's length in seconds: each day's window is built over it whole (leap seconds are
#: dropped by the cleaning, §4.1), so a day's statistic reads at most this many seconds.
_SECONDS_PER_DAY: Final[int] = 86_400
#: The two-sided 95% normal quantile, about 1.96, for the delta-method interval (:data:`READING`).
_Z95: Final[float] = NormalDist().inv_cdf(0.975)


def in_new_year_window(day: date) -> bool:
    """Return whether ``day`` lies within three days of 1 January by calendar date.

    29 December – 4 January in every year, leap years included: the distance is counted in days to
    the nearer 1 January, ``min(doy − 1, L − doy + 1)``.
    """
    doy = day.timetuple().tm_yday
    length = 366 if _is_leap(day.year) else 365
    return min(doy - 1, length - doy + 1) <= WINDOW_REACH_DAYS


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _season(day: date) -> int:
    """Return the year of the 1 January a window day is nearest."""
    return day.year + 1 if day.month == 12 else day.year


@dataclass(frozen=True)
class DayStatistic:
    """One UTC day's sum of squared network z over the seconds some egg reports."""

    day: date
    sum_sq: float
    n_seconds: int


def day_statistic(day: date, network_z: np.ndarray, reported: np.ndarray) -> DayStatistic:
    """Return the day's statistic from its network z-series and reported-second flags."""
    z = np.asarray(network_z, dtype=np.float64)
    mask = np.asarray(reported, dtype=bool)
    if z.shape != mask.shape or z.ndim != 1:
        raise ValueError(f"need two 1-D series of one length; got {z.shape} and {mask.shape}")
    kept = z[mask]
    return DayStatistic(day=day, sum_sq=float(np.dot(kept, kept)), n_seconds=int(kept.size))


def archive_day_statistics(
    processed_dir: Path, first: date, last: date
) -> tuple[DayStatistic, ...]:
    """Read each UTC day ``first`` to ``last`` of a cleaned archive into its statistic.

    Reads the trial values alone, through :func:`gcpsig.paths.window.build_window` with its
    default exclusion of §4.2's unsynchronised eggs; no event label is read. A day the archive
    does not hold has no reported second and a statistic of zero seconds.
    """
    if last < first:
        raise ValueError(f"the span ends ({last}) before it starts ({first})")
    out = []
    day = first
    while day <= last:
        start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        window = build_window(Path(processed_dir), start, _SECONDS_PER_DAY)
        out.append(day_statistic(day, window.network_z_series(), window.reported_seconds()))
        day += timedelta(days=1)
    return tuple(out)


@dataclass(frozen=True)
class _Pooled:
    variance: float
    #: The ratio estimator's variance, days the independent unit.
    variance_var: float
    n_days: int
    n_seconds: int


def _pooled(days: Sequence[DayStatistic]) -> _Pooled:
    if CLUSTER != "day":
        raise ValueError(f"the interval's unit is the day, not {CLUSTER!r}")
    s = np.array([d.sum_sq for d in days], dtype=np.float64)
    n = np.array([d.n_seconds for d in days], dtype=np.float64)
    total = float(n.sum())
    if total <= 0 or len(days) < 2:
        raise ValueError(
            "a side of the comparison holds fewer than two days with a reported second"
        )
    v = float(s.sum() / total)
    k = len(days)
    resid = s - v * n
    return _Pooled(
        variance=v,
        variance_var=float(k / (k - 1) * np.dot(resid, resid) / total**2),
        n_days=k,
        n_seconds=int(total),
    )


@dataclass(frozen=True)
class Departure:
    """The window's departure from the baseline, as a variance ratio and in fixed-date units."""

    #: ``V_W / V_R − 1``.
    ratio_departure: float
    ratio_interval: tuple[float, float]
    #: ``ratio_departure / fixed_date_unit``: the fixed-date model's ``s``.
    estimate: float
    interval: tuple[float, float]
    standard_error: float
    window_days: int
    window_seconds: int
    baseline_days: int
    baseline_seconds: int
    #: Per tolerance: ``"within"``, ``"beyond"`` or ``"unresolved"``.
    readings: Mapping[str, str]
    #: Per season (the year of its 1 January): that window's departure, in fixed-date units.
    by_season: Mapping[int, float]


def read_against(interval: tuple[float, float], tolerance: float) -> str:
    """Return the interval's reading against ``±tolerance``.

    Raises
    ------
    ValueError
        If :data:`READING` is not ``"interval_in_band"``, or the tolerance is not positive.
    """
    if READING != "interval_in_band":
        raise ValueError(f"the reading is the interval's, not {READING!r}")
    if not tolerance > 0:
        raise ValueError(f"a tolerance is positive; got {tolerance}")
    lo, hi = interval
    if -tolerance < lo and hi < tolerance:
        return "within"
    if lo > tolerance or hi < -tolerance:
        return "beyond"
    return "unresolved"


def new_year_departure(days: Iterable[DayStatistic], *, fixed_date_unit: float) -> Departure:
    """Return the departure of 29 December – 4 January from the rest of the span.

    Days with no reported second are left out of both sides.

    Raises
    ------
    ValueError
        If ``fixed_date_unit`` is not positive and finite, a side holds fewer than two days, or a
        named constant holds a value other than the one built.
    """
    if not (math.isfinite(fixed_date_unit) and fixed_date_unit > 0):
        raise ValueError(f"the fixed-date unit is positive; got {fixed_date_unit}")
    if BASELINE != "rest_of_span":
        raise ValueError(f"the baseline is the rest of the span, not {BASELINE!r}")
    held = [d for d in days if d.n_seconds > 0]
    window = [d for d in held if in_new_year_window(d.day)]
    rest = [d for d in held if not in_new_year_window(d.day)]
    w, b = _pooled(window), _pooled(rest)
    ratio = w.variance / b.variance
    se_ratio = ratio * math.sqrt(w.variance_var / w.variance**2 + b.variance_var / b.variance**2)
    r = ratio - 1.0
    r_interval = (r - _Z95 * se_ratio, r + _Z95 * se_ratio)
    s_interval = (r_interval[0] / fixed_date_unit, r_interval[1] / fixed_date_unit)
    seasons: dict[int, list[DayStatistic]] = {}
    for d in window:
        seasons.setdefault(_season(d.day), []).append(d)
    by_season = {
        season: (sum(d.sum_sq for d in ds) / sum(d.n_seconds for d in ds) / b.variance - 1.0)
        / fixed_date_unit
        for season, ds in sorted(seasons.items())
    }
    return Departure(
        ratio_departure=r,
        ratio_interval=r_interval,
        estimate=r / fixed_date_unit,
        interval=s_interval,
        standard_error=se_ratio / fixed_date_unit,
        window_days=w.n_days,
        window_seconds=w.n_seconds,
        baseline_days=b.n_days,
        baseline_seconds=b.n_seconds,
        readings={name: read_against(s_interval, tol) for name, tol in TOLERANCES.items()},
        by_season=by_season,
    )


def calendar_profile(days: Iterable[DayStatistic]) -> dict[tuple[int, int], tuple[float, int, int]]:
    """Return, per calendar date ``(month, day)``, the pooled mean ``Z_net²``, its seconds and days.

    The profile §6.6 names, pooled across the span's years; 29 February is its own date. Dates
    with no reported second are absent.
    """
    pooled: dict[tuple[int, int], list[float]] = {}
    for d in days:
        if d.n_seconds <= 0:
            continue
        cell = pooled.setdefault((d.day.month, d.day.day), [0.0, 0.0, 0.0])
        cell[0] += d.sum_sq
        cell[1] += d.n_seconds
        cell[2] += 1
    return {
        key: (total / count, int(count), int(n_days))
        for key, (total, count, n_days) in sorted(pooled.items())
    }


__all__ = [
    "BASELINE",
    "CLUSTER",
    "READING",
    "TOLERANCES",
    "WINDOW_REACH_DAYS",
    "DayStatistic",
    "Departure",
    "archive_day_statistics",
    "calendar_profile",
    "day_statistic",
    "in_new_year_window",
    "new_year_departure",
    "read_against",
]
