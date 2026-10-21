r"""Measure Phase 4's combined design, `full` + `central` under one decision, with weekday remedies.

Why this exists
---------------
The measurement plan approved by the project lead on 2026-10-07
(``docs/preregistration_design_notes.md`` 2026-10-07): M1, the exactness checks, and M2, Type-I at
score level. Two findings prompted it (``docs/phase4_diagnostics.md`` 2026-10-07, second and third
entries). §6.6's whole-day-shift null is protected against the modelled weekend shape only. And adding
the `central` rule to `full` as one decision buys about 60 points of power against a concentrated effect
for about 4 against a spread one. M3, power at GCP scale, is ``study1_phase4_combined_power.py``, which
imports this file's engine.

What it runs
------------
Each replicate is §6.8.5 (a)'s score-level replicate as ``phase4_type_i_block`` drew it until 2026-10-21,
on the streams now recorded as ``DESIGN_MEASUREMENT_STREAMS`` (the control's arms draw fresh ones since
amendment 2026-10-21): the null substrate field,
the production gaps and, for a structured arm, the fitted structure response. It is read under
**12 configurations**, rule × de-seasonalisation × null:

- rule: ``full`` (every scored window overlapping a registered window, as §6.6 now); ``central`` (each
  registered window's central 900-s grid window, ``central_position`` applied per registered window,
  standardised as ``full`` standardises, decision D2 (b)); ``minp`` (the exact single-step min-p over the
  shift group of the two, decision D1);
- de-seasonalisation: ``H``, the annual + semiannual harmonic (§6.6); ``HW``, the same OLS on day means
  plus six day-of-week indicators;
- null: ``D``, all whole-day circular shifts (§6.6); ``W``, whole-week shifts on the grid padded with
  unscored days to a whole number of weeks, so every shift keeps the weekday.

``full`` · H · D is the adopted test and is computed by production code
(``build_aggregate_score_field``, ``aggregate_enrichment``). The rest run on an engine that mirrors
``aggregate_enrichment`` operation for operation (``_runs``, ``_circular_run_sums``,
``WINDOW_LAG_CORRELATIONS``) on any circle and offsets. An event with no scored window at a position is
dropped there, for both rules (decision D2'). Outcome 5's Q (``cross_day_structure`` on the H field) is
recorded on every replicate.

The 20 arms: the eight registered (a) arms on the streams those arms drew until 2026-10-21, and nine weekday arms on
``weekly_1``'s streams at the weekend shape's size (zero mean, SD √0.4 in A_W units): Tuesday low,
Friday high and Friday + Saturday high at 1×, and Tuesday low and Friday + Saturday high at 0.1×,
0.2× and 0.3×. Three more, from the plan of 2026-10-08, carry weekday-locked structure that is not a
weekday-mean profile, also on ``weekly_1``'s streams: the modelled bursts, every one starting on a
Friday or Saturday; and the modelled 24-h cosine on Fridays and Saturdays only, or on Sunday to Thursday
only.

Checks (M1): ``check`` compares the engine with production and with brute-force loops on a small grid,
and shows each comparison able to fail. Every ``run`` task re-checks the engine against production on
its first replicates, and, where a production record exists for the arm, reproduces it bit for bit.

Usage::

    python scripts/study1_phase4_combined_design.py check
    python scripts/study1_phase4_combined_design.py run --arm A --calendar C --response R \
        --first F --count N --workers W --out FILE [--control RECORD]
    python scripts/study1_phase4_combined_design.py summarise FILE...

Runs at
-------
``0bcd8a7``, the clone M2 ran its 17 arms from; its ``src/`` and this script are as at ``6f1a0da``.
M2b's three weekday-locked arms (``fri_sat_bursts_1``, ``fri_sat_diurnal_1``, ``sun_thu_diurnal_1``;
2026-10-08, second entry) ran at ``91d953f``, with this script as at ``501552a``, the version M4 and
the build's conformance import. From
``9efc527`` on, ``aggregate_enrichment`` returns the adopted test's result, which has no
``statistic``, ``null_statistics`` or ``n_shifts_without_events``. So ``read_field`` (every
replicate of ``run``) and ``check`` raise at HEAD. ``_scores`` still runs: M4 and the build's
conformance import it, and it draws the streams M2 recorded (``DESIGN_MEASUREMENT_STREAMS``,
amendment 2026-10-21). The ``scripts/`` round, lens 1, K4.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import socket
import subprocess
import time
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from gcpsig.anomaly.enrichment import (
    WINDOW_LAG_CORRELATIONS,
    WINDOWS_PER_DAY,
    AggregateScoreField,
    EventWindow,
    _circular_run_sums,
    _event_grid_indices,
    _group_event_windows,
    _harmonic_design,
    _runs,
    aggregate_enrichment,
    build_aggregate_score_field,
    cross_day_structure,
)
from gcpsig.controls.phase4_control_run import load_main_set_calendar, plan_record, production_plan
from gcpsig.controls.phase4_fields import (
    A_W,
    BURST_MEAN_SECONDS,
    BURST_RATE_PER_DAY,
    SECONDS_PER_DAY,
    STRUCTURED_MODELS,
    ControlGrid,
    RealisedStructure,
    StructureCovariates,
    StructureModel,
    StructureResponse,
    _diurnal_window_mean,
    _draw_bursts,
    _window_day_mean,
    covariates_from,
    null_substrate_scores,
    production_keep_mask,
    score_frame,
    structure_covariates,
    structured_scores,
)
from gcpsig.controls.runners.phase4_enrichment_control import (
    DESIGN_MEASUREMENT_STREAMS,
    TYPE_I_ARM_SIZE,
    _headline,
    binomial_fail_at,
    central_position,
    events_digest,
)

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
B = npt.NDArray[np.bool_]

RULES: Final[tuple[str, ...]] = ("full", "central", "minp")
DESEASON: Final[tuple[str, ...]] = ("H", "HW")
NULLS: Final[tuple[str, ...]] = ("D", "W")
CONFIGS: Final[tuple[str, ...]] = tuple(
    f"{r}.{d}.{n}" for d in DESEASON for n in NULLS for r in RULES
)
ALPHA: Final[float] = 0.01
Q_BAND: Final[float] = 18.42
CHECK_REPLICATES: Final[int] = 2

#: The weekday profiles, Monday first, in units of A_W: zero mean over the week and SD √0.4, the
#: modelled weekend shape's. Tuesday low and Friday high match ``study1_phase4_weekday_profiles.py``
#: bit for bit; Friday + Saturday high is that shape moved one day earlier (+1.0, −0.4).
_DAY = np.arange(7)


def _moved(days: tuple[int, ...], sign: float) -> F64:
    k = 7.0 * math.sqrt(0.4 / (len(days) * (7 - len(days))))
    ind = np.isin(_DAY, days).astype(np.float64)
    if len(days) == 1:
        # the 1017375 form: k (1/7 - 1[day]) and k (1[day] - 1/7), with k = 7 sqrt(0.4/6)
        return k * (1.0 / 7.0 - ind) if sign < 0 else k * (ind - 1.0 / 7.0)
    return sign * k * (ind - len(days) / 7.0)


PROFILES: Final[dict[str, F64]] = {
    "tuesday_low": _moved((1,), -1.0),
    "friday_high": _moved((4,), +1.0),
    "fri_sat_high": _moved((4, 5), +1.0),
}

#: Weekday-locked structure that is not a weekday-mean profile (plan of 2026-10-08,
#: ``docs/preregistration_design_notes.md``): the modelled burst process with every burst starting on
#: a Friday or Saturday, and the modelled 24-h cosine on Fridays and Saturdays only, or on Sunday to
#: Thursday only (its exact complement). HW removes their weekday means and leaves the rest; W is
#: invariant to them by construction. Friday + Saturday is the pair the headline calendar
#: over-represents most (35.6% of events start on one, against 2/7).
FRI_SAT: Final[tuple[int, ...]] = (4, 5)
SUN_THU: Final[tuple[int, ...]] = (6, 0, 1, 2, 3)
LOCKED: Final[dict[str, tuple[str, tuple[int, ...]]]] = {
    "fri_sat_bursts": ("bursts", FRI_SAT),
    "fri_sat_diurnal": ("diurnal", FRI_SAT),
    "sun_thu_diurnal": ("diurnal", SUN_THU),
}

#: arm -> (stream, structure model or None, weekday profile or None, amplitude)
ARMS: Final[dict[str, tuple[str, StructureModel | None, str | None, float]]] = {
    "null_substrate": ("null_substrate", None, None, 0.0),
    **{m.label: (m.label, m, None, 0.0) for m in STRUCTURED_MODELS},
    "tuesday_low_1": ("weekly_1", None, "tuesday_low", 1.0),
    "friday_high_1": ("weekly_1", None, "friday_high", 1.0),
    "fri_sat_high_1": ("weekly_1", None, "fri_sat_high", 1.0),
    **{
        f"{name}_{amp:g}": ("weekly_1", None, name, amp)
        for name in ("tuesday_low", "fri_sat_high")
        for amp in (0.1, 0.2, 0.3)
    },
    **{f"{name}_1": ("weekly_1", None, name, 1.0) for name in LOCKED},
}


# ------------------------------------------------------------------------------- event sets


def full_sets(events: Sequence[EventWindow], start: datetime, n_grid: int) -> tuple[I64, ...]:
    """Each event's grid positions under the `full` rule, as ``aggregate_enrichment`` forms them."""
    proxy = SimpleNamespace(start=pd.Timestamp(start), n_grid_windows=n_grid)
    grouped = _group_event_windows(events)
    return tuple(_event_grid_indices(grouped[eid], proxy) for eid in sorted(grouped))  # type: ignore[arg-type]


def central_sets(events: Sequence[EventWindow], grid: ControlGrid) -> tuple[I64, ...]:
    """Each event's central windows: one per registered window, ``central_position`` of it (D2 (b))."""
    grouped = _group_event_windows(events)
    return tuple(
        np.unique(np.array([central_position(grid, [ew]) for ew in grouped[eid]], dtype=np.int64))
        for eid in sorted(grouped)
    )


def central_first_sets(events: Sequence[EventWindow], grid: ControlGrid) -> tuple[I64, ...]:
    """Return the first registered window's central window only (D2 (a)), for M3's control."""
    grouped = _group_event_windows(events)
    return tuple(
        np.array([central_position(grid, grouped[eid])], dtype=np.int64) for eid in sorted(grouped)
    )


# ------------------------------------------------------------------------------- the engine


class Circle:
    """A score field laid on a circle of ``n_circle`` grid positions, padded with unscored ones."""

    def __init__(self, values: F64, present: B, n_circle: int) -> None:
        if n_circle < values.size:
            raise ValueError("the circle must hold the field")
        v = np.zeros(n_circle)
        p = np.zeros(n_circle, dtype=bool)
        v[: values.size] = values
        p[: present.size] = present
        self.n = n_circle
        self.prefix_values = np.concatenate([[0.0], np.cumsum(v)])
        self.prefix_present = np.concatenate([[0], np.cumsum(p, dtype=np.int64)])
        self.prefix_pairs = tuple(
            np.concatenate([[0], np.cumsum(p & np.roll(p, -lag), dtype=np.int64)])
            for lag in range(1, len(WINDOW_LAG_CORRELATIONS) + 1)
        )


def shift_statistics(
    circle: Circle,
    sets: Sequence[I64],
    offsets: I64,
    rho: Sequence[float] = WINDOW_LAG_CORRELATIONS,
) -> F64:
    """T at every offset (in grid positions), mirroring ``aggregate_enrichment``'s arithmetic.

    ``NaN`` where no event has a scored window. ``rho`` is a parameter only so ``check`` can show the
    comparison with production able to fail.
    """
    n_ev = len(sets)
    run_start: list[I64] = []
    run_len: list[I64] = []
    run_event: list[int] = []
    pair_runs: list[tuple[list[I64], list[I64], list[int]]] = [([], [], []) for _ in rho]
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

    def per_event(prefix: Any, starts: list[I64], lengths: list[I64], owner: list[int]) -> F64:
        out = np.zeros((offsets.size, n_ev))
        if owner:
            sums = _circular_run_sums(
                prefix, np.concatenate(starts), np.concatenate(lengths), offsets
            )
            indicator = np.zeros((len(owner), n_ev))
            indicator[np.arange(len(owner)), owner] = 1.0
            out = sums @ indicator
        return out

    total = per_event(circle.prefix_values, run_start, run_len, run_event)
    count = per_event(circle.prefix_present, run_start, run_len, run_event)
    var = count.copy()
    for r, prefix, (ps, pn, pe) in zip(rho, circle.prefix_pairs, pair_runs, strict=True):
        var += 2.0 * r * per_event(prefix, ps, pn, pe)
    has = count >= 1
    sd = np.sqrt(np.where(has, var, 1.0))
    z = np.where(has, total / sd, 0.0)
    m = has.sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        t: F64 = np.where(m > 0, z.sum(axis=1) / np.sqrt(m), np.nan)
    return t


def shift_p(t: F64) -> F64:
    """Each shift's p within the group: ``#{j : T_j >= T_k} / G``; entry 0 is §6.6's p."""
    if not np.all(np.isfinite(t)):
        raise ValueError("a shift has no statistic; the group is not complete")
    ordered = np.sort(t)
    ge = t.size - np.searchsorted(ordered, t, side="left")
    out: F64 = ge / t.size
    return out


def minp_p(t_full: F64, t_central: F64) -> float:
    """Return the single-step min-p over the shift group (Westfall & Young 1993), ties counted against.

    References
    ----------
    - Westfall, P. H. & Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley, §2.6.
    """
    m = np.minimum(shift_p(t_full), shift_p(t_central))
    return float(np.count_nonzero(m <= m[0]) / m.size)


def day_offsets(n_days: int) -> I64:
    """Whole-day shifts 0 .. n_days - 1, in grid positions; 0 is the registered calendar."""
    return np.arange(n_days, dtype=np.int64) * WINDOWS_PER_DAY


def week_circle(n_days: int) -> tuple[int, I64]:
    """Return the padded circle (whole weeks) and its whole-week shifts, in grid positions."""
    weeks = -(-n_days // 7)
    return weeks * 7 * WINDOWS_PER_DAY, np.arange(weeks, dtype=np.int64) * 7 * WINDOWS_PER_DAY


# ------------------------------------------------------------------------------- de-seasonalisation


def _design(days: I64, weekday0: int, weekday_terms: bool) -> F64:
    x = _harmonic_design(days)
    if not weekday_terms:
        return x
    wd = (weekday0 + days) % 7
    return np.column_stack([x] + [(wd == j).astype(np.float64) for j in range(1, 7)])


def reseasoned_field(f: AggregateScoreField, weekday_terms: bool) -> AggregateScoreField:
    """Return the field with its normal scores de-seasonalised by H (``weekday_terms`` False) or HW.

    The same OLS on day means as ``enrichment._deseasonalise``, with six day-of-week indicators added
    for HW. With ``weekday_terms`` False it reproduces production's field to rounding (``check``): the
    day sums run in grid order here and in ranking order there, a difference of about one ULP. The
    H configurations read production's own field, so only HW goes through this function.
    """
    idx = np.flatnonzero(f.present)
    normal = f.normal_scores[idx]
    day = idx // WINDOWS_PER_DAY
    counts = np.bincount(day, minlength=f.n_days)
    sums = np.bincount(day, weights=normal, minlength=f.n_days)
    days = np.flatnonzero(counts)
    wd0 = f.start.weekday()
    beta, *_ = np.linalg.lstsq(
        _design(days, wd0, weekday_terms), sums[days] / counts[days], rcond=None
    )
    fitted = _design(np.arange(f.n_days, dtype=np.int64), wd0, weekday_terms) @ beta
    values = np.zeros(f.values.size)
    values[idx] = normal - fitted[day]
    present = f.present
    pairs = tuple(
        np.concatenate([[0], np.cumsum(present & np.roll(present, -lag), dtype=np.int64)])
        for lag in range(1, len(WINDOW_LAG_CORRELATIONS) + 1)
    )
    return AggregateScoreField(
        start=f.start,
        n_days=f.n_days,
        normal_scores=f.normal_scores,
        values=values,
        present=present,
        n_windows_scored=f.n_windows_scored,
        _prefix_values=np.concatenate([[0.0], np.cumsum(values)]),
        _prefix_present=f._prefix_present,
        _prefix_pairs=pairs,
    )


# ------------------------------------------------------------------------------- one replicate

_CTX: dict[str, Any] = {}


def read_field(
    f: AggregateScoreField,
    headline: Sequence[EventWindow],
    fsets: Sequence[I64],
    csets: Sequence[I64],
    off_d: I64,
    n_week: int,
    off_w: I64,
) -> tuple[F64, float, float]:
    """Return one field's six p-values (rule × null), and production's p and T."""
    prod = aggregate_enrichment(f, headline)
    if prod.n_shifts_without_events:
        raise ValueError("a whole-day shift left no event a scored window")
    t_full_d = np.concatenate([[prod.statistic], prod.null_statistics])
    circle_d = Circle(f.values, f.present, f.n_grid_windows)
    t_cen_d = shift_statistics(circle_d, csets, off_d)
    circle_w = Circle(f.values, f.present, n_week)
    t_full_w = shift_statistics(circle_w, fsets, off_w)
    t_cen_w = shift_statistics(circle_w, csets, off_w)
    p = np.array(
        [
            prod.p_value,
            shift_p(t_cen_d)[0],
            minp_p(t_full_d, t_cen_d),
            shift_p(t_full_w)[0],
            shift_p(t_cen_w)[0],
            minp_p(t_full_w, t_cen_w),
        ]
    )
    return p, prod.p_value, prod.statistic


def _rng(seed: int, stream: str, replicate: int) -> np.random.Generator:
    """M2's and M4's draws: the streams the control's (a-i)/(a-ii) arms used until 2026-10-21.

    They were the control's own ``_rng``, so the gate re-read the replicates this design was
    chosen on; the control's arms now draw fresh streams, and these stay as recorded, so the fields
    drawn are the recorded ones. The script as a whole reproduces its records only at the commits
    its "Runs at" names (amendment 2026-10-21; the ``scripts/`` round, lens 1, K1, and lens 2, C1).
    """
    return np.random.default_rng([seed, DESIGN_MEASUREMENT_STREAMS[stream], replicate])


def _scores(arm: str, r: int) -> tuple[F64, B]:
    plan, grid = _CTX["plan"], _CTX["plan"].grid
    stream, model, prof, _amp = ARMS[arm]
    rng = _rng(plan.seed, stream, r)
    scores = null_substrate_scores(grid.n_windows, rng)
    keep = production_keep_mask(grid.n_windows, rng)
    if model is not None:
        scores = structured_scores(scores, structure_covariates(grid, model, rng), _CTX["response"])
    elif prof is not None:
        cov = _CTX["weekday_cov"]
        if (
            cov is None
        ):  # locked bursts: drawn per replicate, after the keep mask, on the arm's stream
            cov = locked_burst_covariates(grid, LOCKED[prof][1], rng)
        scores = structured_scores(scores, cov, _CTX["response"])
    return scores, keep


def _one(job: tuple[str, int, bool]) -> tuple[int, list[float], float, float, float]:
    """One replicate: 12 p-values (CONFIGS order), Q, production's p, and the engine check's gap."""
    arm, r, check = job
    grid = _CTX["plan"].grid
    scores, keep = _scores(arm, r)
    fh = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    fhw = reseasoned_field(fh, weekday_terms=True)
    args = (
        _CTX["headline"],
        _CTX["full"],
        _CTX["central"],
        _CTX["off_d"],
        _CTX["n_week"],
        _CTX["off_w"],
    )
    p_h, prod_p, _ = read_field(fh, *args)
    p_hw, _, _ = read_field(fhw, *args)
    gap = math.nan
    if check:
        prod = aggregate_enrichment(fh, _CTX["headline"])
        t_engine = shift_statistics(
            Circle(fh.values, fh.present, fh.n_grid_windows), _CTX["full"], _CTX["off_d"]
        )
        t_prod = np.concatenate([[prod.statistic], prod.null_statistics])
        gap = float(np.max(np.abs(t_engine - t_prod)))
        if gap > 1e-12 or shift_p(t_engine)[0] != prod.p_value:
            raise SystemExit(f"FATAL: the engine disagrees with production on replicate {r}: {gap}")
    p = np.concatenate([p_h[:3], p_h[3:], p_hw[:3], p_hw[3:]])
    q = cross_day_structure(fh)
    return r, p.tolist(), float("nan") if q is None else float(q), prod_p, gap


# ------------------------------------------------------------------------------- run


def _git_head() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


def weekday_covariates(grid: ControlGrid, profile: F64, amp: float) -> StructureCovariates:
    """Return a weekday profile's per-window covariates, as ``realise_structure`` would build them."""
    weekday = np.array([(grid.start + timedelta(days=d)).weekday() for d in range(grid.n_days)])
    var_day = 1.0 + amp * A_W * profile[weekday]
    zeros = np.zeros(grid.n_days)
    none = np.empty(0, dtype=np.int64)
    return covariates_from(RealisedStructure(grid, var_day, zeros, zeros, 0.0, none, none))


def locked_bursts(
    grid: ControlGrid, days: tuple[int, ...], rng: np.random.Generator
) -> tuple[I64, I64]:
    """Burst intervals as ``_draw_bursts`` draws them, every burst starting on one of ``days``.

    The count is Poisson at one per 30 days over the whole span and each duration is exponential with
    mean 6 h, clipped to the span, as in the modelled process. Only the start is restricted: a day drawn
    uniformly from the span's days that fall on ``days`` (Monday 0), then a second uniformly within
    it. The span holds as many bursts as under the modelled process, on fewer days.
    """
    horizon = grid.n_days * SECONDS_PER_DAY
    weekday = (grid.start.weekday() + np.arange(grid.n_days)) % 7
    eligible = np.flatnonzero(np.isin(weekday, days))
    n = int(rng.poisson(grid.n_days * BURST_RATE_PER_DAY))
    day = rng.choice(eligible, size=n)
    starts = np.sort(day * SECONDS_PER_DAY + rng.integers(0, SECONDS_PER_DAY, size=n))
    durations = rng.exponential(BURST_MEAN_SECONDS, size=n).astype(np.int64) + 1
    return starts.astype(np.int64), np.minimum(starts + durations, horizon).astype(np.int64)


def locked_burst_covariates(
    grid: ControlGrid, days: tuple[int, ...], rng: np.random.Generator
) -> StructureCovariates:
    """Return one draw of :func:`locked_bursts` as covariates, through production's ``covariates_from``."""
    starts, ends = locked_bursts(grid, days, rng)
    ones = np.ones(grid.n_days)
    zeros = np.zeros(grid.n_days)
    return covariates_from(RealisedStructure(grid, ones, zeros, zeros, 0.0, starts, ends))


def locked_diurnal_covariates(
    grid: ControlGrid, days: tuple[int, ...], amp: float
) -> StructureCovariates:
    """Return the modelled 24-h cosine at ``amp`` (``diurnal_1``'s at 1) on windows starting on ``days``.

    The arithmetic of ``covariates_from``'s diurnal term, with a day mask: a window takes the cosine
    when the day it starts on is one of ``days`` (Monday 0). Elsewhere its covariates are zero.
    """
    n = grid.n_windows
    on = np.isin((grid.start.weekday() + np.arange(n) // WINDOWS_PER_DAY) % 7, days)
    var_w = _window_day_mean(np.ones(grid.n_days)) * (
        1.0 + amp * A_W * _diurnal_window_mean(n) * on
    )
    zeros = np.zeros(n)
    return StructureCovariates(variance=(var_w - 1.0) / A_W, mean=zeros, lag=zeros)


def fixed_covariates(grid: ControlGrid, prof: str, amp: float) -> StructureCovariates | None:
    """Return a weekday arm's covariates when they are fixed; ``None`` for locked bursts (drawn per replicate)."""
    if prof in PROFILES:
        return weekday_covariates(grid, PROFILES[prof], amp)
    kind, days = LOCKED[prof]
    return locked_diurnal_covariates(grid, days, amp) if kind == "diurnal" else None


def cmd_run(args: argparse.Namespace) -> int:
    """Run one arm's replicate range under every configuration and write its record."""
    if args.arm not in ARMS:
        raise SystemExit(f"FATAL: unknown arm {args.arm!r}")
    plan = production_plan()
    grid = plan.grid
    events = load_main_set_calendar(Path(args.calendar))
    doc = json.loads(Path(args.response).read_text(encoding="utf-8"))
    if doc["plan"] != plan_record(plan):
        raise SystemExit(f"FATAL: {args.response} was fitted under another plan")
    headline = _headline(events)
    _stream, _model, prof, amp = ARMS[args.arm]
    n_week, off_w = week_circle(grid.n_days)
    _CTX.update(
        plan=plan,
        response=StructureResponse(**doc["response"]),
        headline=headline,
        full=full_sets(headline, grid.start, grid.n_windows),
        central=central_sets(headline, grid),
        off_d=day_offsets(grid.n_days),
        n_week=n_week,
        off_w=off_w,
        weekday_cov=None if prof is None else fixed_covariates(grid, prof, amp),
    )
    reps = list(range(args.first, args.first + args.count))
    jobs = [(args.arm, r, i < CHECK_REPLICATES) for i, r in enumerate(reps)]
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    if args.workers > 1:
        with mp.get_context("fork").Pool(args.workers) as pool:
            res = pool.map(_one, jobs, chunksize=1)
    else:
        res = [_one(j) for j in jobs]
    res.sort()
    control: dict[str, Any] = {"record": None}
    if args.control:
        rec = json.loads(Path(args.control).read_text(encoding="utf-8"))
        ref = np.asarray(rec["values"][args.first : args.first + args.count])
        mine = np.asarray([x[3] for x in res])
        n = min(ref.size, mine.size, 12)
        same = int(np.sum(ref[:n] == mine[:n]))
        control = {"record": args.control, "compared": n, "identical": same}
        print(f"control against {args.control}: {same} of {n} identical")
        if same != n or n == 0:
            raise SystemExit("FATAL: full · H · D does not reproduce the production record")
    out = {
        "arm": args.arm,
        "first": args.first,
        "count": args.count,
        "configs": list(CONFIGS),
        "p": [x[1] for x in res],
        "q": [x[2] for x in res],
        "engine_gap": [x[4] for x in res if not math.isnan(x[4])],
        "control": control,
        "central_definition": "each registered window (D2 (b))",
        "n_week_circle": n_week,
        "plan": plan_record(plan),
        "events_sha256": events_digest(events),
        "response": doc["response"],
        "provenance": {
            "git_head": _git_head(),
            "host": socket.gethostname(),
            "started": started.isoformat(),
            "wall_s": time.perf_counter() - t0,
            "workers": args.workers,
        },
    }
    path = Path(args.out)
    with path.open("x", encoding="utf-8") as fh:
        json.dump(out, fh)
    print(f"{args.arm}: {len(res)} replicates in {out['provenance']['wall_s']:.0f} s -> {path}")
    return 0


# ------------------------------------------------------------------------------- check (M1)


def _brute(values: F64, present: B, n_circle: int, sets: Sequence[I64], offsets: I64) -> F64:
    """T at each offset by loops: shifted positions, the scored ones, the pairs both scored."""
    v = np.zeros(n_circle)
    p = np.zeros(n_circle, dtype=bool)
    v[: values.size] = values
    p[: present.size] = present
    rho = WINDOW_LAG_CORRELATIONS
    out = np.empty(offsets.size)
    for k, off in enumerate(offsets):
        zs = []
        for idx in sets:
            members = {int(i) for i in idx}
            pos = [(int(i) + int(off)) % n_circle for i in idx]
            scored = [q for q in pos if p[q]]
            if not scored:
                continue
            var = float(len(scored))
            for lag, r in enumerate(rho, start=1):
                pairs = sum(
                    1
                    for i in members
                    if i + lag in members
                    and p[(i + int(off)) % n_circle]
                    and p[(i + lag + int(off)) % n_circle]
                )
                var += 2.0 * r * pairs
            zs.append(sum(v[q] for q in scored) / math.sqrt(var))
        out[k] = sum(zs) / math.sqrt(len(zs)) if zs else math.nan
    return out


def _small_case(
    seed: int, n_days: int
) -> tuple[ControlGrid, list[EventWindow], AggregateScoreField]:
    rng = np.random.default_rng(seed)
    grid = ControlGrid(datetime(2001, 1, 1, tzinfo=timezone.utc), n_days)
    span = grid.n_days * 86_400
    events: list[EventWindow] = []
    for eid in range(1, 15):
        n_win = 3 if eid % 5 == 0 else 1
        for _ in range(n_win):
            s = int(rng.integers(0, span - 7_200))
            length = int(rng.choice([60, 600, 1_200, 3_600, 7_200]))
            events.append(
                EventWindow(
                    event_id=eid,
                    start=pd.Timestamp(grid.start) + pd.Timedelta(seconds=s),
                    end=pd.Timestamp(grid.start) + pd.Timedelta(seconds=s + length),
                )
            )
    # one event running off the end of the span, so shifts wrap it
    events.append(
        EventWindow(
            event_id=99,
            start=pd.Timestamp(grid.start) + pd.Timedelta(seconds=span - 1_500),
            end=pd.Timestamp(grid.start) + pd.Timedelta(seconds=span),
        )
    )
    scores = rng.standard_normal(grid.n_windows)
    keep = rng.random(grid.n_windows) > 0.15
    keep[-2:] = False
    field = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    return grid, events, field


def cmd_check(args: argparse.Namespace) -> int:
    """M1 on a small grid: the engine against production and brute force, each able to fail."""
    results: dict[str, Any] = {}
    grid, events, f = _small_case(20261007, args.days)
    fsets = full_sets(events, grid.start, grid.n_windows)
    csets = central_sets(events, grid)
    off_d = day_offsets(grid.n_days)
    n_week, off_w = week_circle(grid.n_days)

    prod = aggregate_enrichment(f, events)
    t_prod = np.concatenate([[prod.statistic], prod.null_statistics])
    t_eng = shift_statistics(Circle(f.values, f.present, f.n_grid_windows), fsets, off_d)
    results["full_D_vs_production"] = float(np.max(np.abs(t_eng - t_prod)))
    results["full_D_p_equal"] = bool(shift_p(t_eng)[0] == prod.p_value)
    bad = shift_statistics(
        Circle(f.values, f.present, f.n_grid_windows), fsets, off_d, rho=(0.6, 1.0 / 3.0)
    )
    results["able_to_fail_rho"] = float(np.max(np.abs(bad - t_prod)))

    for name, sets in (("full", fsets), ("central", csets)):
        for null, n_circle, offs in (("D", f.n_grid_windows, off_d), ("W", n_week, off_w)):
            eng = shift_statistics(Circle(f.values, f.present, n_circle), sets, offs)
            ref = _brute(f.values, f.present, n_circle, sets, offs)
            results[f"{name}_{null}_vs_brute"] = float(np.nanmax(np.abs(eng - ref)))
    unpadded = shift_statistics(Circle(f.values, f.present, f.n_grid_windows), fsets, off_w)
    padded = shift_statistics(Circle(f.values, f.present, n_week), fsets, off_w)
    results["able_to_fail_padding"] = float(np.nanmax(np.abs(unpadded - padded)))

    t_c = shift_statistics(Circle(f.values, f.present, f.n_grid_windows), csets, off_d)
    pf = np.array([np.mean(t_eng >= t) for t in t_eng])
    pc = np.array([np.mean(t_c >= t) for t in t_c])
    m = np.minimum(pf, pc)
    results["minp_vs_brute"] = abs(minp_p(t_eng, t_c) - float(np.mean(m <= m[0])))
    strict = float(np.mean(m < m[0]))
    results["able_to_fail_minp_ties"] = abs(minp_p(t_eng, t_c) - strict)

    h = reseasoned_field(f, weekday_terms=False)
    results["H_vs_production_values"] = float(np.max(np.abs(h.values - f.values)))
    # a pure harmonic + weekday profile in the normal scores: HW removes it, H does not
    days = np.arange(grid.n_days)
    prof = np.array([0.3, -0.2, 0.1, 0.0, 0.5, -0.4, -0.3])
    seasonal = 0.2 * np.cos(2 * np.pi * (days + 0.5) / 365.2425)
    weekday = (grid.start.weekday() + days) % 7
    pure_day = prof[weekday] + seasonal
    normal = np.where(f.present, pure_day[np.arange(f.values.size) // WINDOWS_PER_DAY], np.nan)
    pure = AggregateScoreField(
        start=f.start,
        n_days=f.n_days,
        normal_scores=normal,
        values=f.values,
        present=f.present,
        n_windows_scored=f.n_windows_scored,
        _prefix_values=f._prefix_values,
        _prefix_present=f._prefix_present,
        _prefix_pairs=f._prefix_pairs,
    )
    results["HW_removes_weekday"] = float(np.max(np.abs(reseasoned_field(pure, True).values)))
    results["able_to_fail_H_on_weekday"] = float(
        np.max(np.abs(reseasoned_field(pure, False).values))
    )
    # W keeps a pure weekday profile's statistic at every shift: no gaps, a whole number of weeks
    g7, ev7, f7 = _small_case(20261008, 7 * (args.days // 7))
    full7 = np.ones(f7.values.size, dtype=bool)
    full7[-2:] = True
    wd7 = (g7.start.weekday() + np.arange(f7.values.size) // WINDOWS_PER_DAY) % 7
    v7 = prof[wd7]
    n7, off7 = week_circle(g7.n_days)
    t7 = shift_statistics(Circle(v7, full7, n7), full_sets(ev7, g7.start, g7.n_windows), off7)
    results["W_constant_on_weekday"] = float(np.max(t7) - np.min(t7))
    t7d = shift_statistics(
        Circle(v7, full7, n7), full_sets(ev7, g7.start, g7.n_windows), day_offsets(g7.n_days)
    )
    results["able_to_fail_D_on_weekday"] = float(np.max(t7d) - np.min(t7d))

    # weekday-locked structure (plan of 2026-10-08): the diurnal arms are production's diurnal_1 term
    # under a day mask, the two masks are complements, and the locked bursts start on their days only
    lock_rng = np.random.default_rng(20261009)
    d1 = structure_covariates(grid, StructureModel("d", diurnal=1.0), lock_rng).variance
    on = np.isin((grid.start.weekday() + np.arange(grid.n_windows) // WINDOWS_PER_DAY) % 7, FRI_SAT)
    fs = locked_diurnal_covariates(grid, FRI_SAT, 1.0).variance
    st = locked_diurnal_covariates(grid, SUN_THU, 1.0).variance
    results["locked_diurnal_vs_production_on"] = float(np.max(np.abs(fs[on] - d1[on])))
    results["locked_diurnal_zero_off"] = float(np.max(np.abs(fs[~on])))
    results["locked_diurnal_complement"] = float(np.max(np.abs(fs + st - d1)))
    wrong = locked_diurnal_covariates(grid, (3, 4), 1.0).variance
    results["able_to_fail_locked_days"] = float(np.max(np.abs(wrong[on] - d1[on])))
    wd_day = (grid.start.weekday() + np.arange(grid.n_days)) % 7

    def off_day(starts: I64) -> int:
        return int(np.count_nonzero(~np.isin(wd_day[starts // SECONDS_PER_DAY], FRI_SAT)))

    draws = [locked_bursts(grid, FRI_SAT, lock_rng) for _ in range(2_000)]
    results["locked_bursts_off_day_starts"] = sum(off_day(a) for a, _ in draws)
    results["locked_bursts_nonempty"] = all(bool(np.all(b > a)) for a, b in draws)
    expected = grid.n_days * BURST_RATE_PER_DAY
    mean_count = float(np.mean([a.size for a, _ in draws]))
    results["locked_bursts_count_z"] = (mean_count - expected) / math.sqrt(expected / len(draws))
    results["able_to_fail_locked_bursts"] = sum(
        off_day(_draw_bursts(grid, lock_rng)[0]) for _ in range(200)
    )
    # W keeps a weekday-locked within-day pattern's statistic at every shift; D does not
    v7d = locked_diurnal_covariates(g7, FRI_SAT, 1.0).variance
    if v7d.size != full7.size:
        raise SystemExit("FATAL: the locked pattern does not match the field")
    t7w = shift_statistics(Circle(v7d, full7, n7), full_sets(ev7, g7.start, g7.n_windows), off7)
    results["W_constant_on_locked_diurnal"] = float(np.max(t7w) - np.min(t7w))
    t7dd = shift_statistics(
        Circle(v7d, full7, n7), full_sets(ev7, g7.start, g7.n_windows), day_offsets(g7.n_days)
    )
    results["able_to_fail_D_on_locked_diurnal"] = float(np.max(t7dd) - np.min(t7dd))

    ok = (
        results["full_D_vs_production"] <= 1e-12
        and results["full_D_p_equal"]
        and results["able_to_fail_rho"] > 1e-6
        and all(results[f"{a}_{b}_vs_brute"] <= 1e-12 for a in ("full", "central") for b in "DW")
        and results["able_to_fail_padding"] > 1e-6
        and results["minp_vs_brute"] == 0.0
        and results["able_to_fail_minp_ties"] > 0.0
        and results["H_vs_production_values"] <= 1e-12
        and results["HW_removes_weekday"] <= 1e-12
        and results["able_to_fail_H_on_weekday"] > 1e-3
        and results["W_constant_on_weekday"] <= 1e-9
        and results["able_to_fail_D_on_weekday"] > 1e-3
        and results["locked_diurnal_vs_production_on"] <= 1e-12
        and results["locked_diurnal_zero_off"] == 0.0
        and results["locked_diurnal_complement"] <= 1e-12
        and results["able_to_fail_locked_days"] > 1e-3
        and results["locked_bursts_off_day_starts"] == 0
        and results["locked_bursts_nonempty"]
        and abs(results["locked_bursts_count_z"]) < 4.0
        and results["able_to_fail_locked_bursts"] > 0
        and results["W_constant_on_locked_diurnal"] <= 1e-9
        and results["able_to_fail_D_on_locked_diurnal"] > 1e-3
    )
    for k, v in results.items():
        print(f"{k:32s} {v}")
    print("CHECK", "PASSED" if ok else "FAILED")
    return 0 if ok else 4


# ------------------------------------------------------------------------------- summarise


def cmd_summarise(args: argparse.Namespace) -> int:
    """Each arm's rejections at 0.01 per configuration against (a)'s line, and Outcome 5's Q."""
    arms: dict[str, list[dict[str, Any]]] = {}
    for path in args.files:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        arms.setdefault(doc["arm"], []).append(doc)
    print(
        "arm".ljust(18) + " n     " + " ".join(f"{c:>12}" for c in CONFIGS) + "   Q>18.42  bonf.H.D"
    )
    for arm in ARMS:
        if arm not in arms:
            continue
        docs = sorted(arms[arm], key=lambda d: d["first"])
        # Each replicate read once, in one unbroken run: a repeated or overlapping file counted
        # its replicates twice, against the line for twice the n (the scripts/ round, lens 8, L4;
        # maxt's I4 and the evaluators' I5 were fixed for this, this sibling was not).
        end = docs[0]["first"]
        for d in docs:
            if d["first"] != end:
                raise SystemExit(f"FATAL: {arm}: files overlap or leave a gap at {d['first']}")
            end += len(d["p"])
        p = np.concatenate([np.asarray(d["p"]) for d in docs])
        q = np.concatenate([np.asarray(d["q"]) for d in docs])
        n = p.shape[0]
        fail_at = binomial_fail_at(n, ALPHA, TYPE_I_ARM_SIZE)
        counts = (p < ALPHA).sum(axis=0)
        cells = " ".join(f"{int(c):>11}{'*' if c >= fail_at else ' '}" for c in counts)
        bonf = int(np.sum(np.minimum(p[:, 0], p[:, 1]) <= ALPHA / 2))
        print(f"{arm:18s} {n:5d} {cells}   {np.mean(q > Q_BAND):7.3f}  {bonf:8d}")
    print("* = at or above (a)'s line for the arm's replicate count (133 at 9,900)")
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--days", type=int, default=400)
    c.set_defaults(fn=cmd_check)
    r = sub.add_parser("run")
    r.add_argument("--arm", required=True)
    r.add_argument("--calendar", required=True)
    r.add_argument("--response", required=True)
    r.add_argument("--first", type=int, default=0)
    r.add_argument("--count", type=int, required=True)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--out", required=True)
    r.add_argument("--control", default=None)
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summarise")
    s.add_argument("files", nargs="+")
    s.set_defaults(fn=cmd_summarise)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
