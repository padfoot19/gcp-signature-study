r"""Measure how far a generator-(ii) plant moves the real scan's normal scores (§6.8.5 recall).

Why this exists
---------------
§6.8.5's scan-recall check (amendment 2026-09-26) plants generator (ii) at the aligned and
independent placements of one full-archive replicate and requires the two placements' mean normal
scores to agree within three standard errors. The amendment names the generator and the placements
but not the magnitude. At production scale each placement holds ≈65k scored windows, so the
tolerance is ≈0.017 normal-score units (``docs/phase4_diagnostics.md``, the entry that records this
run). A plant that moves normal scores by less than that makes the check pass whatever the scan's
recall — vacuous. This run measures the movement, δ(ρ), so the magnitude can be chosen on evidence.

What it runs
------------
One 90-day, 30-egg, diurnal-composition null archive through the production path — emit, fit the
scorer on the span, scan in chunks, form the §6.6 field — with generator-(ii) plants in disjoint
one-hour runs (12 windows, 3 windows apart) at ρ ∈ {0, ρ_w, 3ρ_w, 10ρ_w, 30ρ_w, 100ρ_w}, ρ_w the
§6.8.7 anchor at N = 30. ρ = 0 is the splice control: its plant is Gaussian where the null is
binomial, with no correlation, so a δ there would be the splice itself, not the effect. ρ_w gets
the most windows because its δ is the smallest. For each group it reports the planted windows'
mean normal score, its standard error and the count scored.

``--plant integer`` plants generator (ii)'s integer form, ``SharedCoinInterEggGenerator``
(2026-09-28, the project lead's choice for the recall plant); the default, ``gaussian``, is what
the 2026-09-27 runs planted.

``--design crowd --multiple M`` measures the other half (2026-09-27, at the project lead's
choice): planting at the recall replicate's own share, ~9% of windows, at one ρ = M ρ_w. Planted
windows that land in the holdout corpus become each other's neighbours and can mask one another,
an effect the ladder's mostly faint plants cannot show. The plants form two equal groups, standing
in for the two placements, and their difference is reported against three standard errors.

Nothing here reads real GCP data, and nothing measured here enters the control's verdict. The seed
is this run's own (``MEASURE_SEED``), apart from every production stream; the crowd design's null
draws are the ladder's, and its plant positions have their own stream per ρ.

Usage::

    python scripts/study1_phase4_recall_magnitude.py --work /hpctmp/USER/p4recall --out DIR \
        --workers 12
    python scripts/study1_phase4_recall_magnitude.py --design crowd --multiple 10 \
        --work /hpctmp/USER/p4crowd10 --out DIR --workers 12
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from gcpsig.controls.anchor import rho_window_equivalent
from gcpsig.controls.phase4_control_run import run_provenance
from gcpsig.controls.phase4_fields import ControlGrid
from gcpsig.controls.phase4_scan_run import (
    N_EGGS,
    emit_replicate,
    fit_replicate,
    load_replicate_field,
    plant_overlays,
    planted_scores,
    scan_and_save_chunks,
    scan_chunks,
)
from gcpsig.controls.synthetic import (
    InterEggCorrelationGenerator,
    SharedCoinInterEggGenerator,
    TrialSumGenerator,
)

MEASURE_SEED = 20_260_926
#: The plant: generator (ii) as the 2026-09-27 runs used it, or its integer form (2026-09-28).
PLANTS: dict[str, Callable[[float], TrialSumGenerator]] = {
    "gaussian": InterEggCorrelationGenerator,
    "integer": SharedCoinInterEggGenerator,
}
GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=timezone.utc), 90)
CHUNK_DAYS = 8
RUN = 12
SLOT = RUN + 3  # three positions between runs: a 900-s window spans three strides
RHO_W = rho_window_equivalent(N_EGGS, 900.0)
#: crowd design: the headline set's median run (74 windows), two groups of 16 runs ≈ 9.1% of the
#: grid — the recall replicate's planted share (2 × ~72k of 1.58 M windows).
CROWD_RUN = 74
CROWD_RUNS_PER_GROUP = 16
#: (multiple of ρ_w, runs). ρ_w's 600 runs give ≈6,500 scored windows, a standard error ≈0.012.
GROUPS: tuple[tuple[float, int], ...] = (
    (0.0, 100),
    (1.0, 600),
    (3.0, 100),
    (10.0, 100),
    (30.0, 50),
    (100.0, 25),
)


def plant_positions() -> list[tuple[npt.NDArray[np.int64], float]]:
    """Return each group's planted window positions and ρ, in disjoint slots."""
    n_slots = (GRID.n_windows - 2) // SLOT
    total = sum(n for _, n in GROUPS)
    slots = np.random.default_rng(MEASURE_SEED).choice(n_slots, size=total, replace=False)
    out: list[tuple[npt.NDArray[np.int64], float]] = []
    used = 0
    for multiple, n in GROUPS:
        mine = np.sort(slots[used : used + n])
        used += n
        positions = (mine[:, None] * SLOT + np.arange(RUN)[None, :]).ravel()
        out.append((positions.astype(np.int64), multiple * RHO_W))
    return out


def crowd_positions(multiple: float) -> list[tuple[npt.NDArray[np.int64], float]]:
    """Two equal groups of runs at one ρ, together the recall replicate's planted share.

    Runs are the headline set's median length; the groups stand in for the two placements, so
    their difference is a small equality check between placements that should agree.
    """
    slot = CROWD_RUN + 3
    n_slots = (GRID.n_windows - 2) // slot
    rng = np.random.default_rng([MEASURE_SEED, round(multiple * 1_000)])
    slots = rng.choice(n_slots, size=2 * CROWD_RUNS_PER_GROUP, replace=False)
    out: list[tuple[npt.NDArray[np.int64], float]] = []
    for g in range(2):
        mine = np.sort(slots[g * CROWD_RUNS_PER_GROUP : (g + 1) * CROWD_RUNS_PER_GROUP])
        positions = (mine[:, None] * slot + np.arange(CROWD_RUN)[None, :]).ravel()
        out.append((positions.astype(np.int64), multiple * RHO_W))
    return out


def run_clustered(field_: Any, positions: npt.NDArray[np.int64]) -> dict[str, float]:
    """Each run's mean normal score, and the standard error their spread implies.

    ``scan_recall`` treats planted windows as independent, but neighbouring windows share two thirds
    of their seconds and a run shares its stretch of the archive. The spread of the run means is the
    standard error that allows for both (runs here are equal in length).
    """
    runs = positions.reshape(-1, CROWD_RUN)
    means = np.array(
        [field_.normal_scores[r[field_.present[r]]].mean() for r in runs if field_.present[r].any()]
    )
    return {
        "runs_scored": float(means.size),
        "se_runs": float(means.std(ddof=1) / np.sqrt(means.size)),
    }


def main() -> int:
    """Run the measurement and write its JSON."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--design", choices=("ladder", "crowd"), default="ladder")
    ap.add_argument(
        "--plant",
        choices=tuple(PLANTS),
        default="gaussian",
        help="generator (ii) as recorded 2026-09-27 (gaussian) or its integer form (integer)",
    )
    ap.add_argument(
        "--multiple", type=float, default=None, help="crowd: rho as a multiple of rho_w"
    )
    args = ap.parse_args()
    if (args.design == "crowd") != (args.multiple is not None):
        raise SystemExit("FATAL: --multiple is required with --design crowd, and only there")
    work, out = Path(args.work), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    if args.design == "ladder":
        groups = plant_positions()
        labels = [f"{m:g}x" for m, _ in GROUPS]
        name = "recall_magnitude.json"
    else:
        groups = crowd_positions(args.multiple)
        labels = ["A", "B"]
        name = f"crowd_{args.multiple:g}x.json"
    if args.plant != "gaussian":
        name = name.replace(".json", f"_{args.plant}.json")
    timings: dict[str, float] = {}

    emit_replicate(
        work / "archive",
        GRID,
        0,
        overlays=plant_overlays(GRID, groups, plant=PLANTS[args.plant]),
        seed=MEASURE_SEED,
    )
    timings["emit_s"] = time.perf_counter() - t0
    fit = fit_replicate(work / "archive", GRID, work / "cache")
    timings["fit_s"] = time.perf_counter() - t0 - timings["emit_s"]
    chunks = scan_chunks(GRID, chunk_days=CHUNK_DAYS)
    scan_and_save_chunks(
        work / "archive", fit, GRID, chunks, work / "scan", 0, workers=args.workers
    )
    timings["scan_s"] = time.perf_counter() - t0 - timings["emit_s"] - timings["fit_s"]
    field_ = load_replicate_field(work / "scan", 0, GRID, chunk_days=CHUNK_DAYS)

    planted = np.zeros(field_.present.size, dtype=bool)
    rows: list[dict[str, Any]] = []
    for label, (positions, rho) in zip(labels, groups, strict=True):
        planted[positions] = True
        z = planted_scores(field_, positions)
        rows.append(
            {
                "group": label,
                "rho_over_rho_w": rho / RHO_W,
                "rho": rho,
                "windows_planted": int(positions.size),
                "windows_scored": int(z.size),
                "mean_normal_score": float(z.mean()),
                "sd": float(z.std(ddof=1)),
                "se": float(z.std(ddof=1) / np.sqrt(z.size)),
            }
        )
        row = rows[-1]
        print(
            f"{label:>5} rho = {rho / RHO_W:6.1f} rho_w: delta = {row['mean_normal_score']:+.4f} "
            f"± {row['se']:.4f} ({z.size} windows)",
            flush=True,
        )
    rest = field_.normal_scores[field_.present & ~planted]
    doc: dict[str, Any] = {
        "design": args.design,
        "plant": args.plant,
        "grid": {"start": GRID.start.isoformat(), "n_days": GRID.n_days},
        "n_eggs": N_EGGS,
        "rho_w": RHO_W,
        "seed": MEASURE_SEED,
        "groups": rows,
        "planted_share": float(planted.sum() / planted.size),
        "unplanted": {"windows_scored": int(rest.size), "mean_normal_score": float(rest.mean())},
        "n_holdout": len(fit.holdout_window_starts),
        "timings": timings,
    }
    if args.design == "ladder":
        doc["run_windows"] = RUN
    else:
        a, b = rows
        for row, (positions, _) in zip(rows, groups, strict=True):
            row.update(run_clustered(field_, positions))
        se = float(np.hypot(a["se"], b["se"]))
        se_runs = float(np.hypot(a["se_runs"], b["se_runs"]))
        diff = a["mean_normal_score"] - b["mean_normal_score"]
        doc["run_windows"] = CROWD_RUN
        doc["a_minus_b"] = {
            "difference": diff,
            "se": se,
            "within_3se": abs(diff) <= 3.0 * se,
            "se_runs": se_runs,
            "within_3se_runs": abs(diff) <= 3.0 * se_runs,
        }
    doc["provenance"] = run_provenance(
        started=started, wall_s=time.perf_counter() - t0, workers=args.workers
    )
    with (out / name).open("x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
