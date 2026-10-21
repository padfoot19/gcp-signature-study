r"""Check the production §6.6 aggregate against the measurement it was adopted on (amendment 2026-10-10).

Why this exists
---------------
The adopted §6.6 test — the ``full`` and ``central`` (§5.3) rules under whole-week shifts, decided on
their single-step min-p — was measured by ``scripts/study1_phase4_maxt.py`` (M4,
``docs/phase4_diagnostics.md`` 2026-10-09) on its own engine, then built into
``gcpsig.anomaly.enrichment.aggregate_enrichment``. This regenerates M2's score-level replicates (the
same streams, ``study1_phase4_combined_design._scores``), runs the production aggregate on each, and
compares its two rules' p and its min-p with M4's recorded ``full``, ``central53`` and ``minp53``.
They must be identical: the same fields, the same sets, the same arithmetic.

Usage::

    python scripts/study1_phase4_build_conformance.py --calendar C --response R --m4-dir D \
        --arms A,B,... --count N --workers W

``D`` holds M4's per-arm records (``<arm>.json``, configurations in ``study1_phase4_maxt.CONFIGS``
order).

Runs at
-------
``9efc527``, the build it checked. There the calendar pin is still the pre-repair file,
``0a387eb8…``, on which its reference records were made. At HEAD ``load_main_set_calendar`` refuses
that file, and on the registered calendar it stops before drawing a replicate, since each M4 record
names the pre-repair calendar it was made on (lens 4, S4; it reported "0 of 3 identical", as if the
build had drifted). The ``scripts/`` round, lens 1, K4.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_combined_design as cd
import study1_phase4_maxt as m4

from gcpsig.anomaly.enrichment import aggregate_enrichment, build_aggregate_score_field
from gcpsig.controls.phase4_control_run import (
    load_main_set_calendar,
    plan_record,
    production_plan,
)
from gcpsig.controls.phase4_fields import StructureResponse, score_frame
from gcpsig.controls.runners.phase4_enrichment_control import _headline, events_digest

_CTX: dict[str, Any] = {}
#: M4's recorded configurations this compares, as positions in its record.
_COMPARED = tuple(m4.CONFIGS.index(c) for c in ("full", "central53", "minp53"))


def _one(job: tuple[str, int]) -> tuple[int, list[float], int, int]:
    arm, r = job
    grid = _CTX["grid"]
    scores, keep = cd._scores(arm, r)
    f = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    res = aggregate_enrichment(f, _CTX["headline"])
    p = [res.full.p_value, res.central.p_value, res.p_value]
    return r, p, res.n_shifts, res.n_shifts_without_statistic


def main() -> int:
    """Compare the production aggregate with M4's records on each named arm."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--calendar", required=True)
    ap.add_argument("--response", required=True)
    ap.add_argument("--m4-dir", required=True)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--count", type=int, default=50)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    plan = production_plan()
    doc = json.loads(Path(args.response).read_text(encoding="utf-8"))
    if "plan" in doc and doc["plan"] != plan_record(plan):
        raise SystemExit("FATAL: the response was fitted under another plan")
    events = load_main_set_calendar(Path(args.calendar))
    cd._CTX.update(plan=plan, response=StructureResponse(**doc["response"]))
    _CTX.update(grid=plan.grid, headline=_headline(events))
    # Each record names its calendar, as maxt and combined_design check: at HEAD the only loadable
    # calendar is the re-registered one, and the records are on the pre-repair one, so this read
    # "0 of N identical" as if the build had drifted (the scripts/ round, lens 4, S4).
    for arm in args.arms.split(","):
        rec = json.loads((Path(args.m4_dir) / f"{arm}.json").read_text(encoding="utf-8"))
        if rec.get("events_sha256") != events_digest(events):
            raise SystemExit(
                f"FATAL: {arm}'s record is on calendar {rec.get('events_sha256')}, not this one"
            )
    total = same_total = 0
    for arm in args.arms.split(","):
        _s, _m, prof, amp = cd.ARMS[arm]
        cd._CTX["weekday_cov"] = None if prof is None else cd.fixed_covariates(plan.grid, prof, amp)
        jobs = [(arm, r) for r in range(args.count)]
        with mp.get_context("fork").Pool(args.workers) as pool:
            res = sorted(pool.map(_one, jobs, chunksize=1))
        rec = json.loads((Path(args.m4_dir) / f"{arm}.json").read_text(encoding="utf-8"))
        if rec["configs"] != list(m4.CONFIGS) or rec["first"] != 0:
            raise SystemExit(f"FATAL: {arm}'s record is not M4's from replicate 0")
        ref = np.asarray(rec["p"])[: args.count][:, list(_COMPARED)]
        mine = np.asarray([x[1] for x in res])
        same = int(np.sum(np.all(mine == ref, axis=1)))
        total += len(res)
        same_total += same
        shifts = {x[2] for x in res}
        empty = max(x[3] for x in res)
        print(f"{arm}: {same} of {len(res)} identical; shifts {shifts}, without statistic {empty}")
    print(f"TOTAL: {same_total} of {total} identical")
    return 0 if same_total == total else 4


if __name__ == "__main__":
    raise SystemExit(main())
