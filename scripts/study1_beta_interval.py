"""Measure §6.9.2's slope interval under the null: the classical one against HC3.

§6.9.2 regresses each unit's Δ, an egg at a site's event-minus-baseline mean of ⟨z²⟩, on
log₁₀ of the population within 100 km, and reads a 95% interval on the slope. It names no
interval. Units rest on different numbers of windows, so their Δ differ in variance, and the
classical interval assumes they do not. The owner chose, on 2026-11-20, to measure the coverage
of the classical interval and of HC3's before deciding.

**The model, fixed before any replicate.**

- *Units* are the egg-host periods with a known site (``gcpsig.alternatives.egghosts`` on the
  snapshot of 2026-11-20 and the draft mapping), each over its span clipped to the main set,
  2000-01-01 to 2016-01-01. The table's end dates are mostly absent, so a span runs to the
  next period or the set's end: an upper bound on the windows behind each unit.
- *Windows*: a unit's event windows are the main set's planned 900-s windows that start in its
  span (468 events, Phase 3's set), and its baseline windows ten for each.
- *The null*: every trial is N(100, 50), so a window's ⟨z²⟩ is a mean of 900 χ²₁ draws. A unit's
  event mean over n windows is then Gamma(450·n, 2/(900·n)), drawn exactly; likewise its baseline
  mean. Δ is their difference, and β = 0.
- *The regression*: §6.9.2's, over units with at least 30 event windows and a finite regressor,
  population from the frozen GPW raster.
- *Intervals*: the classical one, β̂ ± t₀.₉₇₅(n − 2)·SE with one residual variance, and HC3,
  the same quantile on the sandwich variance with each residual divided by (1 − hᵢ).

**Oracle.** Var(β̂) is known exactly here: Σ(xᵢ − x̄)²σᵢ² / (Σ(xᵢ − x̄)²)², with σᵢ² the
variance of a unit's Δ. The replicates' variance of β̂ must agree with it.

Seed 2026112020, 20,000 replicates.

Usage::

    python scripts/study1_beta_interval.py --snapshot <markers.xml> --registry <pred_formal.html> \
        --raster <gpw.tif> --out results/study1_beta_interval_2026-11-20

References
----------
- ``docs/pre_registration.md`` §6.9.2; ``docs/amendments.md`` 2026-11-20, third entry (the unit).
- MacKinnon, J. G. & White, H. (1985), Some heteroskedasticity-consistent covariance matrix
  estimators with improved finite sample properties, *Journal of Econometrics* 29(3), 305-325
  (HC3, the jackknife).
- Long, J. S. & Ervin, L. H. (2000), Using heteroscedasticity consistent standard errors in the
  linear regression model, *The American Statistician* 54(3), 217-224: the form this interval
  uses, e²/(1 − h)², as Davidson & MacKinnon's (1993) approximation, cited there, to the
  jackknife MacKinnon & White named HC3 (amendment 2026-12-08, twenty-fifth entry). Davidson, R.
  & MacKinnon, J. G. (1993), *Estimation and Inference in Econometrics*, Oxford University
  Press, as Long & Ervin cite it.
- ``docs/alternatives_diagnostics.md`` 2026-11-20 (second entry), the record of this run.
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import rasterio
from scipy.stats import t as student_t

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.alternatives import egghosts as eh
from gcpsig.alternatives.population_density import MIN_EVENTS, RADIUS_KM, population_within
from gcpsig.eventset.plan import plan_event_windows

F64 = npt.NDArray[np.float64]

SEED = 2026112020
REPLICATES = 20_000
BASELINES_PER_EVENT = 10
SECONDS = 900
SET_START = datetime(2000, 1, 1, tzinfo=UTC)
SET_END = datetime(2016, 1, 1, tzinfo=UTC)
LEVEL = 0.95


def units(periods: list[eh.Period], starts: list[datetime]) -> list[tuple[int, float, float, int]]:
    """Return each unit's egg, latitude, longitude and number of event windows in its span."""
    out = []
    for p in periods:
        if p.latitude is None or p.longitude is None:
            continue
        lo = max(p.valid_from or SET_START, SET_START)
        hi = min(p.valid_to or SET_END, SET_END)
        n = sum(lo <= s < hi for s in starts)
        if n:
            out.append((p.egg_id, p.latitude, p.longitude, n))
    return out


def intervals(x: F64, y: F64, quantile: float) -> tuple[F64, F64, F64]:
    """Return, for each column of ``y``, β̂ and the classical and HC3 half-widths."""
    n = x.size
    xc = x - x.mean()
    sxx = float(xc @ xc)
    beta = (xc @ (y - y.mean(axis=0))) / sxx
    intercept = y.mean(axis=0) - beta * x.mean()
    resid = y - intercept - np.outer(x, beta)
    classical = quantile * np.sqrt((resid**2).sum(axis=0) / (n - 2) / sxx)
    leverage = 1.0 / n + xc**2 / sxx
    hc3 = (
        quantile
        * np.sqrt(((xc[:, None] * resid / (1.0 - leverage[:, None])) ** 2).sum(axis=0))
        / sxx
    )
    return beta, classical, hc3


def run(x: F64, n_events: F64, seed: int, replicates: int) -> dict[str, Any]:
    """Draw the null and return each interval's coverage, with the oracle's variance."""
    rng = np.random.default_rng(seed)
    n_base = BASELINES_PER_EVENT * n_events
    shape_e, shape_b = 0.5 * SECONDS * n_events, 0.5 * SECONDS * n_base
    events = rng.gamma(shape_e[:, None], (1.0 / shape_e)[:, None], size=(x.size, replicates))
    bases = rng.gamma(shape_b[:, None], (1.0 / shape_b)[:, None], size=(x.size, replicates))
    y = events - bases
    quantile = float(student_t.ppf(0.5 + LEVEL / 2, x.size - 2))
    beta, classical, hc3 = intervals(x, y, quantile)
    sigma2 = (2.0 / SECONDS) * (1.0 / n_events + 1.0 / n_base)
    xc = x - x.mean()
    oracle = float((xc**2 @ sigma2) / (xc @ xc) ** 2)

    def coverage(half: F64) -> dict[str, float]:
        hit = np.abs(beta) <= half
        p = float(hit.mean())
        return {
            "coverage": p,
            "se": math.sqrt(p * (1 - p) / replicates),
            "mean_half_width": float(half.mean()),
        }

    return {
        "units": int(x.size),
        "replicates": replicates,
        "seed": seed,
        "var_beta_replicates": float(beta.var()),
        "var_beta_oracle": oracle,
        "classical": coverage(classical),
        "hc3": coverage(hc3),
        "events_per_unit": {
            "min": int(n_events.min()),
            "median": float(np.median(n_events)),
            "max": int(n_events.max()),
        },
        "corr_x_inverse_events": float(np.corrcoef(x, 1.0 / n_events)[0, 1]),
    }


def main() -> None:
    """Build the units, draw the null and write ``beta_interval.json``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--raster", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    mapping = eh.load_mapping(
        Path(__file__).resolve().parents[1] / "configs" / "device_family_mapping.yaml"
    )
    if eh.snapshot_sha256(args.snapshot) != mapping.snapshot_sha256:
        raise SystemExit("the snapshot is not the one the mapping was written for")
    periods = eh.build_periods(eh.parse_markers(args.snapshot.read_text(encoding="utf-8")), mapping)
    plan = plan_event_windows(load_event_registry(args.registry))
    starts = [w.t_start for w in plan.of("main", SECONDS)]
    table = units(periods, starts)
    with rasterio.open(args.raster) as dataset:
        populated = [
            (egg, lat, lon, n, population_within(dataset, lat, lon, RADIUS_KM))
            for egg, lat, lon, n in table
        ]
    kept = [
        (egg, lat, lon, n, pop)
        for egg, lat, lon, n, pop in populated
        if n >= MIN_EVENTS and pop > 0
    ]
    x = np.log10(np.asarray([pop for *_, pop in kept], dtype=np.float64))
    n_events = np.asarray([n for _, _, _, n, _ in kept], dtype=np.float64)
    result = run(x, n_events, SEED, REPLICATES)
    result |= {
        "main_set_events": len(starts),
        "units_with_a_site_and_an_event": len(table),
        "units_under_minimum": sum(n < MIN_EVENTS for *_, n, _ in populated),
        "units_with_no_population": sum(pop <= 0 for *_, pop in populated),
        "snapshot_sha256": mapping.snapshot_sha256,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "beta_interval.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
