r"""Rank the registered calendar's weekday mix among its whole-day shifts: why ``weekly_1`` is not uniform.

Why this exists
---------------
The §6.8.5 production verdict (``docs/phase4_diagnostics.md`` 2026-10-07) passed every (a-ii) arm
at 0.01, but the ``weekly_1`` arm's p-values are far from uniform (K–S p ≈ 0): P(p < 0.05) = 0.060,
P(p < 0.10) = 0.139, mean 0.363, while its 0.01 tail sits at 0.0078. The whole-day shift null keeps
time of day but not day of week, so under a weekday profile in the score field the statistic at a
shift depends on how many of the shifted events' windows land on each weekday. This script ranks
the registered calendar's own weekday mix among all its shifts, which is where the p-value goes as
the profile's amplitude grows.

What it computes
----------------
For a day profile ``f`` (one value per weekday) the first-order proxy for the §6.6 statistic at
shift ``k`` is ``sum_e sqrt(n_e) * mean_w f(weekday(day_w + k))`` over the headline events ``e``, each
with ``n_e`` grid windows: the expectation of ``T`` (``aggregate_enrichment``: ``sum_e z_e / sqrt(M)``,
``z_e`` the event's window sum over its null SD) under a mean shift ``f`` in the window scores, up to
a positive constant. Its p over the ``n_days - 1`` circular whole-day shifts, computed exactly as
``_shift_p_value`` computes the test's, is the limit the test's p tends to as the profile's
amplitude grows against the noise. It is printed for the modelled weekend profile (raised and
lowered), for each weekday raised or lowered alone, and for Friday and Saturday raised or lowered
together. With ``--central`` it also ranks the *central* rule's mix: one window per event, the grid
window centred nearest the midpoint of its first registered window
(``phase4_enrichment_control.central_position``), weight 1 (added 2026-10-07, for the combined
design's measurement plan, ``docs/preregistration_design_notes.md`` 2026-10-07).

It is a proxy, not the test: it ignores the scored-window mask, the harmonic de-seasonalisation,
the per-event SD's lag terms and the kNN score's non-linear response. With ``--records`` it also
prints each (a-i)/(a-ii) arm's empirical p-value CDF from the production records, which is the
test itself. Nothing here reads GCP data: the calendar is the registered event calendar the
controls already read.

Usage::

    python scripts/study1_phase4_weekly_alignment.py --calendar C [--records DIR] [--central]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.anomaly.enrichment import WINDOWS_PER_DAY, aggregate_event_arms
from gcpsig.anomaly.scan import STRIDE_SECONDS, WINDOW_SECONDS
from gcpsig.controls.phase4_control_run import load_main_set_calendar, production_plan
from gcpsig.controls.phase4_fields import WEEKDAY_VALUE, WEEKEND_VALUE

_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_CDF_AT = (0.001, 0.005, 0.01, 0.02, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)


def event_window_days(
    calendar: Path,
) -> tuple[list[npt.NDArray[np.int64]], npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Return the headline events' window days, each grid day's weekday, and the start counts.

    The start counts are the headline events by the weekday of their earliest registered start,
    Monday first. They are read from the events' own times: a window overlapping an event can begin up
    to 600 s before it, so an event starting at 00:00 UTC has its first window on the day before.
    """
    grid = production_plan().grid
    start = pd.Timestamp(grid.start)
    head = aggregate_event_arms(load_main_set_calendar(calendar)).headline
    grouped = defaultdict(list)
    for ew in head:
        grouped[ew.event_id].append(ew)
    days = []
    first_starts = [min(ew.start for ew in grouped[eid]).weekday() for eid in sorted(grouped)]
    for eid in sorted(grouped):
        parts = []
        for ew in grouped[eid]:
            s = int((ew.start - start).total_seconds())
            t = int((ew.end - start).total_seconds())
            # As enrichment._event_grid_indices: window w overlaps [s, t) iff w*stride < t and
            # w*stride + window > s.
            lo = max(0, (s - WINDOW_SECONDS) // STRIDE_SECONDS + 1)
            hi = min(grid.n_windows - 1, (t - 1) // STRIDE_SECONDS)
            if lo <= hi:
                parts.append(np.arange(lo, hi + 1, dtype=np.int64))
        if parts:
            days.append(np.unique(np.concatenate(parts)) // WINDOWS_PER_DAY)
    weekday = np.array([(start + pd.Timedelta(days=d)).weekday() for d in range(grid.n_days)])
    return days, weekday, np.bincount(first_starts, minlength=7)


def central_window_days(calendar: Path) -> list[npt.NDArray[np.int64]]:
    """Return each headline event's central-rule window day, as a one-element array per event."""
    grid = production_plan().grid
    start = pd.Timestamp(grid.start)
    grouped = defaultdict(list)
    for ew in aggregate_event_arms(load_main_set_calendar(calendar)).headline:
        grouped[ew.event_id].append(ew)
    out = []
    for eid in sorted(grouped):
        first = grouped[eid][0]
        mid = (
            int((first.start - start).total_seconds()) + int((first.end - start).total_seconds())
        ) // 2
        w = min(grid.n_windows - 1, max(0, round((mid - WINDOW_SECONDS / 2) / STRIDE_SECONDS)))
        out.append(np.array([w // WINDOWS_PER_DAY], dtype=np.int64))
    return out


def limit_p(
    days: list[npt.NDArray[np.int64]],
    weekday: npt.NDArray[np.int64],
    profile: npt.NDArray[np.float64],
) -> float:
    """Return the proxy statistic's shift p for a weekday profile: ``(1 + #{null >= obs}) / n_days``."""
    n_days = weekday.size
    f = profile[weekday]
    k = np.arange(n_days)
    stat = np.zeros(n_days)
    for d in days:
        stat += np.sqrt(d.size) * f[(d[None, :] + k[:, None]) % n_days].mean(axis=1)
    return float((1 + np.count_nonzero(stat[1:] >= stat[0])) / n_days)


def _profiles() -> list[tuple[str, npt.NDArray[np.float64]]]:
    weekend = np.where(np.arange(7) >= 5, WEEKEND_VALUE, WEEKDAY_VALUE).astype(np.float64)
    out = [("weekend (the model's)", weekend)]
    out += [(f"{d} alone", (np.arange(7) == j).astype(np.float64)) for j, d in enumerate(_DAYS)]
    out.append(("Fri+Sat together", np.isin(np.arange(7), (4, 5)).astype(np.float64)))
    return out


def main() -> int:
    """Print the limit p for each profile, and the records' p-value CDFs if given."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--calendar", required=True)
    ap.add_argument("--records", default=None)
    ap.add_argument("--central", action="store_true", help="also rank the central rule's mix")
    args = ap.parse_args()
    days, weekday, starts = event_window_days(Path(args.calendar))
    print(f"headline events: {len(days)}; start weekday Mon..Sun: {starts.tolist()}")
    rules = [("full", days)]
    if args.central:
        rules.append(("central", central_window_days(Path(args.calendar))))
    for rule, rule_days in rules:
        print(f"-- {rule} rule --")
        for name, prof in _profiles():
            up, down = limit_p(rule_days, weekday, prof), limit_p(rule_days, weekday, -prof)
            print(f"{name}: raised {up:.4f}, lowered {down:.4f}")
    if args.records:
        print("arm".ljust(22) + "".join(f"{q:>8}" for q in _CDF_AT) + "    mean")
        for path in sorted(Path(args.records).glob("type_i_*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            p = np.asarray(doc["values"], dtype=np.float64)
            cdf = "".join(f"{np.mean(p < q):8.4f}" for q in _CDF_AT)
            print(f"{doc['task']['label']:<22}{cdf}  {p.mean():.3f}  (n={p.size})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
