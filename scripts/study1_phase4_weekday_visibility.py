r"""Measure whether a weekday profile that inflates the §6.6 headline shows in Outcome 5's Q.

Why this exists
---------------
``scripts/study1_phase4_weekday_profiles.py`` measured (``docs/phase4_diagnostics.md`` 2026-10-07,
second entry) that a Tuesday-low or Friday-high weekday profile, at the size of (a-ii)'s weekly model,
inflates the headline's Type-I at 0.01 four- to sixfold. The real archive's weekday structure is
unknown. This reads the label-free statistic the protocol already computes on the real archive —
Outcome 5's Box–Pierce Q of the de-seasonalised daily means over day lags 1–7, band 18.42
(§6.6, §7.4) — on the same fields, to say whether a profile strong enough to matter would announce
itself there.

What it runs
------------
The weekday-profile replicate of ``study1_phase4_weekday_profiles.py`` (weekly_1's streams as they
were until 2026-10-21, ``DESIGN_MEASUREMENT_STREAMS``; the fitted response), with the profile scaled by ``--amplitudes``, through
``build_aggregate_score_field`` and ``cross_day_structure``. A handful of replicates per cell: this is a
visibility reading, not a rate.

Usage::

    python scripts/study1_phase4_weekday_visibility.py --calendar C --response R --replicates 3 \
        --amplitudes 0 0.1 0.3 1 --workers 6
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.anomaly.enrichment import build_aggregate_score_field, cross_day_structure
from gcpsig.controls.phase4_control_run import plan_record, production_plan
from gcpsig.controls.phase4_fields import (
    A_W,
    RealisedStructure,
    StructureResponse,
    covariates_from,
    null_substrate_scores,
    production_keep_mask,
    score_frame,
    structured_scores,
)
from gcpsig.controls.runners.phase4_enrichment_control import DESIGN_MEASUREMENT_STREAMS

_PROFILES = ("weekend", "tuesday_low", "friday_high")
_CONTEXT: dict[str, Any] = {}


def _rng(seed: int, stream: str, replicate: int) -> np.random.Generator:
    """Draw as recorded: the control's stream for ``stream`` until 2026-10-21 (amendment 2026-10-21)."""
    return np.random.default_rng([seed, DESIGN_MEASUREMENT_STREAMS[stream], replicate])


def _profile(name: str) -> np.ndarray:
    # The same three profiles as study1_phase4_weekday_profiles.profile, imported by path rather than
    # copied. (This said the pinned script "stays byte-identical"; amendment 2026-10-21 edited its
    # stream helper, and its ``profile`` is unchanged: the scripts/ round, lens 2, C7.)
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "wdp", Path(__file__).with_name("study1_phase4_weekday_profiles.py")
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return np.asarray(mod.profile(name), dtype=np.float64)


def _one(job: tuple[str, float, int]) -> tuple[str, float, int, float]:
    name, amp, r = job
    plan = _CONTEXT["plan"]
    grid = plan.grid
    rng = _rng(plan.seed, "weekly_1", r)
    scores = null_substrate_scores(grid.n_windows, rng)
    keep = production_keep_mask(grid.n_windows, rng)
    if amp:
        var_day = 1.0 + amp * A_W * _CONTEXT["profiles"][name][_CONTEXT["weekday"]]
        zeros = np.zeros(grid.n_days)
        none = np.empty(0, dtype=np.int64)
        cov = covariates_from(RealisedStructure(grid, var_day, zeros, zeros, 0.0, none, none))
        scores = structured_scores(scores, cov, _CONTEXT["response"])
    field_ = build_aggregate_score_field(
        score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
    )
    q = cross_day_structure(field_)
    return name, amp, r, float("nan") if q is None else float(q)


def main() -> int:
    """Print Outcome 5's Q for each profile, size and replicate."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--calendar", required=True, help="checked for presence only; Q reads no event")
    ap.add_argument("--response", required=True)
    ap.add_argument("--replicates", type=int, default=3)
    ap.add_argument("--amplitudes", type=float, nargs="+", default=[0.0, 0.1, 0.3, 1.0])
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    Path(args.calendar).stat()
    plan = production_plan()
    doc = json.loads(Path(args.response).read_text(encoding="utf-8"))
    if doc["plan"] != plan_record(plan):
        raise SystemExit(f"FATAL: {args.response} was fitted under another plan")
    grid = plan.grid
    _CONTEXT.update(
        plan=plan,
        response=StructureResponse(**doc["response"]),
        profiles={n: _profile(n) for n in _PROFILES},
        weekday=np.array([(grid.start + timedelta(days=d)).weekday() for d in range(grid.n_days)]),
    )
    jobs = [
        (n, a, r)
        for a in args.amplitudes
        for n in (_PROFILES if a else ("none",))
        for r in range(args.replicates)
    ]
    if args.workers > 1:
        with mp.get_context("fork").Pool(args.workers) as pool:
            out = pool.map(_one, jobs, chunksize=1)
    else:
        out = [_one(j) for j in jobs]
    for name, amp, r, q in out:
        print(f"{name:<12} amplitude {amp:<4g} replicate {r}: Q = {q:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
