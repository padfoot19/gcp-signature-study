"""Test D's two readings of "the same decision zone": §7.1's p bands against its full zones.

Reproduces ``docs/phase3_diagnostics.md`` 2026-10-07. Synthetic null plus two recorded artifacts;
runs in about 20 seconds.

What it establishes
-------------------
1. **The null scale of Test A's statistic** at production geometry (N = 30, T = 900 s, τ_s = 3,
   L = 5, c = 0.5, M = 450 events against 4,500 baselines). Under the null the unbiased linear
   MMD² is approximately ``(1/n + 1/m) · Σ λ_k (Z_k² − 1)``, with ``λ_k`` the eigenvalues of the
   φ-weighted feature covariance, estimated here from null windows drawn by the production
   generator. Its 95th and 99.5th percentiles are Test A's p = 0.05 and p = 0.005 cuts.
2. **Where the §9.2 threshold sits** against those cuts (the 2026-08-24 record's median MMD² at
   ρ*).
3. **How often each reading leaves its region at ρ_w**, on the 400 per-replicate set-level MMD² of
   the 2026-08-31 tail run: the band reading (p ≥ 0.005) against the full zone (p ≥ 0.005 or the
   effect below the threshold).
4. **The four duration perturbations.** The feature is a mean over T/3 sub-paths, so its null
   covariance, and every null quantile, scales as 900/T′; the threshold does not move with T′.

What it does not establish: the perturbations are modelled by that rescaling, not run, and the
null is a Gaussian quadratic-form approximation. Its cross-check is that it reproduces Test A's
recorded power at ρ_w (1.00) and places the null's 95th percentile within about 15% of where the
ρ* replicates cross α = 0.05.

Usage::

    uv run python scripts/study1_test_d_band_reading.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from gcpsig.controls.runners.event_set_calibration import _simulate_group
from gcpsig.paths.features import phi_weight

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD_RECORD = ROOT / "results/study1_sec9_2026-08-24/threshold.json"
TAIL_RECORD = ROOT / "results/level_share_tail_2026-08-31/level_share_tail.json"
SEED = 2026100701
N_NULL_WINDOWS = 1200
N_EVENTS, N_BASELINES = 450, 4500
DURATION_SCALES = (0.5, 0.75, 1.25, 1.5)


def main() -> None:
    """Print the null cuts, the threshold, and each reading's miss rate at rho_w."""
    feats, _, _ = _simulate_group(
        rho=0.0,
        n_windows=N_NULL_WINDOWS,
        T_seconds=900,
        n_eggs=30,
        depth=5,
        seed_seq=np.random.SeedSequence(SEED),
        chunk_size=200,
        with_triples=False,
        sub_window_tau=3,
    )
    weighted = phi_weight(feats, c=0.5, n_channels=4, depth=5)
    lam = np.linalg.eigvalsh(np.cov(weighted, rowvar=False))[::-1]
    lam = lam[lam > lam[0] * 1e-12]
    z = np.random.default_rng(1).standard_normal((200_000, lam.size))
    null = (1 / N_EVENTS + 1 / N_BASELINES) * ((z**2 - 1) @ lam)
    q95, q995 = (float(v) for v in np.quantile(null, [0.95, 0.995]))

    threshold_record = json.loads(THRESHOLD_RECORD.read_text())["result"]
    threshold = float(threshold_record["median_mmd"])
    tail = json.loads(TAIL_RECORD.read_text())
    at_rho_w = np.array([r["total"] for r in tail["cells"][0]["per_replicate_c0.5"]])

    out = {
        "rank": int(lam.size),
        "null_p05_cut": q95,
        "null_p005_cut": q995,
        "threshold": threshold,
        "rho_w_replicates": int(at_rho_w.size),
        "rho_w_power_at_0.05": float(np.mean(at_rho_w > q95)),
        "rho_w_band_leaves_p<0.005": float(np.mean(at_rho_w <= q995)),
        "rho_w_effect_below_threshold": float(np.mean(at_rho_w < threshold)),
        "rho_w_full_zone_leaves_clean": float(np.mean((at_rho_w <= q995) | (at_rho_w < threshold))),
        "duration_p005_cut": {str(s): q995 / s for s in DURATION_SCALES},
    }
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
