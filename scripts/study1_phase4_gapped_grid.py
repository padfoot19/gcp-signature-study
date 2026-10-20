r"""Whether the production Phase-4 aggregate stays calibrated when the scan leaves windows unscored.

Why this exists
---------------
On 2026-09-25 the project lead kept the scan's rule that the 10% variance-norm holdout is fit-only
and never scored, and ruled that an event with no scored window at a position is dropped there
(``docs/amendments.md`` 2026-09-25, seventh entry). The aggregate was measured — jobs 1009608, 1010189
and 1011217 — on a grid where every window was scored, so neither rule was ever exercised. This
measures what they change, on the production code
(:func:`gcpsig.anomaly.enrichment.aggregate_enrichment`), at production scale, on the real event
calendar.

Design, fixed before any replicate
----------------------------------
- **Scores:** a moving-sum field, ``score_w = (b_w + b_{w+1} + b_{w+2}) / sqrt 3`` over iid unit
  300-s blocks — a window covering three blocks. It is exactly the correlation structure the §6.6
  standardisation assumes, so under H0 every event's ``z`` has unit variance and **Var(T) = 1 on
  either grid**. If the present-set standardisation were wrong under gaps, Var(T) would show it
  before a rejection rate did.
- **Two grids per replicate, on the same scores:** complete (every window scored — the construction
  the measurements ran), and production's (a uniform 10% holdout, drawn without replacement as
  :func:`gcpsig.anomaly.scan.fit_holdout_scorer` draws it, plus the last two grid positions, whose
  windows would overrun the span and which the scan never emits).
- **Type-I:** 1,000 replicates, no effect. **Power:** 400 replicates with every event's windows
  raised by ``delta`` in score units, a spread effect; ``delta`` fixed by a pilot to put the
  complete grid's power near 0.7, where a loss is visible. The power comparison is paired: the two
  grids see the same scores and differ only in which windows exist.
- The event set is the real calendar's 443 events, all of them — this checks the gap rule, not the
  event arms. Seed 20260925.

What it cannot establish
------------------------
The real archive's gaps are not uniform: outages cluster in time. This measures the uniform holdout
and the two end positions, not a structured outage pattern, which only the real archive has.

Usage::

    uv run python scripts/study1_phase4_gapped_grid.py run --part type1 --first 0 --count 250 \
        --workers 6 --calendar CAL --out DIR
    uv run python scripts/study1_phase4_gapped_grid.py run --part power --delta D ...
    uv run python scripts/study1_phase4_gapped_grid.py evaluate --out DIR

Runs at
-------
``a22c843``, where it was written and run (``docs/phase4_diagnostics.md`` 2026-09-25, second
entry). From ``9efc527`` on, ``aggregate_enrichment``'s result has no ``statistic`` or ``n_events``,
which ``_one`` reads, so it raises at HEAD. Its measurement is of the replaced test, superseded by
amendment 2026-10-10. The ``scripts/`` round, lens 1, K4.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_phase4_targeted_power as base

from gcpsig.anomaly.enrichment import (
    EventWindow,
    aggregate_enrichment,
    build_aggregate_score_field,
)
from gcpsig.anomaly.scan import HOLDOUT_FRACTION

SEED = 20260925
PART_ID = {"type1": 1, "power": 2}
_STATE: dict[str, Any] = {}


def _setup(calendar_path: str) -> None:
    calendar = base.load_calendar(Path(calendar_path), check=False)
    epoch = pd.Timestamp(base.ARCHIVE_EPOCH)
    n = base.N_BLOCKS
    starts = pd.Series(pd.date_range(epoch, periods=n, freq="300s"))
    events = [
        EventWindow(i, epoch + timedelta(seconds=int(s)), epoch + timedelta(seconds=int(t)))
        for i, wins in enumerate(calendar)
        for s, t in wins
    ]
    inside = np.zeros(n, dtype=bool)
    for wins in calendar:
        for s, t in wins:
            lo = max(0, (s - base.WINDOW_SECONDS) // base.STRIDE_SECONDS + 1)
            hi = min(n - 1, -(-t // base.STRIDE_SECONDS) - 1)
            inside[lo : hi + 1] = True
    _STATE.update(
        starts=starts,
        events=events,
        inside=inside,
        epoch=epoch.to_pydatetime(),
        end=(epoch + timedelta(days=base.ARCHIVE_DAYS)).to_pydatetime(),
    )


def _one(job: tuple[str, int, float]) -> dict[str, Any]:
    part, rep, delta = job
    n = base.N_BLOCKS
    rng = np.random.default_rng([SEED, PART_ID[part], rep])
    b = rng.standard_normal(n + 2)
    scores = (b[:-2] + b[1:-1] + b[2:]) / np.sqrt(3.0)
    if delta:
        scores = scores + delta * _STATE["inside"]
    holdout = rng.choice(n, size=round(HOLDOUT_FRACTION * n), replace=False)
    keep = np.ones(n, dtype=bool)
    keep[holdout] = False
    keep[-2:] = False
    out: dict[str, Any] = {"rep": rep}
    for name, mask in (("complete", None), ("gapped", keep)):
        frame = pd.DataFrame({"window_start": _STATE["starts"], "score": scores})
        if mask is not None:
            frame = frame[mask].reset_index(drop=True)
        field = build_aggregate_score_field(
            frame, start_date=_STATE["epoch"], end_date=_STATE["end"]
        )
        res = aggregate_enrichment(field, _STATE["events"])
        out[name] = {
            "t": res.statistic,
            "p": res.p_value,
            "m": res.n_events,
            "scored": res.n_windows_scored,
        }
    return out


def cmd_run(args: argparse.Namespace) -> int:
    """Run a block of replicates of one part and write them to a JSON file."""
    _setup(args.calendar)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(args.part, r, args.delta) for r in range(args.first, args.first + args.count)]
    t0 = time.time()
    with mp.get_context("fork").Pool(args.workers) as pool:
        rows = list(pool.imap_unordered(_one, jobs))
    rows.sort(key=lambda r: r["rep"])
    name = f"{args.part}_{args.first:04d}_{args.count}.json"
    (out / name).write_text(json.dumps({"part": args.part, "delta": args.delta, "rows": rows}))
    print(f"{args.part}: {len(rows)} replicates in {time.time() - t0:.0f} s -> {name}")
    return 0


def _ci(k: int, n: int) -> tuple[float, float]:
    lo = 0.0 if k == 0 else float(stats.beta.ppf(0.025, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(0.975, k + 1, n - k))
    return lo, hi


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Summarise Type-I, Var(T) and paired power for both grids."""
    parts: dict[str, list[dict[str, Any]]] = {"type1": [], "power": []}
    delta = None
    for f in sorted(Path(args.out).glob("*.json")):
        if f.name == "evaluation.json":
            continue
        d = json.loads(f.read_text())
        parts[d["part"]] += d["rows"]
        if d["part"] == "power":
            # Two alternatives were pooled under the last file's delta (the scripts/ round, lens 3, I5).
            if delta is not None and d["delta"] != delta:
                raise SystemExit(f"FATAL: power files at delta {delta} and {d['delta']}")
            delta = d["delta"]
    result: dict[str, Any] = {}
    for part, rows in parts.items():
        if not rows:
            continue
        reps = sorted({r["rep"] for r in rows})
        if len(reps) != len(rows):
            raise SystemExit(f"FATAL: duplicate replicates in {part}")
        n = len(rows)
        result[part] = {"replicates": n}
        print(f"\n{part}: {n} replicates" + (f", delta {delta}" if part == "power" else ""))
        for grid in ("complete", "gapped"):
            p = np.array([r[grid]["p"] for r in rows])
            t = np.array([r[grid]["t"] for r in rows])
            row: dict[str, Any] = {}
            for a in (0.01, 0.05):
                k = int((p < a).sum())  # the §6.6 decision is strict: p < alpha
                row[f"rate@{a}"] = k / n
                row[f"ci@{a}"] = _ci(k, n)
            v = float(t.var(ddof=1))
            row["var_t"] = v
            row["var_t_ci"] = (
                v * (n - 1) / float(stats.chi2.ppf(0.975, n - 1)),
                v * (n - 1) / float(stats.chi2.ppf(0.025, n - 1)),
            )
            row["mean_t"] = float(t.mean())
            row["scored"] = rows[0][grid]["scored"]
            result[part][grid] = row
            print(
                f"  {grid:<9} rate@0.01 {row['rate@0.01']:.4f} "
                f"[{row['ci@0.01'][0]:.4f}, {row['ci@0.01'][1]:.4f}]  "
                f"rate@0.05 {row['rate@0.05']:.4f}  mean T {row['mean_t']:+.3f}  "
                f"Var T {v:.3f} [{row['var_t_ci'][0]:.3f}, {row['var_t_ci'][1]:.3f}]  "
                f"scored {row['scored']}"
            )
        if part == "power":
            pc = np.array([r["complete"]["p"] < 0.01 for r in rows])
            pg = np.array([r["gapped"]["p"] < 0.01 for r in rows])
            tc = np.array([r["complete"]["t"] for r in rows])
            tg = np.array([r["gapped"]["t"] for r in rows])
            ratio = float(tg.mean() / tc.mean())
            result[part]["paired"] = {
                "complete_only": int((pc & ~pg).sum()),
                "gapped_only": int((pg & ~pc).sum()),
                "mean_t_ratio": ratio,
            }
            print(
                f"  paired at 0.01: rejected on complete only {int((pc & ~pg).sum())}, "
                f"on gapped only {int((pg & ~pc).sum())}; mean T ratio gapped/complete {ratio:.4f} "
                f"(sqrt 0.9 = {np.sqrt(0.9):.4f})"
            )
    (Path(args.out) / "evaluation.json").write_text(json.dumps(result, indent=1))
    return 0


def main() -> int:
    """Parse arguments and dispatch."""
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--part", choices=sorted(PART_ID), required=True)
    r.add_argument("--first", type=int, required=True)
    r.add_argument("--count", type=int, required=True)
    r.add_argument("--workers", type=int, default=6)
    r.add_argument("--delta", type=float, default=0.0)
    r.add_argument("--calendar", required=True)
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("evaluate")
    e.add_argument("--out", required=True)
    e.set_defaults(fn=cmd_evaluate)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
