"""Closing the seasonal gap in the targeted Phase-4 statistics: three fixes, measured.

Why this exists
---------------
Job 1009364 (``study1_phase4_targeted_power.py``, evaluated 2026-09-19) found one failure. The
calendar-shift null holds Type-I against era, diurnal, weekly and burst structure. It does not
hold when the network variance swings seasonally in phase with the calendar's December
clustering: the netvar statistic H2 rejected 0.027–0.035 of the time at α = 0.01 from 0.1× of
the GCP-scale per-second excess upward (a ±0.16% swing). The week and era-local nulls did not
help. The project lead asked (2026-09-19) for the measurements behind the three ways to close it.
This script is those measurements. (Corrected 2026-10-21, the ``scripts/`` round, chunk 2, lens 2, C1: "holds Type-I against
... weekly" is true at α = 0.01 only. Under the day null ``weekly_0.3`` reads 0.078 at α = 0.05 and its
p-values are far from uniform, K–S 2.1e-21, where the week null is uniform; ``docs/phase4_diagnostics.md``
2026-09-19, second entry, §3.) It gates nothing and moves nothing in the protocol.

The three fixes
---------------
1. **A season-preserving null** (``year``). Shift the calendar by whole years ± 0–28 days:
   round(365.2425·k) + j for k = 1…14 and |j| ≤ 28, giving 798 shifts. Time of day and season
   (to within four weeks) are preserved; weekday and era are not.
2. **Label-free de-seasonalisation of each window statistic before ranking.** Two constructions:

   - ``dsh``: subtract a global annual + semiannual harmonic fit. OLS on the day means over the
     whole archive; smooth, so it cannot absorb a cluster of events on particular dates.
   - ``dsl``: subtract the mean over the ±15 days around the window's day, excluding that day
     itself. A local baseline in the spirit of Study 2's stratum-relative robust z. It removes
     any slow structure (era included) but can absorb multi-day events.

   Both use every window equally and no event label. Each is followed by the day-shift null.
3. **Measuring the archive's seasonal swing at Phase 1.** The estimator is the annual-harmonic
   amplitude of the per-second network variance, read from the archive's own H2 block sums
   (label-free), with its standard error. Three things are measured:

   - its bias and precision under every model;
   - the finer tolerance curve of the raw day-shift null (0.05×, 0.07×) and its phase dependence
     (peaks in June and March);
   - the operating characteristics of the adaptive rule "keep the raw statistics and day-shift
     null when â + 1.96·SE < τ, otherwise switch to a fix", for τ ∈ {0.03, 0.05}.

What it measures (fixed before any production run)
--------------------------------------------------
- **Part B′ — power** (tasks 0–7, 400 replicates). The archives, calendar, effects and seeds are
  job 1009364's Part B exactly, so every replicate is the same archive. Each replicate adds the
  new methods and the seasonal estimate.
- **Part C′ — Type-I** (tasks 8–30, 1,000 replicates per model). The 16 original models
  reproduce job 1009364's archives exactly, same model index and seeds. Seven models are new:

  - seasonal at 0.05× and 0.07× (the tolerance);
  - seasonal at 1× peaking 21 June (anti-phase) and 21 March (quadrature);
  - semiannual at 1× (peaks 21 December and 21 June);
  - a New-Year bump of 0.3× and 1× over 29 December – 4 January: the seasonal shape the smooth
    fix cannot remove, placed where the calendar clusters hardest.
- **Methods per statistic:** raw × {day, week, local, naive, year}; dsh × {day, naive};
  dsl × {day, naive}.
- **Batteries, decision levels and aggregation:** as in job 1009364.

What it does not establish
--------------------------
- **The real archive's seasonal swing.** It is unknown until the data returns; fix 3 measures
  only whether Phase 1 could resolve it.
- **Seasonal shapes beyond the seven modelled.** In particular, a structure that is seasonal in
  some years only, which neither the harmonic fit nor the year null targets.
- **The kNN omnibus is not in it**, for the cost reason recorded in job 1009364.

Usage::

    # Atlas: scripts/hpc/calibration/study1_phase4_seasonal_fixes.pbs (array 0-30)
    python scripts/study1_phase4_seasonal_fixes.py run --task I --calendar C --out DIR
    uv run python scripts/study1_phase4_seasonal_fixes.py evaluate --out DIR --previous DIR0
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
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
from scipy.special import ndtr

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_targeted_power as base

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

TROPICAL_YEAR: Final[float] = 365.2425
YEAR_OFFSET_DAYS: Final[int] = 28
YEAR_SHIFTS: Final[I64] = np.array(
    [
        round(TROPICAL_YEAR * k) + j
        for k in range(1, 15)
        for j in range(-YEAR_OFFSET_DAYS, YEAR_OFFSET_DAYS + 1)
    ],
    dtype=np.int64,
)
DSL_HALF_DAYS: Final[int] = 15
METHODS: Final[tuple[str, ...]] = (
    "raw_day",
    "raw_week",
    "raw_local",
    "raw_naive",
    "raw_year",
    "dsh_day",
    "dsh_naive",
    "dsl_day",
    "dsl_naive",
)
VARIANTS: Final[tuple[str, ...]] = ("raw", "dsh", "dsl")
TAUS: Final[tuple[float, ...]] = (0.03, 0.05)
FIXES: Final[tuple[str, ...]] = ("dsh_day", "raw_year", "dsl_day")
B_TASKS: Final[int] = 8
R_B: Final[int] = base.R_B
R_C: Final[int] = base.R_C


@dataclass(frozen=True)
class ModelS:
    """A Part-C′ archive: one of job 1009364's models, plus optional extra seasonal shapes."""

    label: str
    model: base.ModelC
    peak_doy: int = 0
    seasonal_amp: float = 0.0
    semiannual: float = 0.0
    newyear: float = 0.0

    @property
    def has_extra(self) -> bool:
        """Whether a per-day multiplier beyond job 1009364's builder applies."""
        return bool(self.seasonal_amp or self.semiannual or self.newyear)


_STILL = base.ModelC("stationary")
MODELS_S: Final[tuple[ModelS, ...]] = (
    *(ModelS(m.label, m) for m in base.MODELS_C),
    ModelS("seasonal_0.05", base.ModelC("seasonal_0.05", seasonal=0.05)),
    ModelS("seasonal_0.07", base.ModelC("seasonal_0.07", seasonal=0.07)),
    ModelS("seasonal_1_jun", _STILL, peak_doy=172, seasonal_amp=1.0),
    ModelS("seasonal_1_mar", _STILL, peak_doy=80, seasonal_amp=1.0),
    ModelS("semiannual_1", _STILL, semiannual=1.0),
    ModelS("newyear_0.3", _STILL, newyear=0.3),
    ModelS("newyear_1", _STILL, newyear=1.0),
)
N_TASKS: Final[int] = B_TASKS + len(MODELS_S)


def extra_multiplier(m: ModelS) -> F64 | None:
    """Per-day variance multiplier of the seasonal shapes job 1009364 did not model."""
    if not m.has_extra:
        return None
    info = base._day_info()
    doy = info["doy"].astype(np.float64)
    mult = np.ones(base.ARCHIVE_DAYS)
    if m.seasonal_amp:
        mult *= 1.0 + m.seasonal_amp * base.A_W * np.cos(2 * np.pi * (doy - m.peak_doy) / 365.25)
    if m.semiannual:
        mult *= 1.0 + m.semiannual * base.A_W * np.cos(4 * np.pi * (doy - 355) / 365.25)
    if m.newyear:
        year = info["year"]
        length = np.where((year % 4 == 0) & ((year % 100 != 0) | (year % 400 == 0)), 366, 365)
        dist = np.minimum(doy - 1, length - doy + 1)
        mult *= np.where(dist <= 3, 1.0 + m.newyear * base.A_W, 1.0)
    return mult


# ------------------------------------------------------------------------------ the fixes

_PHASE: Final[F64] = (np.arange(base.ARCHIVE_DAYS) + 0.5) / TROPICAL_YEAR
_HARMONIC: Final[F64] = np.column_stack(
    [np.ones(base.ARCHIVE_DAYS)]
    + [f(2 * np.pi * h * _PHASE) for h in (1, 2) for f in (np.cos, np.sin)]
)
_ANNUAL: Final[F64] = _HARMONIC[:, :3]


def _by_day(w: F64) -> F64:
    return w.reshape(w.shape[0], base.ARCHIVE_DAYS, base.BLOCKS_PER_DAY)


def deseason_harmonic(w: F64) -> F64:
    """Subtract each statistic's annual + semiannual harmonic fit (OLS on day means)."""
    beta, *_ = np.linalg.lstsq(_HARMONIC, _by_day(w).mean(axis=2).T, rcond=None)
    return w - np.repeat((_HARMONIC @ beta).T, base.BLOCKS_PER_DAY, axis=1)


def deseason_local(w: F64) -> F64:
    """Subtract each statistic's mean over the ±15 days around the window's day.

    The window's own day is excluded; days wrap around the circular archive.
    """
    h = DSL_HALF_DAYS
    day_sum = _by_day(w).sum(axis=2)
    padded = np.concatenate([day_sum[:, -h:], day_sum, day_sum[:, :h]], axis=1)
    cs = np.concatenate([np.zeros((w.shape[0], 1)), np.cumsum(padded, axis=1)], axis=1)
    around = cs[:, 2 * h + 1 :] - cs[:, : -(2 * h + 1)] - day_sum
    return w - np.repeat(around / (2 * h * base.BLOCKS_PER_DAY), base.BLOCKS_PER_DAY, axis=1)


def season_estimate(blocks: F64) -> F64:
    """Estimate the seasonal swing of the per-second network variance, label-free.

    Returns the annual-harmonic amplitude (×A_W), its peak day of year, and its SE (×A_W),
    read from the archive's own H2 block sums.
    """
    per_second = blocks[1].reshape(base.ARCHIVE_DAYS, base.BLOCKS_PER_DAY).sum(axis=1)
    per_second = per_second / base.SECONDS_PER_DAY
    beta, *_ = np.linalg.lstsq(_ANNUAL, per_second, rcond=None)
    resid = per_second - _ANNUAL @ beta
    se = math.sqrt(float(resid.var(ddof=3)) * 2.0 / base.ARCHIVE_DAYS)
    peak = (math.atan2(beta[2], beta[1]) / (2 * np.pi)) % 1.0 * TROPICAL_YEAR + 0.5
    return np.array([math.hypot(beta[1], beta[2]) / base.A_W, peak, se / base.A_W])


def archive_methods(blocks: F64, geo: base.Geometry) -> tuple[F64, F64, F64]:
    """Observed T (variant × stat × choice), p (stat × choice × method), and the estimate."""
    w = base.window_statistics(blocks)
    variants = {"raw": w, "dsh": deseason_harmonic(w), "dsl": deseason_local(w)}
    t_out = np.empty((len(VARIANTS), len(base.FUNCTIONALS), len(base.CHOICES)))
    p_out = np.full((len(base.FUNCTIONALS), len(base.CHOICES), len(METHODS)), np.nan)
    zero = np.zeros(1, dtype=np.int64)
    for vi, name in enumerate(VARIANTS):
        nulls = ("day", "week", "local", "year") if name == "raw" else ("day",)
        for k, side in enumerate(base.SIDES):
            g = base.normal_scores(variants[name][k])
            obs = base.set_statistics(g, geo, zero)
            for c in range(len(base.CHOICES)):
                t = float(obs[c][0])
                t_out[vi, k, c] = t
                naive = float(ndtr(-t) if side == 1 else 2 * ndtr(-abs(t)))
                p_out[k, c, METHODS.index(f"{name}_naive")] = naive
            for null_name in nulls:
                shifts = YEAR_SHIFTS if null_name == "year" else base.NULL_SHIFTS[null_name]
                null = base.set_statistics(g, geo, shifts)
                for c in range(len(base.CHOICES)):
                    p_out[k, c, METHODS.index(f"{name}_{null_name}")] = base._pvalue(
                        float(obs[c][0]), null[c], side
                    )
    return t_out, p_out, season_estimate(blocks)


# ------------------------------------------------------------------------------ replicates

_GEO: base.Geometry | None = None
_SPANS: list[tuple[int, int]] = []
_SEGMENTS: dict[str, list[tuple[int, int, float]]] = {}


def _part_b_rep(rep: int) -> tuple[int, F64, F64, F64]:
    """One job-1009364 Part-B replicate, byte for byte, scored by every method."""
    geo = _GEO
    assert geo is not None
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 0]))
    blocks0, saved, _ = base.generate_archive(rng, None, _SPANS, None)
    cells = base.cells_b()
    n = 1 + len(cells)
    t_all = np.empty((n, len(VARIANTS), len(base.FUNCTIONALS), len(base.CHOICES)))
    p_all = np.empty((n, len(base.FUNCTIONALS), len(base.CHOICES), len(METHODS)))
    s_all = np.empty((n, 3))
    t_all[0], p_all[0], s_all[0] = archive_methods(blocks0, geo)
    for ci, cell in enumerate(cells):
        blocks = blocks0.copy()
        erng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 1, ci]))
        base.apply_effect(blocks, cell, _SEGMENTS[cell.label], _SPANS, saved, erng, keep=False)
        t_all[1 + ci], p_all[1 + ci], s_all[1 + ci] = archive_methods(blocks, geo)
    return rep, t_all, p_all, s_all


def _part_c_rep(job: tuple[int, int]) -> tuple[int, F64, F64, F64, float]:
    """One Part-C′ replicate; for the original 16 models, job 1009364's archive exactly."""
    mi, rep = job
    geo = _GEO
    assert geo is not None
    m = MODELS_S[mi]
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 3, mi, rep, 0]))
    srng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 3, mi, rep, 1]))
    built = base.build_structure(m.model, srng)
    extra = extra_multiplier(m)
    bm = m.model
    trivial = not (
        bm.era or bm.diurnal or bm.weekly or bm.seasonal or bm.bursts or extra is not None
    )
    structure = None
    if not trivial:
        structure = built if extra is None else replace(built, var_day=built.var_day * extra)
    probes = None
    if rep == 0:
        per_chunk = base.CHUNK_DAYS * base.BLOCKS_PER_DAY
        picks = srng.choice(base.ARCHIVE_DAYS // base.CHUNK_DAYS, base.N_PROBES)
        probes = [int(c * per_chunk + 7) for c in picks]
    blocks, _, probe_x = base.generate_archive(rng, structure, None, probes)
    t, p, s = archive_methods(blocks, geo)
    worst = base._probe_check(base.window_statistics(blocks), probe_x) if probe_x else math.nan
    return rep, t, p, s, worst


def cmd_run(args: argparse.Namespace) -> int:
    """Run one array task."""
    global _GEO, _SPANS, _SEGMENTS
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    task = int(args.task)
    t0 = time.time()
    _GEO = base.build_geometry(base.load_calendar(Path(args.calendar), check=not args.smoke))
    meta: dict[str, Any] = {"task": task, "workers": args.workers, "n_events": _GEO.n_events}
    ctx = mp.get_context("fork")
    if task < B_TASKS:
        _SPANS = base.effect_spans(_GEO)
        _SEGMENTS = {c.label: base.effect_segments(c, _GEO) for c in base.cells_b()}
        per = int(args.reps) if args.reps else R_B // B_TASKS
        reps = list(range(task * per, (task + 1) * per))
        res: dict[int, tuple[F64, F64, F64]] = {}
        with ctx.Pool(args.workers) as pool:
            for k, (rep, t, p, s) in enumerate(pool.imap_unordered(_part_b_rep, reps), 1):
                res[rep] = (t, p, s)
                print(
                    f"  part B' rep {rep} ({k}/{len(reps)}) [{time.time() - t0:.0f}s]", flush=True
                )
        meta["part"] = "B'"
    else:
        mi = task - B_TASKS
        n_reps = int(args.reps) if args.reps else R_C
        res = {}
        worst = math.nan
        with ctx.Pool(args.workers) as pool:
            jobs = [(mi, r) for r in range(n_reps)]
            for k, (rep, t, p, s, w) in enumerate(pool.imap_unordered(_part_c_rep, jobs), 1):
                res[rep] = (t, p, s)
                if not math.isnan(w):
                    worst = w
                if k % 50 == 0 or k == n_reps:
                    print(
                        f"  part C' {MODELS_S[mi].label} {k}/{n_reps} [{time.time() - t0:.0f}s]",
                        flush=True,
                    )
        meta.update(part="C'", model=MODELS_S[mi].label, probe_max_abs_gap=worst)
        if not worst <= 1e-8:
            (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
            raise SystemExit(f"FATAL: probe check failed or did not run: {worst}")
    order = sorted(res)
    np.savez_compressed(
        out / f"task_{task:02d}.npz",
        reps=np.asarray(order),
        t=np.stack([res[r][0] for r in order]),
        p=np.stack([res[r][1] for r in order]),
        season=np.stack([res[r][2] for r in order]),
    )
    meta["seconds"] = round(time.time() - t0, 1)
    (out / f"task_{task:02d}.json").write_text(json.dumps(meta, indent=1))
    print(f"task {task} done in {meta['seconds']}s", flush=True)
    return 0


# ------------------------------------------------------------------------------ evaluate


def _reject(p: F64, members: tuple[str, ...], alpha: float) -> npt.NDArray[np.bool_]:
    """Bonferroni battery decision; ``p`` is (…, stat, choice, method)."""
    idx = [base.FUNCTIONALS.index(n) for n in members]
    return np.any(p[..., idx, :, :] <= alpha / len(members), axis=-3)


def _adaptive(p: F64, season: F64, tau: float, fix: str) -> F64:
    """p-values of the rule: raw day-shift null if â + 1.96·SE < τ, else the fix."""
    keep = (season[..., 0] + 1.96 * season[..., 2]) < tau
    raw, alt = p[..., METHODS.index("raw_day")], p[..., METHODS.index(fix)]
    return np.where(keep[..., None, None], raw, alt)


def _rates(p: F64, alpha: float) -> dict[str, Any]:
    """Rejection rates for batteries and statistics: name → choice → method."""
    out: dict[str, Any] = {}
    for name, members in {**base.BATTERIES, **{n: (n,) for n in base.FUNCTIONALS}}.items():
        rej = _reject(p, members, alpha)
        out[name] = {
            c: {m: float(rej[:, j, mi].mean()) for mi, m in enumerate(METHODS)}
            for j, c in enumerate(base.CHOICES)
        }
    return out


def _adaptive_rates(p: F64, season: F64, alpha: float) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tau in TAUS:
        for fix in FIXES:
            pa = _adaptive(p, season, tau, fix)  # (rep, stat, choice)
            key = f"tau{tau:g}_{fix}"
            out[key] = {
                "switched": float(np.mean(season[..., 0] + 1.96 * season[..., 2] >= tau)),
            }
            for name, members in {**base.BATTERIES, "H2": ("H2",)}.items():
                idx = [base.FUNCTIONALS.index(n) for n in members]
                rej = np.any(pa[:, idx, :] <= alpha / len(members), axis=1)
                out[key][name] = {c: float(rej[:, j].mean()) for j, c in enumerate(base.CHOICES)}
    return out


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Aggregate every task; compare the reproduced archives with job 1009364."""
    out = Path(args.out)
    res: dict[str, Any] = {"methods": list(METHODS), "part_c": {}, "part_b": {}}
    previous = Path(args.previous) if args.previous else None
    repro: dict[str, float] = {}
    for mi, model in enumerate(MODELS_S):
        f = out / f"task_{B_TASKS + mi:02d}.npz"
        if not f.exists():
            continue
        d = np.load(f)
        p, season = d["p"], d["season"]
        row: dict[str, Any] = {"replicates": int(p.shape[0])}
        for alpha in base.ALPHAS:
            row[f"rates@{alpha}"] = _rates(p, alpha)
            row[f"adaptive@{alpha}"] = _adaptive_rates(p, season, alpha)
        row["season"] = {
            "amp_mean": float(season[:, 0].mean()),
            "amp_sd": float(season[:, 0].std()),
            "se_mean": float(season[:, 2].mean()),
            "peak_doy_median": float(np.median(season[:, 1])),
        }
        res["part_c"][model.label] = row
        if previous is not None and mi < len(base.MODELS_C):
            g = previous / f"task_{1 + base.B_TASKS + mi:02d}.npz"
            if g.exists():
                o = np.load(g)
                common, i_old, i_new = np.intersect1d(o["reps"], d["reps"], return_indices=True)
                gap = np.abs(o["p"][i_old] - p[i_new][..., :4])
                repro[model.label] = float(np.nanmax(gap)) if common.size else math.nan
    ps, ss, rs = [], [], []
    for task in range(B_TASKS):
        f = out / f"task_{task:02d}.npz"
        if f.exists():
            d = np.load(f)
            ps.append(d["p"])
            ss.append(d["season"])
            rs.append(d["reps"])
    if ps:
        p, season = np.concatenate(ps), np.concatenate(ss)
        labels = ["null"] + [c.label for c in base.cells_b()]
        res["part_b"]["replicates"] = int(p.shape[0])
        for ci, label in enumerate(labels):
            res["part_b"][label] = {
                "rates@0.01": _rates(p[:, ci], 0.01),
                "adaptive@0.01": _adaptive_rates(p[:, ci], season[:, ci], 0.01),
                "season_amp_mean": float(season[:, ci, 0].mean()),
            }
        if previous is not None:
            olds = [np.load(previous / f"task_{t:02d}.npz") for t in range(1, 1 + base.B_TASKS)]
            old_p = np.concatenate([o["p"] for o in olds])
            old_r = np.concatenate([o["reps"] for o in olds])
            common, i_old, i_new = np.intersect1d(old_r, np.concatenate(rs), return_indices=True)
            gap = np.abs(old_p[i_old] - p[i_new][..., :4])
            repro["part_b"] = float(np.nanmax(gap)) if common.size else math.nan
    res["reproduction_max_abs_p_gap_vs_1009364"] = repro
    res["tasks"] = {f.stem: json.loads(f.read_text()) for f in sorted(out.glob("task_*.json"))}
    (out / "evaluation.json").write_text(json.dumps(res, indent=1))
    show = ("raw_naive", "raw_day", "raw_year", "dsh_day", "dsl_day")
    print("Type-I at alpha = 0.01, full sets: H2 | T2 (" + " / ".join(show) + ")")
    for label, row in res["part_c"].items():
        r = row["rates@0.01"]
        h2 = "/".join(f"{r['H2']['full'][m]:.3f}" for m in show)
        t2 = "/".join(f"{r['T2']['full'][m]:.3f}" for m in show)
        s = row["season"]
        print(f"  {label:<15} {h2}  |  {t2}   amp {s['amp_mean']:.3f}±{s['amp_sd']:.3f}")
    if res["part_b"]:
        print("Power at alpha = 0.01, T1 | T2 | T2+ (" + " / ".join(show[1:]) + ")")
        for label in res["part_b"]:
            if label == "replicates":
                continue
            r = res["part_b"][label]["rates@0.01"]
            choice = "central" if "concentrated" in label else "full"
            cols = [
                "/".join(f"{r[b][choice][m]:.3f}" for m in show[1:]) for b in ("T1", "T2", "T2+")
            ]
            print(f"  {label:<30} {choice:<8} " + "  |  ".join(cols))
    print("reproduction of job 1009364 (max |p gap|):", json.dumps(repro))
    print(f"wrote {out / 'evaluation.json'}")
    return 0


def main() -> int:
    """Dispatch."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    ru = sub.add_parser("run")
    ru.add_argument("--task", type=int, required=True)
    ru.add_argument("--calendar", required=True)
    ru.add_argument("--out", required=True)
    ru.add_argument("--workers", type=int, default=12)
    ru.add_argument("--reps", type=int, default=0, help="smoke runs only")
    ru.add_argument("--smoke", action="store_true", help="skip the calendar pin (smoke only)")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--out", required=True)
    ev.add_argument("--previous", default="", help="job 1009364's output directory")
    args = parser.parse_args()
    return {"run": cmd_run, "evaluate": cmd_evaluate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
