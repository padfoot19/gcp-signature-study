"""The span of the §5.1 feature map at the headline scale — exact, and what the Phase-4 fit keeps.

Reproduces ``docs/phase4_diagnostics.md`` 2026-09-18. All synthetic; runs in seconds.

What it establishes
-------------------
1. **Every coordinate is an exact polynomial** of degree ≤ 5 in a τ_s = 3 sub-path's three
   one-second increments — checked by fitting the 56 monomials of degree ≤ 5 on one set of random
   sub-paths and predicting a second, held-out set.
2. **The span.** Each coordinate is homogeneous of degree = its word's number of path letters
   (``docs/phase6_diagnostics.md`` 2026-09-18, third entry), so the coefficient matrix is
   block-diagonal by degree and the dimension of the span is the sum of the per-degree ranks.
3. **What the production fit keeps.** :func:`gcpsig.anomaly.variance_norm.fit_variance_norm` on
   window-level null features: its numerical rank, and the gap between the smallest singular
   value it keeps and the largest it drops.

Usage::

    uv run python scripts/study1_feature_span.py
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np

from gcpsig.anomaly.variance_norm import fit_variance_norm
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE, subpath_expected_signature

SEED = 2026091807
DEPTH = 5
TAU = SUBPATH_TAU_HEADLINE
OUT = Path("results/feature_span_2026-09-18/span.json")


def _monomials() -> list[tuple[int, ...]]:
    exps = {e for d in range(DEPTH + 1) for e in itertools.product(range(d + 1), repeat=TAU)}
    return sorted((e for e in exps if sum(e) <= DEPTH), key=lambda e: (sum(e), e))


def _design(x: np.ndarray, exps: list[tuple[int, ...]]) -> np.ndarray:
    return np.stack([np.prod(x ** np.asarray(e), axis=1) for e in exps], axis=1)


def main() -> None:
    """Measure the span and write the JSON record."""
    rng = np.random.default_rng(SEED)
    exps = _monomials()
    fit_x = rng.uniform(-1.5, 1.5, size=(400, TAU))
    test_x = rng.uniform(-1.5, 1.5, size=(400, TAU))
    features = [
        np.vstack([subpath_expected_signature(x, tau=TAU, depth=DEPTH) for x in xs])
        for xs in (fit_x, test_x)
    ]
    coef, *_ = np.linalg.lstsq(_design(fit_x, exps), features[0], rcond=None)
    held_out = float(np.abs(_design(test_x, exps) @ coef - features[1]).max())
    degree = np.array([sum(e) for e in exps])
    per_degree = {}
    for d in range(1, DEPTH + 1):
        block = coef[degree == d]
        sv = np.linalg.svd(block, compute_uv=False)
        per_degree[d] = {
            "monomials": int(block.shape[0]),
            "rank": int((sv > sv[0] * 1e-9).sum()),
        }
    total = sum(v["rank"] for v in per_degree.values())
    sv_all = np.linalg.svd(coef[degree > 0], compute_uv=False)
    cut = int((sv_all > sv_all[0] * 1e-9).sum())
    out: dict[str, Any] = {
        "seed": SEED,
        "monomials_of_degree_le_5": len(exps),
        "held_out_polynomial_residual": held_out,
        "rank_by_degree": per_degree,
        "span_dimension": total,
        "span_dimension_whole_matrix": cut,
        "singular_values_at_cut_relative": [
            float(v / sv_all[0]) for v in sv_all[max(cut - 2, 0) : cut + 2]
        ],
        "variance_norm_fit": {},
    }
    print(
        f"{len(exps)} monomials of degree <= {DEPTH}; held-out polynomial residual {held_out:.1e}"
    )
    for d, v in per_degree.items():
        print(f"  degree {d}: rank {v['rank']} of {v['monomials']} monomials")
    print(f"span dimension {total} (whole-matrix rank {cut})")
    for n in (600, 5000):
        corpus = np.vstack(
            [
                subpath_expected_signature(rng.standard_normal(900), tau=TAU, depth=DEPTH)
                for _ in range(n)
            ]
        )
        state = fit_variance_norm(corpus)
        s = state.singular_values
        rank = state.numerical_rank
        full = np.linalg.svd(corpus - corpus.mean(axis=0), compute_uv=False)
        out["variance_norm_fit"][n] = {
            "numerical_rank": rank,
            "smallest_kept_relative": float(s[rank - 1] / s[0]),
            "largest_dropped_relative": float(full[rank] / full[0]) if rank < full.size else None,
        }
        print(
            f"fit_variance_norm on {n} null windows: rank {rank}; smallest kept {s[rank - 1] / s[0]:.1e}, "
            f"largest dropped {full[rank] / full[0]:.1e} (relative to the largest)"
        )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
