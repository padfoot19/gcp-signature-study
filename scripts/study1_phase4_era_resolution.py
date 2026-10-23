"""Whether the repaired `full` rule is calibrated under era drift — the cell job 1010189 left open.

Why this exists
---------------
Job 1010189 (``docs/phase4_diagnostics.md`` 2026-09-23) found that excluding the New-Year events repairs
the `full` window rule on every New-Year bump size, and that with harmonic de-seasonalisation added
(``dsh`` · ``excl``) it has the right profile on every model but one. Under ``era_1`` the excluded-event
test read 7 of 200 at alpha = 0.01 against 2 expected — while the whole p-value distribution was
uniform, the paired p-values tracked the passing all-events set at Spearman 0.978, and a first-order
model at the era size measured from the run itself predicted 0.011. Unresolved, leaning noise. On
2026-09-23 the project lead chose to settle it before deciding Phase 4's design.
**Nothing is gated and no protocol text moves.**

Two design rules, both fixed before any replicate
-------------------------------------------------
- **The replicates that raised the question do not vote on the answer.** The decision uses fresh
  archives only. They are replicates **1000–2199** rather than 200–1199: jobs 1009364 and 1009481
  generated ``era_1`` archives 0–999 from this seed family (``SeedSequence([SEED_ARCHIVE, 3, 2, rep,
  ...])``) and read them with the targeted statistics, so starting at 1000 means no archive in the
  decision set has been read by any statistic in this project. It costs nothing.
- **The reading is sized to its own resolution.** 1010189's bar was not — a perfectly calibrated
  repair would have passed it 22% of the time. This one reads three ways per alpha, from counts over
  the 1,200 fresh replicates:

  ============  ========================================  ======================================
  reading       rule                                       alpha 0.01 / alpha 0.05
  ============  ========================================  ======================================
  INFLATED      one-sided binomial tail <= 0.005           count >= 23  /  count >= 81
  NOMINAL       one-sided 95% Clopper–Pearson upper bound  count <= 15  /  count <= 69
                within 0.02 / 0.07
  UNRESOLVED    neither
  ============  ========================================  ======================================

  Consequences, computed before the run: a truly calibrated cell reads NOMINAL at both levels with
  probability 0.781 and INFLATED at either with at most 0.008; a true rate of 0.035 — the one
  observed — reads INFLATED at alpha = 0.01 with probability 1.000; a true 0.020 with 0.610.

**The decision cell** is ``dsh`` · ``excl`` · ``full`` · day null, the combination put to the lead.
The verdict is ERA-INFLATED if it reads INFLATED at either alpha, ERA-NOMINAL if NOMINAL at both,
UNRESOLVED otherwise. ``raw`` · ``excl`` — the cell that raised the flag — and every other cell are
reported and decide nothing.

**The audit.** Task 0 re-runs ``era_1`` replicates 0–49 through the same path, and ``evaluate``
compares their p-values with job 1010189's task 28 in every cell and prints EXACT or DIFFERS. It is
how a reader checks that this script calls the frozen code the way 1010189 did. The verdict does
not wait on it: ``evaluate`` writes one when the audit DIFFERS or was not run, so read the audit
line first. The recorded run's audit was EXACT. *(Corrected 2026-10-23: this said the p-values
"must" equal, as if the verdict depended on it. The ``scripts/`` round, chunk 4a, lens 2, C7, as
chunk 2's C9 found in ``fullrule_rescue``.)*

**Before any re-run** (the ``scripts/`` round, chunk 4a, lens 3, I4): ``evaluate`` reads each
``task_XX.npz`` by name and never its ``task_XX.json``. A ``run`` that fails its feature check
after the pool finishes records the failure in the json and leaves an earlier npz in place;
``--smoke`` (which skips the calendar pin) is recorded in neither file, and ``--n-corpus`` only in
the json. So a verdict can come from stale, smoke or failed task files without saying so. The
recorded run's 25 metas are uniform (n_corpus 157,651, model ``era_1``, reproduction gap 0.0,
feature check ≤ 1.06e-14), and its driver passes none of those options. A re-run should have
``evaluate`` read each json and refuse one missing, another model or corpus, or a failed check.
``evaluate`` also replaces ``evaluation.json`` in place, and without ``--previous`` it drops the
audit silently; a re-run should refuse an existing evaluation and record "audit: not run" (lens 8,
L2).

The frozen code is called, not copied: ``study1_phase4_fullrule_rescue`` (unchanged since
``ec6f8b4``) supplies the replicate, the geometries, the aggregation and the startup checks, and
through it the generators and the scoring path 1010189 ran.

Usage::

    # Atlas: scripts/hpc/calibration/study1_phase4_era_resolution.pbs (array 0-24)
    python scripts/study1_phase4_era_resolution.py run --task I --calendar C --out DIR
    uv run python scripts/study1_phase4_era_resolution.py evaluate --out DIR --previous DIR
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
from pathlib import Path
from typing import Any, Final

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_fullrule_rescue as m

agg, base = m.agg, m.base

MODEL: Final[str] = "era_1"
AUDIT_REPS: Final[tuple[int, int]] = (0, 50)
FRESH_FIRST: Final[int] = 1000
N_FRESH: Final[int] = 1200
PER_TASK: Final[int] = 50
N_TASKS: Final[int] = 1 + N_FRESH // PER_TASK
#: The 1010189 task holding era_1 replicates 0-49, which the audit must reproduce.
PREVIOUS_AUDIT_TASK: Final[int] = 28

DECISION: Final[tuple[str, str, str, str]] = ("dsh", "excl", "full", "day")
SECONDARY: Final[tuple[str, str, str, str]] = ("raw", "excl", "full", "day")
PER_TEST_FALSE: Final[float] = 0.005
TOLERANCE: Final[dict[float, float]] = {0.01: 0.02, 0.05: 0.07}
#: The thresholds the rule implies at N_FRESH, pinned so a change to either is caught.
PINNED: Final[dict[float, tuple[int, int]]] = {0.01: (23, 15), 0.05: (81, 69)}


def thresholds(n: int = N_FRESH) -> dict[float, tuple[int, int]]:
    """Return ``{alpha: (inflated_at_or_above, nominal_at_or_below)}`` from the stated rule."""
    out: dict[float, tuple[int, int]] = {}
    for a, tol in TOLERANCE.items():
        inflated = next(k for k in range(n + 1) if stats.binom.sf(k - 1, n, a) <= PER_TEST_FALSE)
        nominal = max(
            k for k in range(n + 1) if k < n and stats.beta.ppf(0.95, k + 1, n - k) <= tol
        )
        out[a] = (inflated, nominal)
    return out


def read(count: int, alpha: float) -> str:
    """Return INFLATED, NOMINAL or UNRESOLVED for a rejection count at ``alpha``."""
    inflated, nominal = PINNED[alpha]
    if count >= inflated:
        return "INFLATED"
    if count <= nominal:
        return "NOMINAL"
    return "UNRESOLVED"


def verdict(readings: dict[float, str]) -> str:
    """Combine the two alpha readings of the decision cell."""
    if "INFLATED" in readings.values():
        return "ERA-INFLATED"
    if all(r == "NOMINAL" for r in readings.values()):
        return "ERA-NOMINAL"
    return "UNRESOLVED"


def task_reps(task: int) -> list[int]:
    """Return the replicate numbers one array task runs."""
    if task == 0:
        return list(range(*AUDIT_REPS))
    first = FRESH_FIRST + (task - 1) * PER_TASK
    return list(range(first, first + PER_TASK))


def _index(cell: tuple[str, str, str, str]) -> tuple[int, int, int, int]:
    v, g, c, n = cell
    return m.VARIANTS.index(v), m.GEOMETRIES.index(g), base.CHOICES.index(c), m.NULLS.index(n)


def cmd_check(args: argparse.Namespace) -> int:
    """Run the rescue script's startup checks and confirm the pinned thresholds."""
    status = m.cmd_check(args)
    got = thresholds()
    ok = got == PINNED and N_TASKS == 25 and all(len(task_reps(t)) == 50 for t in range(N_TASKS))
    print(f"thresholds from the rule {got}; pinned {PINNED}; plan ok {ok}")
    return status if ok else 3


def cmd_run(args: argparse.Namespace) -> int:
    """Run one array task through the frozen replicate of job 1010189."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    task = int(args.task)
    t0 = time.time()
    if args.n_corpus:
        agg._N_CORPUS[0] = int(args.n_corpus)
    m._GEOS = m.geometries(base.load_calendar(Path(args.calendar), check=not args.smoke))
    agg.feature_map()
    meta: dict[str, Any] = {"task": task, "workers": args.workers, "n_corpus": agg._N_CORPUS[0]}
    gap = agg.reproduction_check()
    meta["reproduction_h2_gap"] = gap
    if gap != 0.0:
        raise SystemExit(f"FATAL: the hooked generator differs from the frozen one by {gap}")
    checks = m.dsy_check()
    if not m._dsy_ok(checks):
        raise SystemExit(f"FATAL: the dsy check failed: {checks}")
    reps = task_reps(task)[: int(args.reps)] if args.reps else task_reps(task)
    meta.update(model=MODEL, first_rep=reps[0], part="audit" if task == 0 else "fresh")
    jobs = [(MODEL, r, i == 0) for i, r in enumerate(reps)]
    res: dict[int, tuple[Any, Any]] = {}
    worst = math.nan
    with mp.get_context("fork").Pool(args.workers) as pool:
        for n, (rep, t, p, wv) in enumerate(pool.imap_unordered(m._type1_rep, jobs), start=1):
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


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Audit against job 1010189, then read the decision cell over the fresh replicates only."""
    out = Path(args.out)
    result: dict[str, Any] = {"thresholds": {str(a): list(v) for a, v in PINNED.items()}}
    if (out / "task_00.npz").exists() and args.previous:
        mine = np.load(out / "task_00.npz")
        theirs = np.load(Path(args.previous) / f"task_{PREVIOUS_AUDIT_TASK:02d}.npz")
        pos = {int(r): i for i, r in enumerate(theirs["reps"])}
        rows = [pos[int(r)] for r in mine["reps"]]
        diff = float(np.abs(mine["p"] - theirs["p"][rows]).max())
        result["audit"] = {
            "replicates": len(rows),
            "worst_p_difference": diff,
            "exact": diff == 0.0,
        }
        print(
            f"audit vs 1010189 task {PREVIOUS_AUDIT_TASK}: {len(rows)} replicates, every cell, "
            f"worst p difference {diff} -> {'EXACT' if diff == 0.0 else 'DIFFERS'}"
        )
    parts = [
        np.load(out / f"task_{t:02d}.npz")
        for t in range(1, N_TASKS)
        if (out / f"task_{t:02d}.npz").exists()
    ]
    if not parts:
        print("no fresh replicates yet")
        (out / "evaluation.json").write_text(json.dumps(result, indent=1))
        return 0
    reps = np.concatenate([q["reps"] for q in parts])
    p = np.concatenate([q["p"] for q in parts])
    complete = reps.size == N_FRESH and set(reps.tolist()) == set(
        range(FRESH_FIRST, FRESH_FIRST + N_FRESH)
    )
    result["fresh_replicates"] = int(reps.size)
    result["complete"] = complete
    for name, cell in (("decision", DECISION), ("secondary", SECONDARY)):
        pv = p[(slice(None), *_index(cell))]
        counts = {a: int((pv <= a).sum()) for a in PINNED}
        readings = {a: read(c, a) for a, c in counts.items()}
        # A partial run prints counts but no verdict: the thresholds are sized for N_FRESH.
        final = verdict(readings) if complete else None
        result[name] = {
            "cell": "/".join(cell),
            "counts": {str(a): c for a, c in counts.items()},
            "readings": {str(a): r for a, r in readings.items()} if complete else None,
            "verdict": final,
            "ks_uniform_p": float(stats.kstest(pv, "uniform").pvalue),
        }
        label = "DECISION " if name == "decision" else "secondary"
        shown = "  ".join(
            f"a={a}: {counts[a]}/{reps.size}" + (f" {readings[a]}" if complete else "")
            for a in PINNED
        )
        tail = f"-> {final}" if complete else "-> no verdict (partial)"
        print(
            f"{label} {'/'.join(cell):<22} {shown}  {tail}  (KS {result[name]['ks_uniform_p']:.3f})"
        )
    if not complete:
        print(
            f"PARTIAL: {reps.size} of {N_FRESH} fresh replicates — the thresholds are sized for "
            f"{N_FRESH}, so this reading is not the pre-committed one"
        )
    rates = {}
    for vi, v in enumerate(m.VARIANTS):
        for gi, g in enumerate(m.GEOMETRIES):
            for ci, c in enumerate(base.CHOICES):
                for ni, n in enumerate(m.NULLS):
                    pv = p[:, vi, gi, ci, ni]
                    rates[f"{v}/{g}/{c}/{n}"] = [float((pv <= a).mean()) for a in PINNED]
    result["all_cells"] = rates
    (out / "evaluation.json").write_text(json.dumps(result, indent=1))
    print(f"wrote {out / 'evaluation.json'}")
    return 0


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
