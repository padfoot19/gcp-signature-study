"""Route-(c) exploration: τ-scale sub-path expected-signature Test A at the bracket.

Measures whether the candidate primary-statistic redesign — per window,
the mean truncated signature over disjoint τ-second sub-paths
(:func:`gcpsig.controls.runners.event_set_calibration._subpath_mean_signature`,
an m = T/τ-sample estimate of the τ-scale expected signature; the locked
whole-window construction is the m = 1 case) — has set-level power at the
§6.8.7 bracket, where the locked construction measured flat-at-α
(``docs/phase6_diagnostics.md`` 2026-07-10/11).

Design: τ ∈ {3, 5, 15, 60} × ρ ∈ {ξ₀, ρ_w} × n_replicates, plus a Type-I
arm at ρ = 0 for τ = 5. The seeding scheme excludes τ, so equal
(ρ, replicate) cells reuse identical draws across τ — paired comparisons.
Per (τ, ρ): total-MMD power at c ∈ {0.25, 0.5, 1.0} (free from the
per-level decomposition) and per-level powers L1..L5. Exploratory
measurement for the §6.8.3/§9.2-failure resolution amendment; B = 2,000
here (power estimation, not a locked test — the adopted variant re-runs
at B = 10,000 through the full §9 machinery).

Oracle predictions (per-window SNR ≈ (N−1)ρ·√(T/2τ), set-level ×√409,
before MMD dilution): at ρ_w — τ=3: 3.9σ, τ=5: 3.0σ, τ=15: 1.7σ,
τ=60: 0.9σ.

Usage::

    uv run python scripts/study1_subpath_signature_exploration.py \
        --workers 4 --n-replicates 50
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.anchor import GCP_ANCHOR_XI0, rho_window_equivalent
from gcpsig.controls.runners.event_set_calibration import (
    _ReplicateSpec,
    _run_replicate_level,
    wilson_ci,
)

#: Seeding arm slot for this exploration (7 was the per-level follow-up).
ARM_SLOT = 8

ALPHA = 0.05
C_GRID = (0.25, 0.5, 1.0)
TAUS = (3, 5, 15, 60)


def _replicate_summary(spec: _ReplicateSpec) -> dict[str, Any]:
    res = _run_replicate_level(spec)
    per_level_p = []
    for ell in range(res.level_observed.shape[0]):
        n_ge = int(np.sum(res.level_permuted[:, ell] >= res.level_observed[ell]))
        per_level_p.append((1.0 + n_ge) / (res.B + 1.0))
    return {
        "p_at_c": {str(c): res.p_value_at_c(c) for c in C_GRID},
        "per_level_p": per_level_p,
        "mmd_at_c1": res.statistic_at_c(1.0),
    }


def _cell(
    *, tau: int, rho: float, n_replicates: int, b: int, workers: int, seed: int
) -> dict[str, Any]:
    specs = [
        _ReplicateSpec(
            master_seed=seed,
            arm=ARM_SLOT,
            rho=rho,
            c_phi=1.0,
            replicate=r,
            m_events=450,
            n_baseline_per_event=10,
            T_seconds=900,
            n_eggs=30,
            depth=5,
            B=b,
            chunk_size=500,
            with_phase5=False,
            sub_window_tau=tau,
        )
        for r in range(n_replicates)
    ]
    t0 = time.time()
    if workers <= 1:
        rows = [_replicate_summary(s) for s in specs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(_replicate_summary, specs))
    p_levels = np.asarray([r["per_level_p"] for r in rows])
    out: dict[str, Any] = {
        "tau": tau,
        "rho": rho,
        "n_replicates": n_replicates,
        "wall_seconds": round(time.time() - t0, 1),
        "per_level_power": (p_levels < ALPHA).mean(axis=0).tolist(),
        "median_mmd_c1": float(np.median([r["mmd_at_c1"] for r in rows])),
    }
    for c in C_GRID:
        ps = np.asarray([r["p_at_c"][str(c)] for r in rows])
        k = int((ps < ALPHA).sum())
        out[f"power_c{c}"] = k / n_replicates
        out[f"power_c{c}_ci"] = list(wilson_ci(k, n_replicates))
    return out


def main() -> None:
    """Run the τ × ρ exploration grid and write the JSON record."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--n-replicates", type=int, default=50)
    parser.add_argument("--b", type=int, default=2_000)
    parser.add_argument("--seed", type=int, default=RNG_SEED)
    parser.add_argument(
        "--out", type=Path, default=Path("results/event_set_calibration/subpath_exploration.json")
    )
    args = parser.parse_args()

    rho_w = rho_window_equivalent(30, 900.0)
    cells: list[dict[str, Any]] = []
    for tau in TAUS:
        for rho in (GCP_ANCHOR_XI0, rho_w):
            cell = _cell(
                tau=tau,
                rho=rho,
                n_replicates=args.n_replicates,
                b=args.b,
                workers=args.workers,
                seed=args.seed,
            )
            cells.append(cell)
            print(
                f"tau={tau:>2}  rho={rho:.3e}  "
                f"power(c=1)={cell['power_c1.0']:.2f} {tuple(round(x, 2) for x in cell['power_c1.0_ci'])}  "
                f"power(c=0.5)={cell['power_c0.5']:.2f}  "
                f"per-level={[round(p, 2) for p in cell['per_level_power']]}  "
                f"[{cell['wall_seconds']:.0f}s]",
                flush=True,
            )
    # Type-I arm: τ = 5 at ρ = 0.
    t1 = _cell(
        tau=5,
        rho=0.0,
        n_replicates=args.n_replicates,
        b=args.b,
        workers=args.workers,
        seed=args.seed,
    )
    cells.append(t1)
    print(
        f"tau= 5  rho=0 (Type-I)  rate(c=1)={t1['power_c1.0']:.2f}  "
        f"rate(c=0.5)={t1['power_c0.5']:.2f}  per-level={[round(p, 2) for p in t1['per_level_power']]}",
        flush=True,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"alpha": ALPHA, "B": args.b, "cells": cells}, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
