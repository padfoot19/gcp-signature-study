r"""Measure the combined Phase-4 design's power at GCP scale, on job 1010189's archives with production gaps (M3).

Why this exists
---------------
M3 of the measurement plan the project lead approved on 2026-10-07
(``docs/preregistration_design_notes.md`` 2026-10-07). M2 (``study1_phase4_combined_design.py``) reads
Type-I at score level; this reads power against effects at the GCP's reported size, on the same synthetic
per-second archives every earlier Phase-4 power figure used.

What it runs
------------
Job 1010189's power replicate (``study1_phase4_fullrule_rescue._power_rep``), followed line for line:
the archive from ``study1_phase4_knn_aggregate.generate_with_z``, the 10% holdout as the kNN corpus,
the exact kNN score of every window, and each of the 12 effect cells planted and re-scored where it
touches. Two things change, both production's:

- **Production's gaps.** The holdout windows (the corpus) and the grid's last two positions are not
  scored, as ``gcpsig.anomaly.scan`` never scores them. 1010189 scored every window, holdout included.
- **The statistics.** The scores go through production's ``build_aggregate_score_field`` and are read
  under the 12 configurations of ``study1_phase4_combined_design`` (its engine, imported): rule {full,
  central (each registered window, D2 (b)), min-p} × de-seasonalisation {H, HW} × null {D, W}. The
  archive spans 5,474 days, exactly 782 weeks, so W needs no padding.

The event set is 1010189's ``excl`` (its 2026-09-19 calendar, sha pinned, less every event touching
29 December – 4 January): 409 events, against the registered calendar's 411 headline events (410
before its 2026-10-10 re-registration; the ``scripts/`` round, lens 8, L7).

The control
-----------
For every replicate 1010189 also ran (0–199), the scores are read a second time **without** the gaps,
and production's ``full`` and the engine's ``central`` (first registered window, D2 (a), as 1010189 had
it), both H · D, must reproduce 1010189's stored ``dsh`` · ``excl`` · day p-values exactly in all 13
cells (``--control-dir``). A mismatch stops the task.

Usage::

    python scripts/study1_phase4_combined_power.py run --task K --calendar C --control-dir D \
        --reps-per-task 25 --workers W --out DIR
    python scripts/study1_phase4_combined_power.py summarise DIR

Runs at
-------
``a94fd2f``, the commit M3 ran at. It reads its fields through ``study1_phase4_combined_design``'s
engine, which raises at HEAD (that script's "Runs at"). Its control, ``control_cell``, reads
production's ``aggregate_enrichment`` as job 1010189's ``full`` rule under whole-day shifts; from
``9efc527`` on, production returns the adopted min-p under whole-week shifts, so the control would
stop the task. The ``scripts/`` round, lens 1, K4.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_combined_design as cd
import study1_phase4_fullrule_rescue as rs
import study1_phase4_knn_aggregate as agg
import study1_phase4_targeted_power as base

from gcpsig.anomaly.enrichment import (
    EventWindow,
    aggregate_enrichment,
    build_aggregate_score_field,
)
from gcpsig.controls.phase4_fields import ControlGrid

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

GRID: Final[ControlGrid] = ControlGrid(base.ARCHIVE_EPOCH, base.ARCHIVE_DAYS)
#: 1010189's axes for the control: variant ``dsh``, geometry ``excl``, null ``day``.
_V, _G, _N = rs.VARIANTS.index("dsh"), rs.GEOMETRIES.index("excl"), rs.NULLS.index("day")
_FULL, _CENTRAL = base.CHOICES.index("full"), base.CHOICES.index("central")
_CTX: dict[str, Any] = {}


def excl_events(calendar: list[list[tuple[int, int]]]) -> list[EventWindow]:
    """1010189's ``excl`` event set as event windows, ids in calendar order."""
    keep = rs.keeps(calendar, rs.BUMP_HALF_DAYS)
    epoch = pd.Timestamp(base.ARCHIVE_EPOCH)
    out = []
    for eid, (wins, k) in enumerate(zip(calendar, keep, strict=True)):
        if k:
            for s, t in wins:
                out.append(
                    EventWindow(
                        event_id=eid,
                        start=epoch + pd.Timedelta(seconds=s),
                        end=epoch + pd.Timedelta(seconds=t),
                    )
                )
    return out


def _field(scores: F64, keep: npt.NDArray[np.bool_]) -> Any:
    starts = GRID.window_starts()
    frame = pd.DataFrame({"window_start": starts[keep], "score": scores[keep]})
    return build_aggregate_score_field(frame, start_date=GRID.start, end_date=GRID.end)


def read_cell(scores: F64) -> F64:
    """Return the 12 configurations' p-values for one cell's scores, under production's gaps."""
    f_h = _field(scores, _CTX["keep"])
    f_hw = cd.reseasoned_field(f_h, weekday_terms=True)
    args = (
        _CTX["events"],
        _CTX["full"],
        _CTX["central"],
        _CTX["off_d"],
        _CTX["n_week"],
        _CTX["off_w"],
    )
    p_h, _, _ = cd.read_field(f_h, *args)
    p_hw, _, _ = cd.read_field(f_hw, *args)
    return np.concatenate([p_h, p_hw])


def control_cell(scores: F64) -> tuple[float, float]:
    """``full`` and first-window ``central`` at H · D with every window scored, as 1010189 read them."""
    f = _field(scores, np.ones(scores.size, dtype=bool))
    p_full = aggregate_enrichment(f, _CTX["events"]).p_value
    t_c = cd.shift_statistics(
        cd.Circle(f.values, f.present, f.n_grid_windows), _CTX["central_first"], _CTX["off_d"]
    )
    return p_full, float(cd.shift_p(t_c)[0])


def _power_rep(job: tuple[int, bool]) -> tuple[int, F64, F64, float]:
    """One replicate: ``(rep, p[13, 12], control[13, 2], feature-check worst)``, as 1010189's."""
    rep, check = job
    rng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 0]))
    probes = agg._probes(np.random.default_rng([agg.SEED_KNN, 7, rep])) if check else None
    blocks, zb, saved, probe_x = agg.generate_with_z(rng, None, _CTX["spans"], probes)
    worst = agg._feature_check(zb, probe_x) if check else math.nan
    key = [agg.SEED_KNN, 2, rep]
    mu, w, corpus = agg._corpus(zb, key)
    holdout = np.sort(
        np.random.default_rng(np.random.SeedSequence(key)).choice(
            base.N_BLOCKS, agg._N_CORPUS[0], replace=False
        )
    )
    keep = np.ones(base.N_BLOCKS, dtype=bool)
    keep[holdout] = False
    keep[-2:] = False
    _CTX["keep"] = keep
    everything = np.arange(base.N_BLOCKS, dtype=np.int64)
    scores0 = agg.score_windows(zb, everything, mu, w, corpus)
    cells = agg.power_cells()
    want_control = rep in _CTX["stored"]
    # A caller may read other statistics from the same scores (``study1_phase4_maxt.py``).
    reader = _CTX.get("reader", read_cell)
    p_all = np.empty((1 + len(cells), _CTX.get("width", len(cd.CONFIGS))))
    ctl = np.full((1 + len(cells), 2), np.nan)
    p_all[0] = reader(scores0)
    if want_control:
        ctl[0] = control_cell(scores0)
    dummy = np.empty_like(blocks)
    for j, (ci, cell) in enumerate(cells, start=1):
        erng = np.random.default_rng(np.random.SeedSequence([base.SEED_ARCHIVE, 2, rep, 1, ci]))
        kept = base.apply_effect(
            dummy, cell, _CTX["segments"][cell.label], _CTX["spans"], saved, erng, keep=True
        )
        zc = zb.copy()
        for i, (s0, s1) in enumerate(_CTX["spans"]):
            zc[s0 // base.STRIDE_SECONDS : s1 // base.STRIDE_SECONDS] = agg.z_blocks(kept[i])
        touched = [
            np.arange(s // base.STRIDE_SECONDS - 2, -(-t // base.STRIDE_SECONDS), dtype=np.int64)
            for s, t, _ in _CTX["segments"][cell.label]
        ]
        aff = np.unique(np.concatenate(touched) % base.N_BLOCKS)
        scores = scores0.copy()
        scores[aff] = agg.score_windows(zc, aff, mu, w, corpus)
        p_all[j] = reader(scores)
        if want_control:
            ctl[j] = control_cell(scores)
    if want_control:
        ref = _CTX["stored"][rep]
        if not np.array_equal(ctl, ref):
            raise SystemExit(
                f"FATAL: replicate {rep} does not reproduce 1010189: max |diff| "
                f"{float(np.nanmax(np.abs(ctl - ref)))}"
            )
    return rep, p_all, ctl, worst


def load_stored(control_dir: Path) -> dict[int, F64]:
    """1010189's stored ``dsh`` · ``excl`` · day p-values, ``(13, 2)`` (full, central) per replicate."""
    out: dict[int, F64] = {}
    for task in range(rs.POWER_TASKS):
        path = control_dir / f"task_{task:02d}.npz"
        if not path.exists():
            continue
        z = np.load(path)
        for i, rep in enumerate(z["reps"]):
            out[int(rep)] = z["p"][i, :, _V, _G, [_FULL, _CENTRAL], _N].T.copy()
    return out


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


def setup(calendar: Path, control_dir: Path | None) -> int:
    """Check the frozen generators and fill ``_CTX`` for :func:`_power_rep`; return the event count."""
    cal = base.load_calendar(calendar)
    geos = rs.geometries(cal)
    agg.feature_map()
    gap = agg.reproduction_check()
    if gap != 0.0:
        raise SystemExit(f"FATAL: the hooked generator differs from the frozen one by {gap}")
    events = excl_events(cal)
    if len({e.event_id for e in events}) != geos["excl"].n_events:
        raise SystemExit("FATAL: the excl event set differs from 1010189's")
    n_week, off_w = cd.week_circle(GRID.n_days)
    if n_week != GRID.n_windows:
        raise SystemExit("FATAL: the archive is not a whole number of weeks")
    _CTX.update(
        spans=base.effect_spans(geos["all"]),
        segments={c.label: base.effect_segments(c, geos["all"]) for c in base.cells_b()},
        events=events,
        full=cd.full_sets(events, GRID.start, GRID.n_windows),
        central=cd.central_sets(events, GRID),
        central_first=cd.central_first_sets(events, GRID),
        off_d=cd.day_offsets(GRID.n_days),
        n_week=n_week,
        off_w=off_w,
        stored=load_stored(control_dir) if control_dir else {},
    )
    return int(geos["excl"].n_events)


def cmd_run(args: argparse.Namespace) -> int:
    """Run one task's replicates and write its record."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"task_{args.task:02d}.json"
    if path.exists():
        print(f"task {args.task}: recorded already; skipping")
        return 0
    n_events = setup(Path(args.calendar), Path(args.control_dir) if args.control_dir else None)
    reps = list(range(args.task * args.reps_per_task, (args.task + 1) * args.reps_per_task))
    jobs = [(r, i == 0) for i, r in enumerate(reps)]
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    if args.workers > 1:
        with mp.get_context("fork").Pool(args.workers) as pool:
            res = pool.map(_power_rep, jobs, chunksize=1)
    else:
        res = [_power_rep(j) for j in jobs]
    res.sort(key=lambda x: x[0])
    controlled = [r for r, _, c, _ in res if not np.all(np.isnan(c))]
    record = {
        "task": args.task,
        "reps": [r for r, _, _, _ in res],
        "cells": ["null"] + [c.label for _, c in agg.power_cells()],
        "configs": list(cd.CONFIGS),
        "p": [p.tolist() for _, p, _, _ in res],
        "control_reps": controlled,
        "feature_check_worst": [w for _, _, _, w in res if not math.isnan(w)],
        "n_events": n_events,
        "central_definition": "each registered window (D2 (b))",
        "provenance": {
            "git_head": _git_head(),
            "host": socket.gethostname(),
            "started": started.isoformat(),
            "wall_s": time.perf_counter() - t0,
            "workers": args.workers,
        },
    }
    worst = record["feature_check_worst"]
    if not worst or not max(worst) <= 1e-9:
        raise SystemExit(f"FATAL: the feature check failed or did not run: {worst}")
    with path.open("x", encoding="utf-8") as fh:
        json.dump(record, fh)
    print(
        f"task {args.task}: {len(res)} replicates ({len(controlled)} reproduced 1010189 exactly) "
        f"in {record['provenance']['wall_s']:.0f} s -> {path}"
    )
    return 0


def cmd_summarise(args: argparse.Namespace) -> int:
    """Power at 0.01 per cell and configuration, over every task in the directory."""
    docs = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in sorted(Path(args.dir).glob("task_*.json"))
    ]
    p = np.concatenate([np.asarray(d["p"]) for d in docs])
    cells, configs = docs[0]["cells"], docs[0]["configs"]
    print(f"{p.shape[0]} replicates")
    print("cell".ljust(30) + "".join(f"{c:>13}" for c in configs))
    for i, cell in enumerate(cells):
        print(
            cell.ljust(30)
            + "".join(f"{np.mean(p[:, i, j] < cd.ALPHA):13.3f}" for j in range(len(configs)))
        )
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--task", type=int, required=True)
    r.add_argument("--calendar", required=True)
    r.add_argument("--control-dir", default=None)
    r.add_argument("--reps-per-task", type=int, default=25)
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--out", required=True)
    r.add_argument("--n-corpus", type=int, default=None, help="smoke tests only")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summarise")
    s.add_argument("dir")
    s.set_defaults(fn=cmd_summarise)
    args = ap.parse_args()
    if getattr(args, "n_corpus", None):
        agg._N_CORPUS[0] = int(args.n_corpus)
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
