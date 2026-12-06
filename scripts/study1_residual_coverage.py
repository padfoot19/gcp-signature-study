"""Measure §7.7's residual and fraction intervals on §6.9.2's geometry.

§7.7 reads, for an Outcome-9 attribution, the residual r = α̂ + β̂·x_min of §6.9.2's fit with a 95%
interval r ± t₀.₉₇₅(n − 2)·SE from the fit's HC3 covariance, and routes a residual whose interval
lies wholly on Δ̄'s side of zero to §7.5. The fraction f = β̂·(x̄ − x_min)/Δ̄ comes with an interval
"by the delta method", whose quantile the text does not name (amendment 2026-12-06, fifth entry).
This measures both intervals' coverage, and how often a residual that is truly zero reads
substantial, on the geometry §6.9.2's own null coverage was measured on.

**The model, fixed before any replicate.**

- *Units, windows and noise* are ``scripts/study1_beta_interval.py``'s, reused by import: the
  egg-host periods with a known site, at least 30 main-set event windows and people within 100 km
  (154 on 2026-12-06; that run counted 152, before two units' coordinates were corrected), each Δ an event-minus-baseline difference of exact Gamma means of ⟨z²⟩ under the null, mean
  zero, its variance set by the unit's windows.
- *The signal*: Δᵢ = a + b·xᵢ + εᵢ, with xᵢ the unit's log₁₀ population within 100 km.
- *The residual's cell*: a = b = 0. Adding a line to Δ adds it to the fit and to r, and leaves the
  fit's residuals and leverages alone, so the residual's coverage is the same for every (a, b):
  one cell measures it.
- *The fraction's cells*: b sized so that b / sd(β̂) is 3.27, the slope's z at the central
  calibration's injection, or 2.98, at the period's (``docs/alternatives_diagnostics.md``
  2026-11-28, second entry), sd(β̂) the model's exact one; and a so that the true fraction
  b·(x̄ − x_min)/(a + b·x̄) is 1 (the mechanism explains it all, the true residual zero) or 0.5.
  Four cells.
- *Intervals*: the record's, from ``gcpsig.alternatives.population_density.residual_fraction``:
  the residual's at t₀.₉₇₅(n − 2); the fraction's SE scaled by z₀.₉₇₅ and by t₀.₉₇₅(n − 2), both.
- *Reported*: coverage over every replicate, and over the replicates in which §6.9.2 reads
  consistent at 0.05 (its β interval excluding zero), the only ones an Outcome-9 attribution can
  rest on. At f = 1 also the share reading substantial: §7.5's routing when the mechanism is
  sufficient.

Seed 2026120605, 20,000 replicates a cell.

Usage::

    python scripts/study1_residual_coverage.py --snapshot <markers.xml> \
        --registry <pred_formal.html> --raster <gpw.tif> \
        --out results/study1_residual_coverage_2026-12-06

References
----------
- ``docs/pre_registration.md`` §7.7, "Estimability, the residual and the fraction"; §6.9.2.
- ``docs/amendments.md`` 2026-12-06, fifth entry.
- ``docs/alternatives_diagnostics.md`` 2026-11-20 (second entry), the geometry and noise; 2026-12-06,
  the record of this run.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import rasterio
from scipy.stats import norm
from scipy.stats import t as student_t

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives import egghosts as eh
from gcpsig.alternatives import population_density as pd_
from gcpsig.eventset.plan import plan_event_windows

sys.path.insert(0, str(Path(__file__).resolve().parent))

import study1_beta_interval as beta_interval

F64 = npt.NDArray[np.float64]

SEED = 2026120605
REPLICATES = 20_000
SLOPE_Z = (3.27, 2.98)
FRACTIONS = (1.0, 0.5)


def geometry(snapshot: Path, registry: Path, raster: Path) -> tuple[F64, F64]:
    """Return the units' regressors and event-window counts, as the slope's coverage run built them."""
    mapping = eh.load_mapping(
        Path(__file__).resolve().parents[1] / "configs" / "device_family_mapping.yaml"
    )
    if eh.snapshot_sha256(snapshot) != mapping.snapshot_sha256:
        raise SystemExit("the snapshot is not the one the mapping was written for")
    periods = eh.build_periods(eh.parse_markers(snapshot.read_text(encoding="utf-8")), mapping)
    plan = plan_event_windows(load_event_registry(registry))
    starts = [w.t_start for w in plan.of("main", beta_interval.SECONDS)]
    table = beta_interval.units(periods, starts)
    with rasterio.open(raster) as dataset:
        populated = [
            (n, pd_.population_within(dataset, lat, lon, pd_.RADIUS_KM)) for _, lat, lon, n in table
        ]
    kept = [(n, pop) for n, pop in populated if n >= pd_.MIN_EVENTS and pop > 0]
    x = np.log10(np.asarray([pop for _, pop in kept], dtype=np.float64))
    n_events = np.asarray([n for n, _ in kept], dtype=np.float64)
    return x, n_events


def noise(n_events: F64, rng: np.random.Generator, replicates: int) -> F64:
    """Return each unit's null Δ for every replicate, a column each (the slope run's draw)."""
    n_base = beta_interval.BASELINES_PER_EVENT * n_events
    shape_e = 0.5 * beta_interval.SECONDS * n_events
    shape_b = 0.5 * beta_interval.SECONDS * n_base
    events = rng.gamma(shape_e[:, None], (1.0 / shape_e)[:, None], size=(n_events.size, replicates))
    bases = rng.gamma(shape_b[:, None], (1.0 / shape_b)[:, None], size=(n_events.size, replicates))
    return np.asarray(events - bases, dtype=np.float64)


def rate(hits: npt.NDArray[np.bool_]) -> dict[str, float | int]:
    """Return a share with its binomial standard error and the count it is over."""
    count = int(hits.size)
    if count == 0:
        return {"share": math.nan, "se": math.nan, "of": 0}
    p = float(hits.mean())
    return {"share": p, "se": math.sqrt(p * (1.0 - p) / count), "of": count}


def cell(x: F64, y: F64, a: float, b: float) -> dict[str, Any]:
    """Return the intervals' coverage on the columns of ``y`` against the line a + b·x."""
    n = x.size
    true_r = a + b * float(x.min())
    true_mean = a + b * float(x.mean())
    true_f = b * float(x.mean() - x.min()) / true_mean if true_mean != 0.0 else math.nan
    z = float(norm.ppf(0.975))
    t = float(student_t.ppf(0.975, n - 2))
    r_hit, f_z, f_t, consistent, substantial = [], [], [], [], []
    for column in y.T:
        got = pd_.residual_fraction(x, column)
        slope = pd_.ols_slope(x, column)
        low, high = got.residual_interval
        r_hit.append(low <= true_r <= high)
        consistent.append(slope.interval[0] > 0.0 or slope.interval[1] < 0.0)
        substantial.append(got.reading.value == "substantial")
        if got.fraction is None or got.fraction_se is None or math.isnan(true_f):
            f_z.append(False)
            f_t.append(False)
            continue
        off = abs(got.fraction - true_f)
        f_z.append(off <= z * got.fraction_se)
        f_t.append(off <= t * got.fraction_se)
    mask = np.asarray(consistent)
    out: dict[str, Any] = {
        "a": a,
        "b": b,
        "true_residual": true_r,
        "true_fraction": true_f,
        "slope_consistent": rate(mask),
        "residual_coverage": rate(np.asarray(r_hit)),
        "residual_coverage_when_consistent": rate(np.asarray(r_hit)[mask]),
    }
    if not math.isnan(true_f):
        out |= {
            "fraction_coverage_z": rate(np.asarray(f_z)),
            "fraction_coverage_t": rate(np.asarray(f_t)),
            "fraction_coverage_z_when_consistent": rate(np.asarray(f_z)[mask]),
            "fraction_coverage_t_when_consistent": rate(np.asarray(f_t)[mask]),
            "substantial_when_consistent": rate(np.asarray(substantial)[mask]),
        }
    return out


def run(x: F64, n_events: F64, seed: int, replicates: int) -> dict[str, Any]:
    """Draw every cell from one generator, in a fixed order, and return the coverages."""
    rng = np.random.default_rng(seed)
    n_base = beta_interval.BASELINES_PER_EVENT * n_events
    sigma2 = (2.0 / beta_interval.SECONDS) * (1.0 / n_events + 1.0 / n_base)
    xc = x - x.mean()
    sd_beta = math.sqrt(float((xc**2 @ sigma2) / (xc @ xc) ** 2))
    reach = float(x.mean() - x.min())
    cells: dict[str, Any] = {"residual_null": cell(x, noise(n_events, rng, replicates), 0.0, 0.0)}
    for slope_z in SLOPE_Z:
        b = slope_z * sd_beta
        for fraction in FRACTIONS:
            a = b * reach / fraction - b * float(x.mean())
            y = a + b * x[:, None] + noise(n_events, rng, replicates)
            cells[f"slope_z_{slope_z}_fraction_{fraction}"] = cell(x, y, a, b)
    return {
        "units": int(x.size),
        "replicates": replicates,
        "seed": seed,
        "sd_beta_oracle": sd_beta,
        "x_min": float(x.min()),
        "x_bar": float(x.mean()),
        "t_quantile": float(student_t.ppf(0.975, x.size - 2)),
        "z_quantile": float(norm.ppf(0.975)),
        "cells": cells,
    }


def main() -> None:
    """Build the geometry, draw the cells and write ``residual_coverage.json``."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--raster", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    x, n_events = geometry(args.snapshot, args.registry, args.raster)
    result = run(x, n_events, SEED, REPLICATES)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "residual_coverage.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
