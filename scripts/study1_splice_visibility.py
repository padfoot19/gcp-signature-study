r"""Measure whether Test A sees generator (ii)'s Gaussian marginal against the binomial null.

Why this exists
---------------
Generator (ii), ``InterEggCorrelationGenerator``, matches the null's mean and variance but draws
continuous Gaussian values where the binomial null draws integer counts. The §6.8.5 recall
measurement found the real Phase-4 scan tells the two apart with no correlation at all: an
uncorrelated Gaussian plant scored 0.144 ± 0.029 below the binomial windows around it
(``docs/phase4_diagnostics.md`` 2026-09-27). The §6.8.7 / §9 event-set calibration draws its event
windows from generator (ii) whenever ρ > 0 and its baselines from the binomial null, and its
Type-I point at ρ = 0 is binomial against binomial, so it never sees the marginal. If Test A (or the
Phase-5 arm) detected the marginal, part of the calibrated power at small ρ would be shape, not
correlation. The project lead chose to measure this before anything else is decided.

What it runs
------------
The production calibration code, unchanged: ``run_bracket_curve`` at the §9 geometry (M = 450
events, 10:1 baselines, N = 30, T = 900 s, τ_s = 3, depth 5, B = 10,000, Phase 5 on the same
draws), on a one-point grid ρ = 1e-9. At that ρ the event windows come from generator (ii) —
Gaussian — with a correlation no test can see (1e-9 against the §6.8.7 bracket's floor of
4.26e-5), so Test A's rejection rate there is its rejection rate for the marginal alone. It runs at
c = 1 (the pass-1 curve) and c = 0.5 (the selected c), each on its own replicates, in seed arm 20,
apart from the calibration's arms (1-7, 9, 10 and 12 since; 1-7 when this ran) and the other
scripts' 8, 11 and 21. *(Corrected 2026-10-23: this said "arms 1-7", true at ``2180c38`` only. The
``scripts/`` round, chunk 4a, lens 8, L8.)*

The expected answer under "the marginal is invisible" is the Type-I rate, 0.05; the recorded
Type-I at ρ = 0 is the comparison. Nothing here reads real GCP data or enters a verdict.
Its §5.1 feature is pinned to iisignature, the form this measurement was made in (s1-measure-pins).

Usage::

    python scripts/study1_splice_visibility.py --out DIR --replicates 1000 --workers 12
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from gcpsig.config import RNG_SEED
from gcpsig.controls.phase4_control_run import run_provenance
from gcpsig.controls.runners.event_set_calibration import (
    DEFAULT_M_EVENTS,
    DEFAULT_N_BASELINE_PER_EVENT,
    DEFAULT_T_SECONDS,
    run_bracket_curve,
)
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import FEATURE_FORM_IISIGNATURE

#: Effectively zero correlation, routed through generator (ii): ``magnitude == 0.0`` would route to
#: the binomial null instead (``power_sweep._generate_window_trial_sums``).
SPLICE_RHO = 1e-9
SPLICE_ARM = 20
C_VALUES = (1.0, 0.5)


def main() -> int:
    """Run both c values and write ``splice_visibility.json``."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True)
    ap.add_argument("--replicates", type=int, default=1_000)
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    # Refused before the two curves (about 175 core-hours), not at the write after them (lens 8,
    # L6). The write stays exclusive.
    target = out / "splice_visibility.json"
    if target.exists():
        print(f"FATAL: {target} exists; move it aside to re-run", file=sys.stderr)
        return 4
    started, t0 = datetime.now(timezone.utc), time.perf_counter()
    results = {}
    for c in C_VALUES:
        result = run_bracket_curve(
            c_phi=c,
            grid=(SPLICE_RHO,),
            n_replicates=args.replicates,
            m_events=DEFAULT_M_EVENTS,
            n_baseline_per_event=DEFAULT_N_BASELINE_PER_EVENT,
            T_seconds=DEFAULT_T_SECONDS,
            n_eggs=30,
            depth=5,
            B=10_000,
            with_phase5=True,
            seed=RNG_SEED,
            n_workers=args.workers,
            arm=SPLICE_ARM,
            sub_window_tau=SUBPATH_TAU_HEADLINE,
            # The form this measurement computed in; the runner's default is the polynomial form
            # since amendment 2026-12-10 (sixth entry).
            feature_form=FEATURE_FORM_IISIGNATURE,
            injection="inter_egg_correlation",
        )
        (point,) = result.points
        results[f"c={c:g}"] = asdict(point)
        print(
            f"c={c:g}: Test-A rejection {point.test_a_power:.4f} "
            f"CI=({point.test_a_power_ci[0]:.4f},{point.test_a_power_ci[1]:.4f})  "
            f"P5 joint {point.phase5_joint_power}",
            flush=True,
        )
    doc = {
        "rho": SPLICE_RHO,
        "arm": SPLICE_ARM,
        "replicates_per_c": args.replicates,
        "geometry": {
            "m_events": DEFAULT_M_EVENTS,
            "n_baseline_per_event": DEFAULT_N_BASELINE_PER_EVENT,
            "T_seconds": DEFAULT_T_SECONDS,
            "n_eggs": 30,
            "tau": SUBPATH_TAU_HEADLINE,
            "B": 10_000,
        },
        "points": results,
        "provenance": run_provenance(
            started=started, wall_s=time.perf_counter() - t0, workers=args.workers
        ),
    }
    with target.open("x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, default=str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
