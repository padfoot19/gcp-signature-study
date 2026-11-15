r"""Size the §6.8.5(a) scan-fidelity check's band before any real-scan replicate is run.

Why this exists
---------------
On 2026-09-26 the project lead split §6.8.5(a)'s null-substrate arm: Type-I is resolved on 9,900
score-level replicates carrying the scan's exact geometry, and the real scan runs on a few
full-archive synthetic-null replicates to show its score field has no structure the score model
lacks. A full-archive scan replicate costs about 24-58 core-hours (``docs/phase4_diagnostics.md``
2026-09-26), so 9,900 of them were out of reach.

The one property the shift null's validity rests on is that the de-seasonalised field looks the same
under whole-day calendar shifts. Structure inside a day (diurnal, the lag-1/lag-2 overlap values)
is invariant under whole-day shifts, or changes only the weighting of each event's sum; structure
*across* days is what could break it. The check is therefore a Box-Pierce statistic on the daily
means of the de-seasonalised normal scores,

    Q = D * sum_{l=1..7} r_l^2,

pooled over the N real-scan replicates by summation, and it passes when the pooled Q sits below the
99th percentile of the same statistic on the score model. This script measures that percentile on
the production score path (:func:`gcpsig.anomaly.enrichment.build_aggregate_score_field`), a
sizing grid of 5,478 days x 288 windows from 1998-08-04, and a gap rule of the production shape (a
uniform 10% holdout and the last two grid positions absent). The holdout is its own draw, a
uniform 10% of all 5,478 x 288 positions, the two absent ones included, not
``production_keep_mask``'s 10% of the windows that fit: from one generator state the two masks are
independent draws, differing in 284,110 positions at replicate 0 where two independent holdouts
differ in about 283,980, and the kept count is the same except when the holdout lands on an absent
position (one more kept at replicate 1). (Lens 5, R2, said they differed "by one position at
replicate 0" and were "equal in distribution"; the ``scripts/`` round, lens 8, L5.) It also
measures the check's power against a day-level AR(1), so the band is known to be able to fail. (This said "the production grid". The
production grid is the main set, 2000-01-01 for 5,479 days, on which ``docs/phase4_diagnostics.md``
2026-10-02 (third entry) re-measured the bands: they stand. The ``scripts/`` round, lens 2, C6.
Since amendment 2026-11-15 the main set is 5,844 days, on which the bands are checked with the
§6.8.5 re-run.)

Design, fixed before any replicate
----------------------------------
- Scores: the moving-sum field of ``scripts/study1_phase4_gapped_grid.py`` — each window the
  normalised sum of its three 300-s blocks, iid unit blocks — so the field carries the scan's
  overlap correlation and nothing else.
- Null: 2,000 replicates. Power: 400 replicates at each day-level AR(1) coefficient
  phi in {0.02, 0.04, 0.06}, a per-day level following AR(1) added to every window of the day in
  score units (``level_sd`` = 0.05), which is invisible inside a day and is exactly cross-day
  structure.
- N = 3 real-scan replicates. The pooled band is the 99th percentile of the sum of three
  independent null Q's, from 200,000 resampled triples of the 2,000.
- Seed 20260926.

Addition after the first run (disclosed, not a re-cut)
-------------------------------------------------------
The power alternatives above were mis-sized, and the first run showed it: power about 0.02 at every
phi. At phi <= 0.06 the day levels are nearly independent — and independent day levels are
exchangeable under whole-day shifts, so they are no threat to the null and no check should be
expected to see them (the daily-mean noise SD is about 0.10, so a 0.05 level at phi = 0.06 moves the
lag-1 correlation by about 0.01). The threat is **persistent** cross-day structure, era-like drift.
A second power arm, ``--level-sd`` over {0.005, 0.01, 0.02} at phi = 0.99, 200 replicates each,
measures that. The band is untouched by this addition: it depends on the null alone.

What it cannot establish
------------------------
It sizes the check on the score model; it says nothing about the real scan's field, which is what
the check will then read. A structure that changes the field only inside a day is invisible to it
by design.

Usage::

    uv run python scripts/study1_phase4_fidelity_sizing.py run --part null --first 0 --count 250 \
        --workers 6 --out DIR
    uv run python scripts/study1_phase4_fidelity_sizing.py run --part power --phi 0.04 ...
    uv run python scripts/study1_phase4_fidelity_sizing.py evaluate --out DIR
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from gcpsig.anomaly.enrichment import (
    STRUCTURE_MAX_LAG_DAYS,
    WINDOWS_PER_DAY,
    box_pierce,
    build_aggregate_score_field,
    daily_means,
)
from gcpsig.anomaly.scan import HOLDOUT_FRACTION
from gcpsig.controls.runners.phase4_enrichment_control import FIDELITY_REPLICATES

SEED = 20260926
N_DAYS = 5_478
N_WINDOWS = N_DAYS * WINDOWS_PER_DAY
START = datetime(1998, 8, 4, tzinfo=timezone.utc)
END = START + timedelta(days=N_DAYS)
#: The statistic's lag and the replicates (a-iv) pools, read from the production check: this
#: script's copies of them, and of ``box_pierce`` and ``daily_means``, could diverge from what the
#: bands it sizes are read against (the scripts/ round, lens 5, R2). Bit-identical on the record's
#: own replicates when the copies were removed (Q 4.569948020667057 and 7.128508638028217 at reps
#: 0 and 1, before and after).
MAX_LAG = STRUCTURE_MAX_LAG_DAYS
N_SCAN_REPLICATES = FIDELITY_REPLICATES
LEVEL_SD = 0.05
PART_ID = {"null": 1, "power": 2}
_STARTS = pd.Series(pd.date_range(START, periods=N_WINDOWS, freq="300s"))


def _one(job: tuple[str, int, float, float]) -> dict[str, Any]:
    part, rep, phi, level_sd = job
    seed_key = [SEED, PART_ID[part], round(phi * 1000), rep]
    if level_sd != LEVEL_SD:  # the first run's replicates keep their original streams
        seed_key.append(round(level_sd * 10_000))
    rng = np.random.default_rng(seed_key)
    b = rng.standard_normal(N_WINDOWS + 2)
    scores = (b[:-2] + b[1:-1] + b[2:]) / np.sqrt(3.0)
    if phi:
        level = np.empty(N_DAYS)
        level[0] = rng.standard_normal() * level_sd
        innov = rng.standard_normal(N_DAYS) * level_sd * np.sqrt(1 - phi * phi)
        for d in range(1, N_DAYS):
            level[d] = phi * level[d - 1] + innov[d]
        scores = scores + np.repeat(level, WINDOWS_PER_DAY)
    keep = np.ones(N_WINDOWS, dtype=bool)
    keep[rng.choice(N_WINDOWS, size=round(HOLDOUT_FRACTION * N_WINDOWS), replace=False)] = False
    keep[-2:] = False
    frame = pd.DataFrame({"window_start": _STARTS[keep].to_numpy(), "score": scores[keep]})
    field = build_aggregate_score_field(frame, start_date=START, end_date=END)
    q = box_pierce(daily_means(field))
    return {"rep": rep, "q": q}


def cmd_run(args: argparse.Namespace) -> int:
    """Run a block of replicates and write them to a JSON file."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    phi = args.phi if args.part == "power" else 0.0
    jobs = [(args.part, r, phi, args.level_sd) for r in range(args.first, args.first + args.count)]
    t0 = time.time()
    with mp.get_context("fork").Pool(args.workers) as pool:
        rows = sorted(pool.imap_unordered(_one, jobs), key=lambda r: r["rep"])
    tag = "" if args.level_sd == LEVEL_SD else f"_sd{args.level_sd:.3f}"
    name = f"{args.part}_{phi:.3f}{tag}_{args.first:05d}_{args.count}.json"
    payload = {"part": args.part, "phi": phi, "level_sd": args.level_sd, "rows": rows}
    (out / name).write_text(json.dumps(payload))
    print(f"{args.part} phi={phi}: {len(rows)} replicates in {time.time() - t0:.0f} s -> {name}")
    return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    """Summarise the null distribution of Q, its pooled 99th percentile, and the check's power."""
    groups: dict[tuple[str, float, float], list[float]] = {}
    seen: dict[tuple[str, float, float], set[int]] = {}
    for f in sorted(Path(args.out).glob("*.json")):
        if f.name == "evaluation.json":
            continue
        d = json.loads(f.read_text())
        key = (d["part"], d["phi"], d.get("level_sd", LEVEL_SD))
        reps = [int(r["rep"]) for r in d["rows"]]
        # An overlapping resubmission double-counted its replicates (the scripts/ round, lens 3, I5).
        if len(set(reps)) != len(reps) or seen.setdefault(key, set()) & set(reps):
            raise SystemExit(f"FATAL: duplicate replicates in {key}")
        seen[key] |= set(reps)
        groups.setdefault(key, []).extend(r["q"] for r in d["rows"])
    null = np.array(groups[("null", 0.0, LEVEL_SD)])
    rng = np.random.default_rng(SEED)
    triples = null[rng.integers(0, null.size, size=(200_000, N_SCAN_REPLICATES))].sum(1)
    band = float(np.quantile(triples, 0.99))
    chi2_single = float(stats.chi2.ppf(0.99, MAX_LAG))
    chi2_pooled = float(stats.chi2.ppf(0.99, MAX_LAG * N_SCAN_REPLICATES))
    ks = stats.kstest(null, "chi2", args=(MAX_LAG,))
    result: dict[str, Any] = {
        "null_replicates": int(null.size),
        "null_mean_q": float(null.mean()),
        "null_q99_single": float(np.quantile(null, 0.99)),
        "chi2_7_q99": chi2_single,
        "ks_vs_chi2_7_p": float(ks.pvalue),
        "pooled_band_q99": band,
        "chi2_21_q99": chi2_pooled,
        "power": {},
    }
    print(
        f"null: {null.size} replicates, mean Q {null.mean():.2f} (chi2_7 mean 7), "
        f"single q99 {np.quantile(null, 0.99):.2f} vs chi2_7 {chi2_single:.2f}, KS p {ks.pvalue:.3f}"
    )
    print(f"pooled (N={N_SCAN_REPLICATES}) band q99 {band:.2f} vs chi2_21 {chi2_pooled:.2f}")
    for (part, phi, level_sd), qs in sorted(groups.items()):
        if part != "power":
            continue
        q = np.array(qs)
        pooled = q[rng.integers(0, q.size, size=(200_000, N_SCAN_REPLICATES))].sum(1)
        power = float((pooled > band).mean())
        key = f"phi={phi:.3f},level_sd={level_sd:.3f}"
        result["power"][key] = {"replicates": int(q.size), "power": power}
        print(
            f"power {key}: {q.size} replicates, mean Q {q.mean():.2f}, P(pooled > band) {power:.3f}"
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
    r.add_argument("--phi", type=float, default=0.0)
    r.add_argument("--level-sd", type=float, default=LEVEL_SD)
    r.add_argument("--out", required=True)
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("evaluate")
    e.add_argument("--out", required=True)
    e.set_defaults(fn=cmd_evaluate)
    args = ap.parse_args()
    return int(args.fn(args))


if __name__ == "__main__":
    raise SystemExit(main())
