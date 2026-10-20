"""The production Phase-4 aggregate reproduces the construction the synthetic measurements ran.

Why this exists
---------------
The event-aggregated test was measured through the frozen measurement scripts
(``study1_phase4_targeted_power.py`` for the normal scores, the geometry and the shift statistic;
``study1_phase4_seasonal_fixes.py`` for the harmonic de-seasonalisation) — jobs 1009608, 1010189
and 1011217, ``docs/phase4_diagnostics.md`` 2026-09-20, 2026-09-23 and 2026-09-25. The production
implementation, :func:`gcpsig.anomaly.enrichment.aggregate_enrichment`, was written afterwards from
the amended §6.6. The unit tests check it against a brute-force transcription of §6.6 on small
grids; they do not import ``scripts/``. This checks the other thing: that production computes the
*measured* construction, at production scale, on the real event calendar.

The comparison is made where the two must agree exactly — every window scored, as the measurements
ran — so any difference is a defect, not a design choice. The production rule for unscored windows
has no counterpart in the scripts and is measured separately (``scripts/study1_phase4_gapped_grid.py``).
For continuous scores the two normal-score routes coincide; they differ only in how exactly tied
scores are ordered, which a continuous field never produces.

Recorded in ``docs/phase4_diagnostics.md`` 2026-09-25 (second entry).

Usage::

    uv run python scripts/study1_phase4_aggregate_conformance.py CALENDAR_JSON [SEED]

Runs at
-------
``a22c843``, where it was written and run (``docs/phase4_diagnostics.md`` 2026-09-25, second
entry). From ``9efc527`` on, ``aggregate_enrichment``'s result has no ``statistic``,
``null_statistics``, ``n_events``, ``n_events_empty`` or ``n_shifts_without_events``, which it reads,
so it raises at HEAD. The construction it checks was replaced by amendment 2026-10-10, and
``study1_phase4_build_conformance.py`` checks the adopted one. The ``scripts/`` round, lens 1, K4.
"""

from __future__ import annotations

import sys
import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_seasonal_fixes as sea
import study1_phase4_targeted_power as base

from gcpsig.anomaly.enrichment import (
    EventWindow,
    aggregate_enrichment,
    build_aggregate_score_field,
)


def main() -> int:
    """Compare the two routes on one random complete score field and the given calendar."""
    calendar = base.load_calendar(Path(sys.argv[1]), check=False)
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 20260925
    scores = np.random.default_rng(seed).standard_normal(base.N_BLOCKS)
    epoch = pd.Timestamp(base.ARCHIVE_EPOCH)

    # the measured construction, through the frozen scripts
    t0 = time.time()
    g = base.normal_scores(scores)
    w = sea.deseason_harmonic(g[None, :])[0]
    shifts = base.NULL_SHIFTS["day"]
    if not np.array_equal(shifts, np.arange(1, base.ARCHIVE_DAYS)):
        raise SystemExit("FATAL: the scripts' day null is not the shifts 1 .. D - 1 in order")
    t_full, _ = base.set_statistics(w, base.build_geometry(calendar), np.concatenate([[0], shifts]))
    script_t, script_null = float(t_full[0]), t_full[1:]
    script_p = base._pvalue(script_t, script_null, 1)
    script_s = time.time() - t0

    # production
    t0 = time.time()
    frame = pd.DataFrame(
        {
            "window_start": pd.date_range(epoch, periods=base.N_BLOCKS, freq="300s"),
            "score": scores,
        }
    )
    events = [
        EventWindow(
            i,
            epoch + timedelta(seconds=int(s)),
            epoch + timedelta(seconds=int(t)),
        )
        for i, wins in enumerate(calendar)
        for s, t in wins
    ]
    field = build_aggregate_score_field(
        frame,
        start_date=epoch.to_pydatetime(),
        end_date=(epoch + timedelta(days=base.ARCHIVE_DAYS)).to_pydatetime(),
    )
    res = aggregate_enrichment(field, events)
    prod_s = time.time() - t0

    rel = abs(res.statistic - script_t) / abs(script_t)
    null_gap = float(np.max(np.abs(res.null_statistics - script_null)))
    print(
        f"calendar: {len(calendar)} events; grid {base.ARCHIVE_DAYS} days x 288 = {base.N_BLOCKS} windows"
    )
    print(
        f"T        scripts {script_t:+.15f}   production {res.statistic:+.15f}   rel diff {rel:.2e}"
    )
    print(
        f"null     {script_null.size} vs {res.null_statistics.size} shifts; worst absolute diff {null_gap:.2e}"
    )
    print(
        f"p        scripts {script_p}   production {res.p_value}   equal: {script_p == res.p_value}"
    )
    print(
        f"M        production {res.n_events}, empty {res.n_events_empty}, shifts without events {res.n_shifts_without_events}"
    )
    print(f"time     scripts {script_s:.1f} s, production {prod_s:.1f} s")
    ok = (
        rel < 1e-10
        and null_gap < 1e-10
        and script_p == res.p_value
        and res.null_statistics.size == script_null.size
        and res.n_events == len(calendar)
    )
    print("CONFORMS" if ok else "DIFFERS")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
