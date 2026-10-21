r"""Measure max-T against min-p under week shifts, with §5.3's centre, before Phase 4's design is adopted (M4).

Why this exists
---------------
The plan of 2026-10-09 (``docs/preregistration_design_notes.md``), approved by the project lead. M2,
M2b and M3 left R1 reading min-p · H · W, the week-shift null (``docs/phase4_diagnostics.md``
2026-10-08, second entry). Under week shifts the min-p lost 0.035 of mean power to its day-shift twin,
where each rule alone lost 0.007: on 783 positions the smaller of two lattice p-values ties often, and
ties count against the calendar. The single-step max-T compares the larger of the two standardised
statistics instead, which does not tie. This measures it, with the central window the owner chose on
2026-10-09: §5.3's (amendment 2026-10-08, seventh entry), one window per event, in the registered window
holding the event's median registered second.

What it runs
------------
Seven configurations, all H · W: ``full``; ``central`` (each registered window, D2 (b)); ``minp`` and
``maxt`` of the two; ``central53`` (§5.3); ``minp53`` and ``maxt53`` of ``full`` and ``central53``.

- ``m2``: M2's score-level replicates for one of its 20 arms, the same fields (``cd._scores``).
- ``power``: M3's replicates for one task, the same archives (``cp._power_rep``).

The controls
------------
``full``, ``central`` and ``minp`` are M2's and M3's own H · W configurations, computed by the same
engine on the same fields, so each must equal the recorded p exactly, on every replicate and in every
cell, or the task stops. M3's replicates 0–199 still reproduce job 1010189 (``cp``'s own control).

Usage::

    python scripts/study1_phase4_maxt.py check [--calendar C]
    python scripts/study1_phase4_maxt.py m2 --arm A --calendar C --response R --record M2.json \
        --first F --count N --workers W --out FILE
    python scripts/study1_phase4_maxt.py power --task K --calendar C --control-dir D --record M3DIR \
        --reps-per-task 25 --workers W --out DIR
    python scripts/study1_phase4_maxt.py summarise --m2 FILE... --power DIR

Runs at
-------
``991d39d``, the commit M4 ran at. ``power`` reads M3's replicates through
``study1_phase4_combined_power``, whose control stops at HEAD (that script's "Runs at"). The
records reproduce without it: ``summarise`` on ``results/phase4_maxt_2026-10-09/`` gives every
§6.6 figure registered from them (the ``scripts/`` round, lens 1, K4). ``m2`` stops before drawing
at HEAD: the calendar pin admits only the re-registered calendar, and M2's records name the one
before the repairs. Its comparison stands in M4's 20 per-arm records, each controlled on 9,900 of
9,900 replicates identical (``control``; lens 7, V3). ``check`` runs at HEAD.

References
----------
- Westfall, P. H. & Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley (single-step
  max-T and min-P adjusted p-values).
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import socket
import sys
import time
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_combined_design as cd
import study1_phase4_combined_power as cp

from gcpsig.anomaly.enrichment import EventWindow, _group_event_windows, build_aggregate_score_field
from gcpsig.anomaly.scan import WINDOW_SECONDS
from gcpsig.controls.phase4_control_run import load_main_set_calendar, plan_record, production_plan
from gcpsig.controls.phase4_fields import ControlGrid, StructureResponse, score_frame
from gcpsig.controls.runners.phase4_enrichment_control import (
    TYPE_I_ARM_SIZE,
    _headline,
    binomial_fail_at,
    central_position,
    events_digest,
)
from gcpsig.paths.window import centred_window_start

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

CONFIGS: Final[tuple[str, ...]] = (
    "full",
    "central",
    "minp",
    "maxt",
    "central53",
    "minp53",
    "maxt53",
)
#: M2's and M3's configurations this script recomputes, as positions in ``cd.CONFIGS``.
RECORDED: Final[tuple[int, ...]] = tuple(
    cd.CONFIGS.index(c) for c in ("full.H.W", "central.H.W", "minp.H.W")
)
MARGIN: Final[float] = 0.02


# ------------------------------------------------------------------------------- the statistics


def maxt_p(t_a: F64, t_b: F64) -> float:
    """Return the single-step max-T p over the shift group, ties counted against.

    Both statistics are Σ z_e / √M, standardised on the score model's lag correlations (2/3, 1/3),
    so there their larger compares like with like. The real scan's measured lag correlations (0.593,
    0.265) leave SD(T_full) about 0.953 on the registered calendar, against 1 for ``central``, so on
    the scan max-T would lean toward ``central``. The adopted min-p ranks each rule separately and is
    unaffected (the ``scripts/`` round, lens 6, F3). ``#{k : max(T_a(k), T_b(k)) >= max(T_a(0), T_b(0))} / G``; exact under the invariance the
    shift null rests on, as the min-p is.

    References
    ----------
    - Westfall, P. H. & Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley.
    """
    return float(cd.shift_p(np.maximum(t_a, t_b))[0])


def median_second_window(windows: Sequence[EventWindow]) -> EventWindow:
    """Return the registered window holding the event's median registered second (§5.3).

    As ``paths.window.centred_window_start`` selects it (amendment 2026-10-08, seventh entry): the
    windows in (start, end) order, each ``end - start`` seconds long (half-open, so the registry's
    inclusive length), and the ``ceil(S/2)``-th of the ``S`` seconds.
    """
    ws = sorted(windows, key=lambda w: (w.start, w.end))
    lengths = [int((w.end - w.start).total_seconds()) for w in ws]
    median = (sum(lengths) + 1) // 2
    seen = 0
    for w, n in zip(ws, lengths, strict=True):
        seen += n
        if seen >= median:
            return w
    raise AssertionError("unreachable: the median second lies inside the registered seconds")


def central53_sets(events: Sequence[EventWindow], grid: ControlGrid) -> tuple[I64, ...]:
    """Each event's one central window under §5.3: ``central_position`` of its median-second window."""
    grouped = _group_event_windows(events)
    return tuple(
        np.array([central_position(grid, [median_second_window(grouped[eid])])], dtype=np.int64)
        for eid in sorted(grouped)
    )


def read_w(
    f: Any,
    fsets: Sequence[I64],
    csets: Sequence[I64],
    msets: Sequence[I64],
    n_week: int,
    off_w: I64,
) -> F64:
    """Return the seven configurations' p-values (``CONFIGS`` order) for one H field under W."""
    circle = cd.Circle(f.values, f.present, n_week)
    t_f = cd.shift_statistics(circle, fsets, off_w)
    t_c = cd.shift_statistics(circle, csets, off_w)
    t_m = cd.shift_statistics(circle, msets, off_w)
    return np.array(
        [
            cd.shift_p(t_f)[0],
            cd.shift_p(t_c)[0],
            cd.minp_p(t_f, t_c),
            maxt_p(t_f, t_c),
            cd.shift_p(t_m)[0],
            cd.minp_p(t_f, t_m),
            maxt_p(t_f, t_m),
        ]
    )


def _provenance(started: datetime, t0: float, workers: int) -> dict[str, Any]:
    return {
        "git_head": cd._git_head(),
        "host": socket.gethostname(),
        "started": started.isoformat(),
        "wall_s": time.perf_counter() - t0,
        "workers": workers,
    }


# ------------------------------------------------------------------------------- M4a (M2's arms)

_M2: dict[str, Any] = {}


def _m2_one(r: int) -> tuple[int, list[float]]:
    grid = cd._CTX["plan"].grid
    scores, keep = cd._scores(_M2["arm"], r)
    f = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    p = read_w(f, _M2["full"], _M2["central"], _M2["central53"], _M2["n_week"], _M2["off_w"])
    return r, p.tolist()


def cmd_m2(args: argparse.Namespace) -> int:
    """Read one M2 arm's replicates under the seven configurations, against M2's own record."""
    if args.arm not in cd.ARMS:
        raise SystemExit(f"FATAL: unknown arm {args.arm!r}")
    plan = production_plan()
    grid = plan.grid
    events = load_main_set_calendar(Path(args.calendar))
    doc = json.loads(Path(args.response).read_text(encoding="utf-8"))
    if doc["plan"] != plan_record(plan):
        raise SystemExit(f"FATAL: {args.response} was fitted under another plan")
    rec = json.loads(Path(args.record).read_text(encoding="utf-8"))
    if (
        rec["arm"] != args.arm
        or rec["configs"] != list(cd.CONFIGS)
        or rec["events_sha256"] != events_digest(events)
        or rec["first"] > args.first
        or rec["first"] + rec["count"] < args.first + args.count
    ):
        raise SystemExit(f"FATAL: {args.record} is not M2's record of these replicates")
    headline = _headline(events)
    _stream, _model, prof, amp = cd.ARMS[args.arm]
    cd._CTX.update(
        plan=plan,
        response=StructureResponse(**doc["response"]),
        weekday_cov=None if prof is None else cd.fixed_covariates(grid, prof, amp),
    )
    n_week, off_w = cd.week_circle(grid.n_days)
    _M2.update(
        arm=args.arm,
        full=cd.full_sets(headline, grid.start, grid.n_windows),
        central=cd.central_sets(headline, grid),
        central53=central53_sets(headline, grid),
        n_week=n_week,
        off_w=off_w,
    )
    reps = list(range(args.first, args.first + args.count))
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    if args.workers > 1:
        with mp.get_context("fork").Pool(args.workers) as pool:
            res = pool.map(_m2_one, reps, chunksize=1)
    else:
        res = [_m2_one(r) for r in reps]
    res.sort()
    p = np.asarray([x[1] for x in res])
    lo = args.first - rec["first"]
    ref = np.asarray(rec["p"])[lo : lo + args.count][:, list(RECORDED)]
    same = int(np.sum(np.all(p[:, :3] == ref, axis=1)))
    print(f"control against {args.record}: {same} of {len(res)} replicates identical")
    if same != len(res):
        raise SystemExit("FATAL: full, central or min-p · H · W differs from M2's record")
    out = {
        "arm": args.arm,
        "first": args.first,
        "count": args.count,
        "configs": list(CONFIGS),
        "p": p.tolist(),
        "control": {"record": args.record, "compared": len(res), "identical": same},
        "central53": "the registered window holding the median registered second (§5.3)",
        "n_week_circle": n_week,
        "plan": plan_record(plan),
        "events_sha256": events_digest(events),
        "provenance": _provenance(started, t0, args.workers),
    }
    path = Path(args.out)
    with path.open("x", encoding="utf-8") as fh:
        json.dump(out, fh)
    print(f"{args.arm}: {len(res)} replicates in {out['provenance']['wall_s']:.0f} s -> {path}")
    return 0


# ------------------------------------------------------------------------------- M4b (M3's archives)


def _power_reader(scores: F64) -> F64:
    c = cp._CTX
    f = cp._field(scores, c["keep"])
    return read_w(f, c["full"], c["central"], c["central53"], c["n_week"], c["off_w"])


def cmd_power(args: argparse.Namespace) -> int:
    """Read one M3 task's replicates under the seven configurations, against M3's own record."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"task_{args.task:02d}.json"
    if path.exists():
        print(f"task {args.task}: recorded already; skipping")
        return 0
    rec = json.loads((Path(args.record) / f"task_{args.task:02d}.json").read_text(encoding="utf-8"))
    reps = list(range(args.task * args.reps_per_task, (args.task + 1) * args.reps_per_task))
    if rec["reps"] != reps or rec["configs"] != list(cd.CONFIGS):
        raise SystemExit(f"FATAL: M3's task {args.task} record is not these replicates")
    n_events = cp.setup(Path(args.calendar), Path(args.control_dir) if args.control_dir else None)
    cp._CTX.update(
        central53=central53_sets(cp._CTX["events"], cp.GRID),
        reader=_power_reader,
        width=len(CONFIGS),
    )
    jobs = [(r, i == 0) for i, r in enumerate(reps)]
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    if args.workers > 1:
        with mp.get_context("fork").Pool(args.workers) as pool:
            res = pool.map(cp._power_rep, jobs, chunksize=1)
    else:
        res = [cp._power_rep(j) for j in jobs]
    res.sort(key=lambda x: x[0])
    p = np.asarray([x[1] for x in res])
    ref = np.asarray(rec["p"])[:, :, list(RECORDED)]
    same = int(np.sum(np.all(p[:, :, :3] == ref, axis=(1, 2))))
    print(f"control against M3's task {args.task}: {same} of {len(res)} replicates identical")
    if same != len(res):
        raise SystemExit("FATAL: full, central or min-p · H · W differs from M3's record")
    controlled = [r for r, _, c, _ in res if not np.all(np.isnan(c))]
    worst = [w for _, _, _, w in res if not math.isnan(w)]
    if not worst or not max(worst) <= 1e-9:
        raise SystemExit(f"FATAL: the feature check failed or did not run: {worst}")
    record = {
        "task": args.task,
        "reps": reps,
        "cells": rec["cells"],
        "configs": list(CONFIGS),
        "p": p.tolist(),
        "control_reps": controlled,
        "m3_control": {"compared": len(res), "identical": same},
        "feature_check_worst": worst,
        "n_events": n_events,
        "central53": "the registered window holding the median registered second (§5.3)",
        "provenance": _provenance(started, t0, args.workers),
    }
    with path.open("x", encoding="utf-8") as fh:
        json.dump(record, fh)
    print(
        f"task {args.task}: {len(res)} replicates ({len(controlled)} reproduced 1010189 exactly) "
        f"in {record['provenance']['wall_s']:.0f} s -> {path}"
    )
    return 0


# ------------------------------------------------------------------------------- check (M1)


def _brute_p(t: F64) -> F64:
    """Each shift's p by a loop: the share of shifts whose statistic is at least its own."""
    return np.array([np.count_nonzero(t >= t[k]) / t.size for k in range(t.size)])


def _hand_case() -> tuple[list[EventWindow], datetime]:
    """One event of three windows, 600 s, 7,200 s and 300 s: its median second is in the second.

    8,100 seconds, so the median is the 4,050th; the first window holds 600, the first two 7,800.
    The second window starts at t0 + 3,600 s and is 7,200 s long, so its centre is t0 + 7,200 s.
    """
    t0 = pd.Timestamp("2001-03-05 10:00:00", tz="UTC")
    spans = ((0, 600), (3_600, 10_800), (20_000, 20_300))
    events = [
        EventWindow(
            event_id=1, start=t0 + pd.Timedelta(seconds=a), end=t0 + pd.Timedelta(seconds=b)
        )
        for a, b in spans
    ]
    return events, (t0 + pd.Timedelta(seconds=7_200)).to_pydatetime()


def _centre_mismatches(grouped: dict[int, list[EventWindow]], first: bool = False) -> int:
    """Events whose selected window's centre differs from production's ``centred_window_start``."""
    bad = 0
    for ws in grouped.values():
        sel = sorted(ws, key=lambda w: (w.start, w.end))[0] if first else median_second_window(ws)
        reg = [
            (w.start.to_pydatetime(), (w.end - pd.Timedelta(seconds=1)).to_pydatetime()) for w in ws
        ]
        prod = centred_window_start(reg, WINDOW_SECONDS) + timedelta(seconds=WINDOW_SECONDS // 2)
        half = int((sel.end - sel.start).total_seconds()) // 2
        bad += int((sel.start + pd.Timedelta(seconds=half)).to_pydatetime() != prod)
    return bad


def cmd_check(args: argparse.Namespace) -> int:
    """M1 for max-T and the §5.3 window, each comparison shown able to fail."""
    results: dict[str, Any] = {}
    grid, events, f = cd._small_case(20261007, args.days)
    fsets = cd.full_sets(events, grid.start, grid.n_windows)
    msets = central53_sets(events, grid)
    csets = cd.central_sets(events, grid)
    n_week, off_w = cd.week_circle(grid.n_days)
    off_d = cd.day_offsets(grid.n_days)
    for null, n_circle, offs in (("D", f.n_grid_windows, off_d), ("W", n_week, off_w)):
        circle = cd.Circle(f.values, f.present, n_circle)
        t_f = cd.shift_statistics(circle, fsets, offs)
        t_m = cd.shift_statistics(circle, msets, offs)
        b_f = cd._brute(f.values, f.present, n_circle, fsets, offs)
        b_m = cd._brute(f.values, f.present, n_circle, msets, offs)
        results[f"central53_{null}_vs_brute"] = float(np.nanmax(np.abs(t_m - b_m)))
        brute = _brute_p(np.maximum(b_f, b_m))
        results[f"maxt_{null}_vs_brute"] = abs(maxt_p(t_f, t_m) - float(brute[0]))
        results[f"maxt_{null}_all_shifts_vs_brute"] = float(
            np.max(np.abs(cd.shift_p(np.maximum(t_f, t_m)) - brute))
        )
        results[f"able_to_fail_maxt_{null}"] = float(
            np.max(np.abs(cd.shift_p(np.minimum(t_f, t_m)) - brute))
        )
    grouped = _group_event_windows(events)
    results["central53_vs_production_small"] = _centre_mismatches(grouped)
    hand, centre = _hand_case()
    hand_grouped = _group_event_windows(hand)
    sel = median_second_window(hand)
    half = int((sel.end - sel.start).total_seconds()) // 2
    results["central53_hand_case"] = (sel.start + pd.Timedelta(seconds=half)).to_pydatetime() == (
        centre
    )
    results["central53_vs_production_hand"] = _centre_mismatches(hand_grouped)
    results["able_to_fail_first_window"] = _centre_mismatches(hand_grouped, first=True)
    results["central53_not_in_D2b"] = sum(
        int(not set(m.tolist()) <= set(c.tolist())) for m, c in zip(msets, csets, strict=True)
    )
    single = [len(grouped[e]) == 1 for e in sorted(grouped)]
    results["central53_differs_single_window"] = sum(
        int(not np.array_equal(m, c)) for m, c, one in zip(msets, csets, single, strict=True) if one
    )
    ok_calendar = True
    if args.calendar:
        cal_events = _headline(load_main_set_calendar(Path(args.calendar)))
        cal_grouped = _group_event_windows(cal_events)
        multi = {e: w for e, w in cal_grouped.items() if len(w) > 1}
        results["calendar_events"] = len(cal_grouped)
        results["calendar_multi_window"] = len(multi)
        results["calendar_central53_vs_production"] = _centre_mismatches(cal_grouped)
        results["calendar_median_not_first"] = _centre_mismatches(multi, first=True)
        ok_calendar = results["calendar_central53_vs_production"] == 0
    ok = (
        all(results[f"central53_{n}_vs_brute"] <= 1e-12 for n in "DW")
        and all(results[f"maxt_{n}_vs_brute"] == 0.0 for n in "DW")
        and all(results[f"maxt_{n}_all_shifts_vs_brute"] == 0.0 for n in "DW")
        and all(results[f"able_to_fail_maxt_{n}"] > 0.0 for n in "DW")
        and results["central53_vs_production_small"] == 0
        and results["central53_hand_case"]
        and results["central53_vs_production_hand"] == 0
        and results["able_to_fail_first_window"] > 0
        and results["central53_not_in_D2b"] == 0
        and results["central53_differs_single_window"] == 0
        and ok_calendar
    )
    for k, v in results.items():
        print(f"{k:36s} {v}")
    print("CHECK", "PASSED" if ok else "FAILED")
    return 0 if ok else 4


# ------------------------------------------------------------------------------- summarise


def cmd_summarise(args: argparse.Namespace) -> int:
    """Type-I per arm and configuration, power per cell, and the plan's reading."""
    # One file per arm, read at the arm's own count: a second file for an arm replaced the first,
    # and every arm was read against 9,900's line whatever its n (the scripts/ round, lens 3, I4).
    arms: dict[str, F64] = {}
    for path in args.m2:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        if doc["arm"] in arms:
            raise SystemExit(f"FATAL: {doc['arm']} is in more than one file")
        arms[doc["arm"]] = np.asarray(doc["p"])
    print("arm".ljust(20) + " n     " + "".join(f"{c:>11}" for c in CONFIGS))
    above = np.zeros(len(CONFIGS), dtype=bool)
    for arm in cd.ARMS:
        if arm not in arms:
            continue
        p = arms[arm]
        fail_at = binomial_fail_at(int(p.shape[0]), cd.ALPHA, TYPE_I_ARM_SIZE)
        counts = (p < cd.ALPHA).sum(axis=0)
        above |= counts >= fail_at
        cells = "".join(f"{int(c):>10}{'*' if c >= fail_at else ' '}" for c in counts)
        print(f"{arm:20s} {p.shape[0]:5d} {cells}")
    line = binomial_fail_at(9_900, cd.ALPHA, TYPE_I_ARM_SIZE)
    print(f"* = at or above (a)'s line at the arm's n ({line} at 9,900); {len(arms)} arms read")
    calibrated = {c: not bool(above[j]) and len(arms) == 20 for j, c in enumerate(CONFIGS)}
    docs = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(Path(args.power).glob("task_*.json"))
    ]
    pw = np.concatenate([np.asarray(d["p"]) for d in docs])
    cells = docs[0]["cells"]
    print(f"\npower at {cd.ALPHA}, {pw.shape[0]} replicates")
    print("cell".ljust(30) + "".join(f"{c:>11}" for c in CONFIGS))
    for i, cell in enumerate(cells):
        print(
            cell.ljust(30) + "".join(f"{np.mean(pw[:, i, j] < cd.ALPHA):11.3f}" for j in range(7))
        )
    eight = [i for i, c in enumerate(cells) if c.startswith(("netvar", "volatility"))]
    per_rep = (pw[:, eight, :] < cd.ALPHA).mean(axis=1)
    print("mean of eight".ljust(30) + "".join(f"{per_rep[:, j].mean():11.3f}" for j in range(7)))
    d = per_rep[:, CONFIGS.index("maxt53")] - per_rep[:, CONFIGS.index("minp53")]
    rng = np.random.default_rng(20261009)
    boot = d[rng.integers(0, d.size, (20_000, d.size))].mean(axis=1)
    print(
        f"\nmaxt53 - minp53, paired: {d.mean():+.4f} (bootstrap SE {boot.std():.4f}, "
        f"95% {np.quantile(boot, 0.025):+.4f} to {np.quantile(boot, 0.975):+.4f})"
    )
    print("calibrated on all 20 arms:", {c: calibrated[c] for c in ("minp53", "maxt53")})
    if calibrated["maxt53"] and d.mean() >= MARGIN:
        reading = "max-T · H · W (maxt53)"
    elif calibrated["minp53"]:
        reading = "min-p · H · W (minp53)"
    else:
        reading = "neither calibrated: R2, back to the owner"
    print(f"READING: {reading}")
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--days", type=int, default=400)
    c.add_argument("--calendar", default=None)
    c.set_defaults(fn=cmd_check)
    m = sub.add_parser("m2")
    m.add_argument("--arm", required=True)
    m.add_argument("--calendar", required=True)
    m.add_argument("--response", required=True)
    m.add_argument("--record", required=True)
    m.add_argument("--first", type=int, default=0)
    m.add_argument("--count", type=int, required=True)
    m.add_argument("--workers", type=int, default=1)
    m.add_argument("--out", required=True)
    m.set_defaults(fn=cmd_m2)
    w = sub.add_parser("power")
    w.add_argument("--task", type=int, required=True)
    w.add_argument("--calendar", required=True)
    w.add_argument("--control-dir", default=None)
    w.add_argument("--record", required=True)
    w.add_argument("--reps-per-task", type=int, default=25)
    w.add_argument("--workers", type=int, default=1)
    w.add_argument("--out", required=True)
    w.set_defaults(fn=cmd_power)
    s = sub.add_parser("summarise")
    s.add_argument("--m2", nargs="+", required=True)
    s.add_argument("--power", required=True)
    s.set_defaults(fn=cmd_summarise)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
