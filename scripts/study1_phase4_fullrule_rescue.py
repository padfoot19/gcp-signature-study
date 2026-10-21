"""Repairing the `full` window rule: three label-free candidates, measured head to head.

Why this exists
---------------
Job 1009608 (``docs/phase4_diagnostics.md`` 2026-09-20) measured the literature-supported Phase-4
route and found the two window rules separate. ``central`` is calibrated but sees only effects
concentrated in the analysed window; ``full`` has the power against effects spread over the
registered period (0.925 netvar, 0.840 volatility) and is **not** calibrated — Type-I 0.050 at a
nominal 0.01 under a 0.3x New-Year bump, which harmonic de-seasonalisation does not repair.

On 2026-09-21 the project lead chose to pursue ``full`` (option B of four), with the fixed-date
exposure handled by a pre-registered exclusion arm. That choice needs a repair *inside* the
headline, and the candidates are not interchangeable: the 34 events recurring 29 Dec - 4 Jan are
largely New Year celebrations, so a fixed-date instrument artifact and a genuinely recurring annual
event are the same object to any label-free statistic. The decision record, the confound and this
plan are in ``docs/preregistration_design_notes.md`` 2026-09-21. **Nothing is gated and no protocol
text moves.**

What it measures
----------------
Three axes of repair, all label-free, all re-aggregations of the *same* archive-wide normal scores,
so one kNN pass per replicate serves every cell:

- **score side** — ``raw``; ``dsh`` (job 1009481's annual + semiannual harmonic fit); and ``dsy``,
  new here: a day-of-year profile pooled across the archive's 15 years, **leave-one-year-out** so a
  day's own year never estimates its own baseline, smoothed over +/-3 days. ``dsh`` cannot represent
  a one-week bump; ``dsy`` can. It is measured *despite* the confound, to price it: the gap between
  its Type-I repair and its power loss is what subtracting a candidate signal costs.
- **event-set side** — ``all`` (443 events); ``excl``, dropping every event whose registered run
  touches the bump's own 7-day window (``dist <= 3``, matched to the generator); and ``exclw``,
  dropping every event within +/-7 days of New Year, a 15-day window deliberately *wider* than the
  injected bump so the repair does not presume its width.
- **null side** — ``day`` (5,473 whole-day shifts); ``year`` (798 whole-year +/- 28 d shifts, which
  1009481 found repairs smooth seasonality and fails under era drift); ``naive`` N(0, 1).

Cells:

- **Type-I**, on job 1009481's archives: the New-Year bump at **0.1x, 0.3x and 1.0x** (400
  replicates each — the dose-response 1009481 flagged as owed, which fixes the tolerance), plus
  *(corrected 2026-10-21, the ``scripts/`` round, chunk 2, lens 2, C10: 400 at 0.1x and 0.3x and 200 at 1.0x, and 0.1x is new
  here, a model ``models()`` defines, not one of 1009481's)*
  ``era_1``, ``seasonal_0.3`` and ``mix_1`` (200 each) as regression checks that a repair does not
  break a case already nominal.
- **Power**, 200 replicates: job 1009608's 12 cells, so each repair's power cost is measured on the
  same effects and the same archives.

Pre-committed readings (screening bars, not pre-registered cuts; nothing in §6.6 moves on this run):

- a repair is **adequate** if Type-I <= 0.015 at alpha = 0.01 and <= 0.06 at alpha = 0.05 on every
  model, at the 0.3x bump;
- its **tolerance** is the largest bump size at which it stays adequate;
- its **cost** is the mean power drop across the 12 cells against ``raw``/``all``.

Provenance and its own check
---------------------------
The archives, the effect seeds and the corpus seeds are job 1009608's, so the ``raw``/``all``/
``full``/``day`` cells must reproduce that job's numbers exactly. ``evaluate --previous`` compares
them against its ``evaluation.json`` and reports EXACT or DIFFERS with the worst disagreement; it exits
0 either way. (This said it "asserts" them; the ``scripts/`` round, chunk 2, lens 2, C9.)

What it cannot settle
---------------------
- **Whether the real archive carries any fixed-date structure.** The archive has been unreachable
  since 2026-05-06, so the tolerance measured here is what a Phase-1 day-of-year diagnostic would
  eventually be compared against; that diagnostic stays owed.
- **Which mechanism is real.** It prices each repair; it cannot separate a recurring event from a
  date-fixed instrument feature, and no label-free method can.
- **The exclusion window's provenance.** ``excl`` uses the generator's own width, which flatters it;
  ``exclw`` is the honest variant and is why it is here.
- Everything inherited from 1009608: synthetic Gaussian archives, the corpus drawn from the null
  archive in the power cells (a slight overstatement of power), and the shift nulls enumerating
  their shift sets exhaustively rather than drawing B = 10,000 (``day`` and ``week`` are groups;
  ``local`` and ``year`` are fixed shift sets, not groups: the ``scripts/`` round, chunk 2, lens 8, L5).

Usage::

    # Atlas: scripts/hpc/calibration/study1_phase4_fullrule_rescue.pbs (array 0-39)
    python scripts/study1_phase4_fullrule_rescue.py run --task I --calendar C --out DIR
    uv run python scripts/study1_phase4_fullrule_rescue.py evaluate --out DIR [--previous DIR]
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import math
import multiprocessing as mp
import sys
import time
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.special import ndtr

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_knn_aggregate as agg
import study1_phase4_seasonal_fixes as sea
import study1_phase4_targeted_power as base

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

#: The New-Year bump's own half-width in days, as ``sea.extra_multiplier`` injects it.
BUMP_HALF_DAYS: Final[int] = 3
#: The wider, width-agnostic exclusion window's half-width in days.
WIDE_HALF_DAYS: Final[int] = 7
#: Calendar-date smoothing half-widths of the two pre-committed ``dsy`` profiles. Both are measured
#: because the width trades removal against estimator noise, and picking it on the Type-I outcome
#: would be tuning a repair to pass its own bar: ``dsy0`` removes a date-fixed bump exactly and pays
#: the noise of one sample per year; ``dsy3`` has ~98 samples and blurs the bump's edges.
DSY_HALF_DOY: Final[dict[str, int]] = {"dsy0": 0, "dsy3": 3}

VARIANTS: Final[tuple[str, ...]] = ("raw", "dsh", "dsy0", "dsy3")
GEOMETRIES: Final[tuple[str, ...]] = ("all", "excl", "exclw")
NULLS: Final[tuple[str, ...]] = ("day", "year", "naive")

R_POWER: Final[int] = 200
POWER_TASKS: Final[int] = 8
#: ``(model label, replicates, array tasks)``. The two sizes that bracket the tolerance carry 400
#: replicates; 1.0x is already known to inflate grossly and the three regression models are only
#: asked not to break, so those carry 200. Tasks are sized at 50 replicates (25 for power) because
#: job 1009608's worst 100-replicate task ran 20:52 against a 24 h wall.
TYPE1_PLAN: Final[tuple[tuple[str, int, int], ...]] = (
    ("newyear_0.1", 400, 8),
    ("newyear_0.3", 400, 8),
    ("newyear_1", 200, 4),
    ("era_1", 200, 4),
    ("seasonal_0.3", 200, 4),
    ("mix_1", 200, 4),
)
N_TASKS: Final[int] = POWER_TASKS + sum(t for _, _, t in TYPE1_PLAN)

_STILL: Final[sea.ModelS] = sea.ModelS("newyear_0.1", base.ModelC("stationary"), newyear=0.1)


def models() -> dict[str, sea.ModelS]:
    """Return every Type-I model by label, with the 0.1x bump defined here."""
    out = {m.label: m for m in sea.MODELS_S}
    out[_STILL.label] = _STILL
    return out


def type1_tasks() -> list[tuple[str, int, int]]:
    """Return ``(label, first replicate, replicates)`` for each Type-I array task."""
    jobs: list[tuple[str, int, int]] = []
    for label, reps, tasks in TYPE1_PLAN:
        per = reps // tasks
        jobs += [(label, k * per, per) for k in range(tasks)]
    return jobs


# ------------------------------------------------------------------------- the event-set repairs


def holiday_days(half: int) -> npt.NDArray[np.bool_]:
    """Return which archive days lie within ``half`` days of 1 January."""
    info = base._day_info()
    doy, year = info["doy"], info["year"]
    leap = (year % 4 == 0) & ((year % 100 != 0) | (year % 400 == 0))
    length = np.where(leap, 366, 365)
    return np.minimum(doy - 1, length - doy + 1) <= half


def keeps(calendar: list[list[tuple[int, int]]], half: int) -> list[bool]:
    """Return, per event, whether none of its registered seconds falls in the holiday window."""
    holiday = holiday_days(half)
    out: list[bool] = []
    for wins in calendar:
        days: set[int] = set()
        for s, t in wins:
            days.update(range(s // 86_400, (t - 1) // 86_400 + 1))
        out.append(not any(holiday[d % base.ARCHIVE_DAYS] for d in days))
    return out


def geometries(calendar: list[list[tuple[int, int]]]) -> dict[str, base.Geometry]:
    """Build the three event-set geometries and report their event counts."""
    out = {"all": base.build_geometry(calendar)}
    for name, half in (("excl", BUMP_HALF_DAYS), ("exclw", WIDE_HALF_DAYS)):
        kept = [w for w, k in zip(calendar, keeps(calendar, half), strict=True) if k]
        if not kept:
            raise SystemExit(f"FATAL: the {name} exclusion removed every event")
        out[name] = base.build_geometry(kept)
    return out


# ------------------------------------------------------------------------- the score-side repair

_DSY: dict[int, tuple[I64, I64, I64, I64]] = {}


def _date_index() -> tuple[I64, I64]:
    """Return each archive day's calendar-date index (0..365 in date order) and year index.

    The axis is the calendar **date**, not the day of year: 29 December is day of year 363 in a
    common year and 364 in a leap year, so a day-of-year profile smears a date-fixed feature across
    leap boundaries — measured at 3% of a planted New-Year bump left behind. Dates are ordered as
    they fall within a year, with 29 February between 28 February and 1 March.
    """
    info = base._day_info()
    days = [base.ARCHIVE_EPOCH + timedelta(days=int(d)) for d in range(base.ARCHIVE_DAYS)]
    keys = np.array([d.month * 100 + d.day for d in days], dtype=np.int64)
    order = np.unique(keys)
    years = np.unique(info["year"])
    return np.searchsorted(order, keys), np.searchsorted(years, info["year"])


def _dsy_tables(half: int) -> tuple[I64, I64, I64, I64]:
    """Return per-day date and year indices, the date window in date order, and its year counts."""
    if half not in _DSY:
        date, yidx = _date_index()
        n_date = int(date.max()) + 1
        counts = np.zeros((n_date, int(yidx.max()) + 1), dtype=np.int64)
        np.add.at(counts, (date, yidx), 1)
        window = np.stack(
            [np.roll(np.arange(n_date), -off) for off in range(-half, half + 1)], axis=1
        )
        _DSY[half] = (date, yidx, window, counts)
    return _DSY[half]


def deseason_doy(w: F64, half: int) -> F64:
    """Subtract a leave-one-year-out calendar-date profile of each statistic.

    A day's baseline is the mean of the day means at calendar dates within ``half`` days of its own,
    in *other* years, so no day contributes to its own baseline. Label-free: it reads the calendar,
    never the event registry.
    """
    date, yidx, window, counts = _dsy_tables(half)
    day_mean = w.reshape(w.shape[0], base.ARCHIVE_DAYS, base.BLOCKS_PER_DAY).mean(axis=2)
    totals = np.zeros((w.shape[0], *counts.shape))
    np.add.at(totals, (slice(None), date, yidx), day_mean)
    win_sum = totals[:, window, :].sum(axis=2)  # (stat, date, year)
    win_cnt = counts[window, :].sum(axis=1)  # (date, year)
    num = win_sum.sum(axis=2)[:, date] - win_sum[:, date, yidx]
    den = win_cnt.sum(axis=1)[date] - win_cnt[date, yidx]
    if np.any(den <= 0):
        raise SystemExit("FATAL: a dsy baseline had no leave-one-year-out support")
    return w - np.repeat(num / den, base.BLOCKS_PER_DAY, axis=1)


# ------------------------------------------------------------------------- aggregation

_SHIFTS: Final[dict[str, I64]] = {"day": base.NULL_SHIFTS["day"], "year": sea.YEAR_SHIFTS}


def archive_stats(scores: F64, geos: dict[str, base.Geometry]) -> tuple[F64, F64]:
    """T ``(variant, geom, choice)`` and p ``(variant, geom, choice, null)`` of the aggregate."""
    g = base.normal_scores(scores)
    variants = {"raw": g, "dsh": sea.deseason_harmonic(g[None, :])[0]} | {
        name: deseason_doy(g[None, :], half)[0] for name, half in DSY_HALF_DOY.items()
    }
    t_out = np.empty((len(VARIANTS), len(GEOMETRIES), len(base.CHOICES)))
    p_out = np.empty((len(VARIANTS), len(GEOMETRIES), len(base.CHOICES), len(NULLS)))
    zero = np.zeros(1, dtype=np.int64)
    for vi, vname in enumerate(VARIANTS):
        w = variants[vname]
        for gi, gname in enumerate(GEOMETRIES):
            geo = geos[gname]
            obs = base.set_statistics(w, geo, zero)
            nulls = {k: base.set_statistics(w, geo, s) for k, s in _SHIFTS.items()}
            for c in range(len(base.CHOICES)):
                t = float(obs[c][0])
                t_out[vi, gi, c] = t
                for ni, nname in enumerate(NULLS):
                    p_out[vi, gi, c, ni] = (
                        float(ndtr(-t)) if nname == "naive" else base._pvalue(t, nulls[nname][c], 1)
                    )
    return t_out, p_out


# ------------------------------------------------------------------------- replicates

_GEOS: dict[str, base.Geometry] = {}
_SPANS: list[tuple[int, int]] = []
_SEGMENTS: dict[str, list[tuple[int, int, float]]] = {}


def _power_rep(job: tuple[int, bool]) -> tuple[int, F64, F64, float]:
    """Score one power replicate on job 1009608's archive, for every repair cell."""
    rep, check = job
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 0]))
    probes = agg._probes(np.random.default_rng([agg.SEED_KNN, 7, rep])) if check else None
    blocks, zb, saved, probe_x = agg.generate_with_z(rng, None, _SPANS, probes)
    worst = agg._feature_check(zb, probe_x) if check else math.nan
    mu, w, corpus = agg._corpus(zb, [agg.SEED_KNN, 2, rep])
    everything = np.arange(base.N_BLOCKS, dtype=np.int64)
    scores0 = agg.score_windows(zb, everything, mu, w, corpus)
    cells = agg.power_cells()
    shape = (len(VARIANTS), len(GEOMETRIES), len(base.CHOICES))
    t_all = np.empty((1 + len(cells), *shape))
    p_all = np.empty((1 + len(cells), *shape, len(NULLS)))
    t_all[0], p_all[0] = archive_stats(scores0, _GEOS)
    dummy = np.empty_like(blocks)
    for j, (ci, cell) in enumerate(cells, start=1):
        erng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 1, ci]))
        kept = base.apply_effect(dummy, cell, _SEGMENTS[cell.label], _SPANS, saved, erng, keep=True)
        zc = zb.copy()
        for i, (s0, s1) in enumerate(_SPANS):
            zc[s0 // base.STRIDE_SECONDS : s1 // base.STRIDE_SECONDS] = agg.z_blocks(kept[i])
        touched = [
            np.arange(s // base.STRIDE_SECONDS - 2, -(-t // base.STRIDE_SECONDS), dtype=np.int64)
            for s, t, _ in _SEGMENTS[cell.label]
        ]
        aff = np.unique(np.concatenate(touched) % base.N_BLOCKS)
        scores = scores0.copy()
        scores[aff] = agg.score_windows(zc, aff, mu, w, corpus)
        t_all[j], p_all[j] = archive_stats(scores, _GEOS)
    return rep, t_all, p_all, worst


def _type1_rep(job: tuple[str, int, bool]) -> tuple[int, F64, F64, float]:
    """Score one Type-I replicate of a non-stationary model, for every repair cell."""
    label, rep, check = job
    m = models()[label]
    mi = next((i for i, s in enumerate(sea.MODELS_S) if s.label == label), len(sea.MODELS_S))
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 3, mi, rep, 0]))
    srng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 3, mi, rep, 1]))
    built = base.build_structure(m.model, srng)
    extra = sea.extra_multiplier(m)
    structure = built if extra is None else replace(built, var_day=built.var_day * extra)
    probes = agg._probes(np.random.default_rng([agg.SEED_KNN, 8, mi, rep])) if check else None
    _, zb, _, probe_x = agg.generate_with_z(rng, structure, None, probes)
    worst = agg._feature_check(zb, probe_x) if check else math.nan
    mu, w, corpus = agg._corpus(zb, [agg.SEED_KNN, 3, mi, rep])
    scores = agg.score_windows(zb, np.arange(base.N_BLOCKS, dtype=np.int64), mu, w, corpus)
    t, p = archive_stats(scores, _GEOS)
    return rep, t, p, worst


# ------------------------------------------------------------------------- checks


def dsy_check() -> dict[str, tuple[float, float]]:
    """Return, per ``dsy`` width, the fraction of a planted bump removed and the flat residual.

    The bump is the generator's own 7-day New-Year window, so ``dsy0`` — which averages the same
    day of year in other years — must remove all of it, while ``dsy3`` blurs its edges and removes
    less. The flat residual must be zero: a constant series has nothing to remove.
    """
    out: dict[str, tuple[float, float]] = {}
    inside = holiday_days(BUMP_HALF_DAYS)
    bump = np.repeat(inside[None, :].astype(np.float64), base.BLOCKS_PER_DAY, axis=0).T.ravel()
    flat = np.ones((1, base.N_BLOCKS))
    for name, half in DSY_HALF_DOY.items():
        residual = float(np.abs(deseason_doy(flat, half)).max())
        left = deseason_doy(bump[None, :], half)[0]
        mask = bump > 0
        out[name] = (1.0 - float(left[mask].mean() / bump[mask].mean()), residual)
    return out


def _dsy_ok(checks: dict[str, tuple[float, float]]) -> bool:
    """Whether every ``dsy`` width removed what its construction implies, with a zero flat residual."""
    floors = {"dsy0": 0.999, "dsy3": 0.60}
    return all(
        removed > floors[name] and residual < 1e-9 for name, (removed, residual) in checks.items()
    )


def cmd_check(args: argparse.Namespace) -> int:
    """Run the startup checks standalone (the PBS guard; locally)."""
    rel, rank = agg.scorer_check()
    gap = agg.reproduction_check()
    checks = dsy_check()
    cal = base.load_calendar(Path(args.calendar), check=False) if args.calendar else None
    counts = ""
    if cal is not None:
        geos = geometries(cal)
        counts = "; events " + ", ".join(f"{k} {v.n_events}" for k, v in geos.items())
    dsy = "; ".join(f"{k} removes {r:.4f} (flat {f:.1e})" for k, (r, f) in checks.items())
    print(
        f"scorer: max relative gap to KNNAnomalyScorer {rel:.2e} (production rank {rank}); "
        f"generator reproduction gap {gap}; {dsy}{counts}"
    )
    ok = rel < 1e-9 and gap == 0.0 and _dsy_ok(checks)
    if not ok:
        print("FATAL: a startup check failed")
    return 0 if ok else 3


# ------------------------------------------------------------------------- driver


def cmd_run(args: argparse.Namespace) -> int:
    """Run one array task."""
    global _GEOS, _SPANS, _SEGMENTS
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    task = int(args.task)
    t0 = time.time()
    if args.n_corpus:
        agg._N_CORPUS[0] = int(args.n_corpus)
    cal = base.load_calendar(Path(args.calendar), check=not args.smoke)
    _GEOS = geometries(cal)
    agg.feature_map()
    meta: dict[str, Any] = {
        "task": task,
        "workers": args.workers,
        "n_corpus": agg._N_CORPUS[0],
        "events": {k: v.n_events for k, v in _GEOS.items()},
    }
    gap = agg.reproduction_check()
    meta["reproduction_h2_gap"] = gap
    if gap != 0.0:
        raise SystemExit(f"FATAL: the hooked generator differs from the frozen one by {gap}")
    checks = dsy_check()
    meta["dsy_check"] = {k: list(v) for k, v in checks.items()}
    if not _dsy_ok(checks):
        raise SystemExit(f"FATAL: the dsy check failed: {checks}")
    ctx = mp.get_context("fork")
    res: dict[int, tuple[F64, F64]] = {}
    worst = math.nan
    if task < POWER_TASKS:
        _SPANS = base.effect_spans(_GEOS["all"])
        _SEGMENTS = {c.label: base.effect_segments(c, _GEOS["all"]) for c in base.cells_b()}
        per = int(args.reps) if args.reps else R_POWER // POWER_TASKS
        jobs: list[Any] = [(r, i == 0) for i, r in enumerate(range(task * per, (task + 1) * per))]
        fn: Any = _power_rep
        meta["part"] = "power"
    else:
        label, first, per = type1_tasks()[task - POWER_TASKS]
        if args.reps:
            per = int(args.reps)
        jobs = [(label, r, i == 0) for i, r in enumerate(range(first, first + per))]
        fn = _type1_rep
        meta.update(part="type1", model=label)
    with ctx.Pool(args.workers) as pool:
        for n, (rep, t, p, wv) in enumerate(pool.imap_unordered(fn, jobs), start=1):
            res[rep] = (t, p)
            if not math.isnan(wv):
                worst = wv
            print(f"  rep {rep} ({n}/{len(jobs)}) [{time.time() - t0:.0f}s]", flush=True)
    meta["feature_check_worst"] = worst
    if not worst <= 1e-9:
        (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
        raise SystemExit(f"FATAL: the z-route feature check failed or did not run: {worst}")
    order = sorted(res)
    np.savez_compressed(
        out / f"task_{task:02d}.npz",
        reps=np.asarray(order),
        t=np.stack([res[r][0] for r in order]),
        p=np.stack([res[r][1] for r in order]),
    )
    meta["seconds"] = round(time.time() - t0, 1)
    (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
    print(f"task {task} done in {meta['seconds']}s", flush=True)
    return 0


def _key(v: str, g: str, c: str, n: str, a: float) -> str:
    return f"{v}/{g}/{c}/{n}@{a}"


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Power and Type-I tables for every repair, and the check against job 1009608."""
    out = Path(args.out)
    res: dict[str, Any] = {"power": {}, "type1": {}, "tasks": {}}
    ps = [
        np.load(out / f"task_{t:02d}.npz")["p"]
        for t in range(POWER_TASKS)
        if (out / f"task_{t:02d}.npz").exists()
    ]
    if ps:
        p = np.concatenate(ps)
        labels = ["null"] + [c.label for _, c in agg.power_cells()]
        res["power"]["replicates"] = int(p.shape[0])
        for ci, label in enumerate(labels):
            res["power"][label] = {
                _key(v, g, c, n, a): float(np.mean(p[:, ci, vi, gi, cj, ni] <= a))
                for vi, v in enumerate(VARIANTS)
                for gi, g in enumerate(GEOMETRIES)
                for cj, c in enumerate(base.CHOICES)
                for ni, n in enumerate(NULLS)
                for a in base.ALPHAS
            }
    tasks = type1_tasks()
    for label in dict.fromkeys(lbl for lbl, _, _ in tasks):
        idx = [POWER_TASKS + i for i, (lbl, _, _) in enumerate(tasks) if lbl == label]
        parts = [
            np.load(out / f"task_{t:02d}.npz")["p"]
            for t in idx
            if (out / f"task_{t:02d}.npz").exists()
        ]
        if parts:
            p = np.concatenate(parts)
            res["type1"][label] = {"replicates": int(p.shape[0])} | {
                _key(v, g, c, n, a): float(np.mean(p[:, vi, gi, cj, ni] <= a))
                for vi, v in enumerate(VARIANTS)
                for gi, g in enumerate(GEOMETRIES)
                for cj, c in enumerate(base.CHOICES)
                for ni, n in enumerate(NULLS)
                for a in base.ALPHAS
            }
    res["tasks"] = {f.stem: json.loads(f.read_text()) for f in sorted(out.glob("task_*.json"))}
    if args.previous:
        res["reproduction"] = _compare(res, Path(args.previous) / "evaluation.json")
    (out / "evaluation.json").write_text(json.dumps(res, indent=1))
    _report(res)
    print(f"wrote {out / 'evaluation.json'}")
    return 0


def _compare(res: dict[str, Any], previous: Path) -> dict[str, Any]:
    """Compare the cells job 1009608 also measured, where the replicate sets are identical.

    The seeds are shared, so a shared cell over the *same* replicates must agree exactly. A label
    whose replicate count differs — this run gives ``seasonal_0.3`` 200 where 1009608 gave 400 —
    is skipped rather than reported as a disagreement, and named in ``skipped``.
    """
    old = json.loads(previous.read_text())
    worst, n = 0.0, 0
    compared: list[str] = []
    skipped: list[str] = []
    for part in ("power", "type1"):
        for label, row in res[part].items():
            if not isinstance(row, dict) or label not in old.get(part, {}):
                continue
            if part == "power":
                mine_n, their_n = res["power"]["replicates"], old["power"]["replicates"]
            else:
                mine_n, their_n = row["replicates"], old[part][label]["replicates"]
            if mine_n != their_n:
                skipped.append(f"{part}/{label} ({mine_n} vs {their_n})")
                continue
            compared.append(f"{part}/{label}")
            for v in ("raw", "dsh"):
                for c in base.CHOICES:
                    for a in base.ALPHAS:
                        mine = row.get(_key(v, "all", c, "day", a))
                        theirs = old[part][label].get(f"{v}/{c}/day@{a}")
                        if mine is None or theirs is None:
                            continue
                        worst = max(worst, abs(mine - theirs))
                        n += 1
    return {
        "cells": n,
        "compared": compared,
        "skipped": skipped,
        "worst_abs_difference": worst,
        "exact": n > 0 and worst == 0.0,
    }


def _report(res: dict[str, Any]) -> None:
    """Print the adequacy, tolerance and cost readings the plan pre-committed."""
    a1, a5 = base.ALPHAS
    if res["type1"]:
        print(f"Type-I, `full` choice, day null (alpha {a1} | {a5}):")
        for label, row in res["type1"].items():
            print(f"  {label} ({row['replicates']} replicates)")
            for v in VARIANTS:
                cells = " ".join(
                    f"{g} {row[_key(v, g, 'full', 'day', a1)]:.3f}/"
                    f"{row[_key(v, g, 'full', 'day', a5)]:.3f}"
                    for g in GEOMETRIES
                )
                print(f"    {v:<4} {cells}")
    if res["power"]:
        print(f"\nPower at {a1}, `full` choice, day null ({res['power']['replicates']} reps):")
        for label, row in res["power"].items():
            if label == "replicates" or not isinstance(row, dict):
                continue
            cells = " ".join(
                f"{v}/{g} {row[_key(v, g, 'full', 'day', a1)]:.3f}"
                for v in VARIANTS
                for g in GEOMETRIES
            )
            print(f"  {label:<30} {cells}")
    if "reproduction" in res:
        r = res["reproduction"]
        verdict = "EXACT" if r["exact"] else ("no comparable cell" if not r["cells"] else "DIFFERS")
        print(
            f"\nagainst job 1009608: {r['cells']} shared cells over {len(r['compared'])} labels — "
            f"{verdict} (worst {r['worst_abs_difference']:.4g}); skipped {r['skipped']}"
        )


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--task", required=True)
    r.add_argument("--calendar", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--workers", type=int, default=12)
    r.add_argument("--reps", type=int, default=0)
    r.add_argument("--n-corpus", type=int, default=0)
    r.add_argument("--smoke", action="store_true")
    r.set_defaults(fn=cmd_run)
    c = sub.add_parser("check")
    c.add_argument("--calendar", default="")
    c.set_defaults(fn=cmd_check)
    e = sub.add_parser("evaluate")
    e.add_argument("--out", required=True)
    e.add_argument("--previous", default="")
    e.set_defaults(fn=cmd_evaluate)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
