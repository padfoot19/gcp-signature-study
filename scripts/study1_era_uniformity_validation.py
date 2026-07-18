"""§7.8-D2 era-uniformity harness — synthetic validation matrix.

Runs :func:`gcpsig.controls.runners.era_uniformity.run_era_uniformity_check`
over the four scenarios that separate the D2 regimes (module docstring of
``era_uniformity.py``), at the validation geometry, writing one JSON to
``--out-dir`` (default ``results/era_uniformity/`` — gitignored; the
measured verdicts are transcribed to ``docs/phase6_diagnostics.md``):

1. ``homogeneous``        — no drift; both nulls must be uniform (baseline).
2. ``era_local_drift``    — drift + era-local blocks (the D2-(ii)-matched
                            regime): block null exact by construction; the
                            pooled null's behaviour is *measured*.
3. ``imbalanced_drift``   — drift + events concentrated in the last era,
                            baselines spread (the D2 worry): the check must
                            FIRE on the pooled null (positive control). The
                            block null is also miscalibrated here — blocks
                            are internally era-imbalanced; the fix for this
                            regime is the era-augmented *match* (D2-(ii)),
                            not a null swap.
4. ``imbalanced_matched`` — scenario 3 with the D2-(ii) mitigation applied
                            (baselines forced era-local): uniform again.

Usage::

    uv run python scripts/study1_era_uniformity_validation.py --workers 2
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("MKL_NUM_THREADS", "2")

import argparse
import dataclasses
import json
import time
from pathlib import Path
from typing import Any

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners.era_uniformity import run_era_uniformity_check

#: Per-era variance scales for the drift scenarios (up to +12% across the span).
DRIFT_SCALES = (1.00, 1.04, 1.08, 1.12)

SCENARIOS: dict[str, dict[str, Any]] = {
    "homogeneous": {
        "era_scales": (1.0, 1.0, 1.0, 1.0),
        "era_local_blocks": False,
    },
    "era_local_drift": {
        "era_scales": DRIFT_SCALES,
        "era_local_blocks": True,
    },
    "imbalanced_drift": {
        "era_scales": DRIFT_SCALES,
        "event_era_weights": (0.0, 0.0, 0.0, 1.0),
        "era_local_blocks": False,
    },
    "imbalanced_matched": {
        "era_scales": DRIFT_SCALES,
        "event_era_weights": (0.0, 0.0, 0.0, 1.0),
        "era_local_blocks": True,
    },
}


def _jsonable(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "tolist"):
        return obj.tolist()
    return obj


def main() -> None:
    """Run the four-scenario matrix and write the JSON record."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("results/era_uniformity"))
    parser.add_argument("--seed", type=int, default=RNG_SEED)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--b", type=int, default=2_000)
    parser.add_argument("--n-replicates", type=int, default=100)
    parser.add_argument("--c-phi", type=float, default=0.5)
    args = parser.parse_args()

    t0 = time.time()
    results: dict[str, Any] = {}
    for i, (name, scenario) in enumerate(SCENARIOS.items()):
        t_s = time.time()
        result = run_era_uniformity_check(
            c_phi=args.c_phi,
            B=args.b,
            n_replicates=args.n_replicates,
            seed=args.seed + i,
            n_workers=args.workers,
            **scenario,
        )
        results[name] = result
        print(
            f"[{name}] pooled: KS p={result.ks_pooled.p_value:.4f} "
            f"TypeI={result.type_i_pooled:.3f} CI={result.type_i_pooled_ci} | "
            f"block: KS p={result.ks_block.p_value:.4f} "
            f"TypeI={result.type_i_block:.3f} CI={result.type_i_block_ci} | "
            f"era-match share={result.mean_era_match_share:.3f} "
            f"({time.time() - t_s:.0f} s)"
        )

    out = args.out_dir / "era_uniformity_validation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "wall_seconds": round(time.time() - t0, 1),
                "config": {
                    "seed": args.seed,
                    "B": args.b,
                    "n_replicates": args.n_replicates,
                    "c_phi": args.c_phi,
                },
                "scenarios": _jsonable(results),
            },
            indent=2,
        )
    )
    print(f"wrote {out} ({time.time() - t0:.0f} s total)")


if __name__ == "__main__":
    main()
