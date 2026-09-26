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

Nothing here reads real GCP data, and nothing measured here enters the control's verdict. The seed
is this run's own (``MEASURE_SEED``), apart from every production stream.

Usage::

    python scripts/study1_phase4_recall_magnitude.py --work /hpctmp/USER/p4recall --out DIR \
        --workers 12
"""

from __future__ import annotations

import argparse
import json
import time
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

MEASURE_SEED = 20_260_926
GRID = ControlGrid(datetime(2001, 3, 1, tzinfo=timezone.utc), 90)
CHUNK_DAYS = 8
RUN = 12
SLOT = RUN + 3  # three positions between runs: a 900-s window spans three strides
RHO_W = rho_window_equivalent(N_EGGS, 900.0)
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


def main() -> int:
    """Run the measurement and write ``recall_magnitude.json``."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    work, out = Path(args.work), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    groups = plant_positions()
    timings: dict[str, float] = {}

    emit_replicate(
        work / "archive", GRID, 0, overlays=plant_overlays(GRID, groups), seed=MEASURE_SEED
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
    for (multiple, n_runs), (positions, rho) in zip(GROUPS, groups, strict=True):
        planted[positions] = True
        z = planted_scores(field_, positions)
        rows.append(
            {
                "rho_over_rho_w": multiple,
                "rho": rho,
                "runs": n_runs,
                "windows_planted": int(positions.size),
                "windows_scored": int(z.size),
                "mean_normal_score": float(z.mean()),
                "sd": float(z.std(ddof=1)),
                "se": float(z.std(ddof=1) / np.sqrt(z.size)),
            }
        )
        row = rows[-1]
        print(
            f"rho = {multiple:6.1f} rho_w: delta = {row['mean_normal_score']:+.4f} "
            f"± {row['se']:.4f} ({z.size} windows)",
            flush=True,
        )
    rest = field_.normal_scores[field_.present & ~planted]
    doc = {
        "grid": {"start": GRID.start.isoformat(), "n_days": GRID.n_days},
        "n_eggs": N_EGGS,
        "rho_w": RHO_W,
        "seed": MEASURE_SEED,
        "run_windows": RUN,
        "groups": rows,
        "unplanted": {"windows_scored": int(rest.size), "mean_normal_score": float(rest.mean())},
        "n_holdout": len(fit.holdout_window_starts),
        "timings": timings,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=args.workers
        ),
    }
    with (out / "recall_magnitude.json").open("x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
