r"""Measure §6.8.4's detection edge: the substrate magnitudes the registered rule selects.

Why this exists
---------------
§6.8 item 4 (amendment 2026-09-26, fifth entry) registered §6.8.4's geometry and a magnitude
*rule*, not the magnitudes, when this ran; since amendment 2026-10-01 it registers the magnitudes
too. For each substrate, it takes the smallest point of a quarter-octave
grid whose rate on synthetic data reaches **0.90**. When this ran the rate was one n = 400 draw;
since amendment 2026-10-01 it is estimated from 2,400 simulations, and this run's curve locates
the bracket:

* (i) the bias offset, on {0.05·2^(−k/4)}, reading the level-1 rate;
* (ii) the AR coefficient, on {0.5·2^(−k/4)}, reading the level-≥ 2 rate.

The runner's defaults were those grids' tops, where the check is saturated
(``docs/phase6_diagnostics.md`` 2026-09-26, second entry). This measures the edge so the selected
magnitudes could be registered by amendment before lock; they were selected within its bracket
(below).

Runs at HEAD, and what the registered rule reads instead: since amendment 2026-10-01 the rate is
the 2,400-simulation estimate pooled over six seeds, whose probe is quoted in
``docs/phase6_diagnostics.md`` 2026-10-01 and is not in ``scripts/``. That estimate selected (i) at
k = 31 and (ii) at k = 11, the runner's defaults now; this run's single n = 400 draw selected
(i) at k = 30. Its curve located the bracket the probe read. (The ``scripts/`` round, chunk 3,
lens 1, K5.)

The grid was factor-2 until amendment 2026-09-28 (third entry). Its run (Atlas ``1012849``)
selected 0.000390625 and 0.125, where levels 2 and 3 also rejected (i) at 0.99, so the check
could not fail a pipeline reading (i) one level too high (``docs/phase6_diagnostics.md``
2026-09-28, fourth entry). The grid is read from the runner's ``MAGNITUDE_GRID_*`` constants, not
from its defaults, so registering the selection cannot move it.

What it runs
------------
The production runner, unchanged: :func:`run_xor_ablation` at its registered defaults. That is
N = 30 eggs, 20 + 20 windows, T = 900 s, L = 5, τ_s = 3 s, B = 10,000, α = 0.05 per level
unadjusted, and n = 400 simulations per substrate (``DEFAULT_N_SIMULATIONS``), at each grid point
k = 0 … 48 of both grids.
Its §5.1 feature is pinned to iisignature, the form this measurement was made in (s1-measure-pins).
Each call runs one magnitude of each substrate. The two substrates draw independent streams (the
runner salts each), so pairing (i)'s k-th point with (ii)'s costs nothing.

Pinned choices, none of which the registered rule states:

* **The grid's extent,** k = 0 … 48 on both grids: the span of the factor-2 run's k = 0 … 12.
  That run's (ii) curve reaches its 0.165 floor well inside it (k = 9–10 of 12), and its (i)
  curve reaches about α only at the last point (0.0525 at k = 12; the ``scripts/`` round, chunk 3,
  C6). The extent is fixed
  before the run, and every point is measured, so the rule's "smallest point" is read off the whole
  curve, not off a descent that stops early.
* **The octave points reproduce the factor-2 run.** Every fourth point, k = 4j, is exactly that
  run's k = j (a power-of-two divisor is exact in float64), at the same seed. Their rates equalled
  ``1012849``'s, all 13, compared by hand in ``docs/phase6_diagnostics.md`` 2026-10-01; this script
  does not make the comparison (chunk 3, C5).
* **The seed.** Every grid point uses the same master seed, so the curve is measured on common
  random numbers. That seed is **not** ``RNG_SEED``: it is derived from ``RNG_SEED`` under the salt
  :data:`EDGE_SALT`. §6.8.4's verdict runs at ``RNG_SEED``. A measurement on the verdict's own draws
  would make the verdict at the selected magnitude a replay of this run, and so pass by
  construction.
* **c = 0.5,** the §9.1-selected c. §6.8.4 names no c. Its verdict reads per-level unadjusted
  p-values, which are bit-exact in float64 across the powers of two on the §9.1 grid (amendment
  2026-09-27, second entry; bounded to the grid by amendment 2026-10-22, third entry).

It writes one JSON per grid point, then ``xor_edge.json`` with both curves and the single-draw
rule's selections, which the registered magnitudes are not (above). It also records substrate
(ii)'s level-1 rate at every point, which is reported and gates nothing (amendment 2026-09-26,
sixth entry). Nothing here reads real GCP data or writes a verdict.

Before any re-run
-----------------
The recorded runs are the record (``docs/phase6_diagnostics.md`` 2026-09-28, fourth entry, and
2026-10-01), and one gap is owed a fix before this script runs again (the ``scripts/`` round,
chunk 3, lens 8, L3): it makes no start check and resolves its commit after the run, so a dirty
tree passes and a commit landing mid-run is stamped on the old code's curve. Import
:func:`gcpsig.controls.phase4_control_run.start_state` and ``unmoved``, as the §6.8.5 scripts do,
and pass the start commit to ``run_provenance(git_head=...)``.

Usage::

    python scripts/study1_xor_edge.py --out DIR --workers 13
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_control_run import run_provenance
from gcpsig.controls.runners.uniformity import _control_id_int
from gcpsig.controls.runners.xor_ablation import (
    MAGNITUDE_GRID_STEPS_PER_OCTAVE,
    MAGNITUDE_GRID_TOP_AR_RHO,
    MAGNITUDE_GRID_TOP_P_OFFSET,
    run_xor_ablation,
)
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE

#: The rule's target rate (§6.8 item 4; amendment 2026-09-26, fifth entry).
EDGE_RATE = 0.90
#: Grid points k = 0 … K_MAX, fixed before the run: twelve octaves below each top.
K_MAX = 12 * MAGNITUDE_GRID_STEPS_PER_OCTAVE
#: The φ-scaling c passed to the runner; §6.8.4 names none (see the module docstring).
C_PHI = 0.5
#: Salt for this measurement's master seed, apart from the verdict's ``RNG_SEED``.
EDGE_SALT = "§6.8.4 detection edge"


def edge_seed() -> int:
    """Return the master seed for every grid point: ``RNG_SEED`` under :data:`EDGE_SALT`."""
    seq = np.random.SeedSequence([RNG_SEED, _control_id_int(EDGE_SALT)])
    return int(seq.generate_state(1, dtype=np.uint32)[0])


def grid() -> list[tuple[int, float, float]]:
    """Return ``(k, bias offset, AR coefficient)`` for k = 0 … :data:`K_MAX`."""
    return [
        (
            k,
            MAGNITUDE_GRID_TOP_P_OFFSET / 2.0 ** (k / MAGNITUDE_GRID_STEPS_PER_OCTAVE),
            MAGNITUDE_GRID_TOP_AR_RHO / 2.0 ** (k / MAGNITUDE_GRID_STEPS_PER_OCTAVE),
        )
        for k in range(K_MAX + 1)
    ]


def smallest_reaching(points: list[tuple[float, float]], target: float) -> float | None:
    """Return the smallest magnitude whose rate reaches ``target``, or None if none does."""
    reaching = [m for m, rate in points if rate >= target]
    return min(reaching) if reaching else None


def _run_point(args: tuple[int, float, float, int, str]) -> dict[str, Any]:
    k, p_offset, rho, seed, out = args
    t0 = time.perf_counter()
    # The form this measurement computed in; the runner's default is the polynomial form since
    # amendment 2026-12-10 (sixth entry).
    result = run_xor_ablation(
        c_phi=C_PHI,
        marginal_bias_p_offset=p_offset,
        ar_rho=rho,
        seed=seed,
        feature_form=FEATURE_FORM_IISIGNATURE,
    )
    record = {
        "k": k,
        "marginal_bias_p_offset": p_offset,
        "ar_rho": rho,
        "seconds": round(time.perf_counter() - t0, 1),
        "result": asdict(result),
    }
    Path(out, f"point_k{k:02d}.json").write_text(json.dumps(record, indent=2, default=str) + "\n")
    return record


def main() -> int:
    """Run every grid point and write ``xor_edge.json``."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=13)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    seed = edge_seed()
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    jobs = [(k, p, r, seed, str(args.out)) for k, p, r in grid()]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        records = sorted(pool.map(_run_point, jobs), key=lambda rec: rec["k"])

    curve_i = [
        (rec["marginal_bias_p_offset"], rec["result"]["marginal_bias_level_1_rejection_rate"])
        for rec in records
    ]
    curve_ii = [
        (rec["ar_rho"], rec["result"]["temporal_correlation_higher_levels_rejection_rate"])
        for rec in records
    ]
    summary = {
        "what": "§6.8.4 detection edge (amendment 2026-09-26, fifth entry; quarter-octave grid, "
        "2026-09-28, third entry)",
        "provenance": run_provenance(
            started=started, wall_s=round(time.perf_counter() - t0, 1), workers=args.workers
        ),
        "seed": seed,
        "seed_salt": EDGE_SALT,
        "c_phi": C_PHI,
        "n_simulations": records[0]["result"]["n_simulations"],
        "edge_rate": EDGE_RATE,
        "grid_steps_per_octave": MAGNITUDE_GRID_STEPS_PER_OCTAVE,
        "grid": [{"k": k, "p_offset": p, "ar_rho": r} for k, p, r in grid()],
        "curve_i_level_1": curve_i,
        "curve_ii_levels_2_up": curve_ii,
        "curve_ii_level_1_reported": [
            (rec["ar_rho"], rec["result"]["temporal_correlation_level_1_rejection_rate"])
            for rec in records
        ],
        "selected_p_offset": smallest_reaching(curve_i, EDGE_RATE),
        "selected_ar_rho": smallest_reaching(curve_ii, EDGE_RATE),
        "smallest_grid_point_reaches": {
            "i": curve_i[-1][1] >= EDGE_RATE,
            "ii": curve_ii[-1][1] >= EDGE_RATE,
        },
        "config_echo": records[0]["result"]["config_echo"],
    }
    (args.out / "xor_edge.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    print(json.dumps({k: summary[k] for k in ("selected_p_offset", "selected_ar_rho")}))
    for rec_i, rec_ii in zip(curve_i, curve_ii, strict=True):
        print(f"(i) {rec_i[0]:.3e} -> {rec_i[1]:.4f}    (ii) {rec_ii[0]:.3e} -> {rec_ii[1]:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
