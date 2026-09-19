"""The Phase-4 kNN with its higher signature levels down-weighted: per-window sensitivity.

Why this exists
---------------
On 2026-09-19 the project lead asked for numbers on one option I had not recommended: reweighting
the omnibus SigMahaKNN score toward the low signature levels. My expectation, stated but not
measured, was that it still cannot see a push, and that it would lose correlation sensitivity.
Job 1009265 gave the production score's per-window separation at 1× GCP scale as d′ = 0.18 for
inter-egg correlation (55% of the optimum) and 0.035 for a push (CI spanning zero).

What "toward low levels" can mean here
--------------------------------------
Literal φ-scaling, which weights level n by cⁿ *before* the variance norm, is a no-op. The
Mahalanobis distance absorbs any invertible rescaling of coordinates (§6.6 says so; this run
measures it). So a reweighting that changes anything has to act *after* normalisation. Let Q_L
be the production variance-norm distance computed on the feature truncated at level L. Its
increment Q_L − Q_{L−1} is the level-L innovation: what level L adds beyond the levels below it.
The reweighted distance is

    Q_w = Σ_L w_L² (Q_L − Q_{L−1})  =  Σ_L (w_L² − w_{L+1}²) Q_L,     w_6 = 0,

a positive combination of five production distances. Every term is a production ``score_query``
call on a production ``fit_variance_norm`` state, so nothing about the scorer is reimplemented.
Variants:

- **hard truncation** V1–V5: w = 1 up to level L, 0 above; V5 is the production score;
- **soft** S(c), c ∈ {0.75, 0.5, 0.25, 0.1}: w_L = c^L, the pre-registered φ form after
  normalisation;
- **literal φ** at c = 0.5, before normalisation: the no-op check, on 4,000 of the queries.

All use kNN-Mean with k = 50 over the squared distances, as the production scorer does.

What it measures (fixed before any production run)
--------------------------------------------------
- **Corpus:** ``N_CORPUS`` = 157,788 binomial-null windows (the production holdout size), at 30
  eggs through ``z_score`` → ``network_average`` → ``subpath_expected_signature``. Seed
  ``SEED_CORPUS``.
- **Queries:** the Part-A windows of ``study1_phase4_targeted_power.py``, identical seeds, so the
  functionals and these variants are measured on the same windows. All 20,000 null windows, and
  the first 5,000 of each of the other 16 cells.
- **Reported (analysis, local):** per variant and cell, the AUC P(event > null) with a bootstrap
  CI; d′ = √2 Φ⁻¹(AUC); efficiency d′ / (0.334·m); and the rank-sum power this implies.

What it does not establish
--------------------------
- **Set-level power is analytic, not simulated.** It assumes one window per event carries the full
  effect, independent windows, and M = 443 at one-sided p < 0.01. That is the idealised geometry
  of the 2026-09-19 table; ``study1_phase4_targeted_power.py`` Part B shows how far real geometry
  falls from it for the functionals.
- **One k, one corpus size, one depth.** k = 50 is locked (§6.6).

Usage::

    # Atlas: scripts/hpc/calibration/study1_phase4_lowlevel_knn.pbs
    python scripts/study1_phase4_lowlevel_knn.py score --workers 12 --out DIR
    uv run python scripts/study1_phase4_lowlevel_knn.py analyse --out DIR
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import json
import math
import multiprocessing as mp
import sys
import time
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt

sys.path.insert(0, str(Path(__file__).resolve().parent))

from study1_phase4_targeted_power import (
    DEPTH,
    N_EGGS,
    TAU,
    WINDOW_SECONDS,
    Z0,
    cells_a,
    network_window,
)

from gcpsig.anomaly.score import K_NEIGHBORS, KNNAnomalyScorer, _knn_mean
from gcpsig.anomaly.variance_norm import (
    VarianceNormState,
    fit_variance_norm,
    score_query,
)
from gcpsig.controls.synthetic import BinomialNullGenerator
from gcpsig.paths.features import subpath_expected_signature
from gcpsig.paths.transforms import network_average, z_score

F64 = npt.NDArray[np.float64]

SEED_CORPUS: Final[int] = 2026091903
N_CORPUS: Final[int] = 157_788
N_NULL_QUERIES: Final[int] = 20_000
N_CELL_QUERIES: Final[int] = 5_000
#: Coordinates up to level L of the 4-channel signature: Σ_{n ≤ L} 4ⁿ.
LEVEL_DIMS: Final[tuple[int, ...]] = (4, 20, 84, 340, 1364)
SOFT_C: Final[tuple[float, ...]] = (0.75, 0.5, 0.25, 0.1)
PHI_LITERAL_C: Final[float] = 0.5
#: Queries scored against the literal-φ state: null, corr ×1, push ×1.
PHI_CHECK: Final[dict[str, int]] = {"null": 2000, "corr_x1": 1000, "push_x1": 1000}
CHUNK: Final[int] = 50


def variant_names() -> list[str]:
    """Hard truncations V1–V5 (V5 = production), then the soft reweightings."""
    return [f"V{L}" for L in range(1, 6)] + [f"S{c:g}" for c in SOFT_C]


def soft_coefficients(c: float) -> F64:
    """(w_L² − w_{L+1}²) for w_L = c^L, w_6 = 0: the weights on Q_1…Q_5."""
    w = np.array([c**L for L in range(1, 6)] + [0.0])
    return w[:-1] ** 2 - w[1:] ** 2


def corpus_window(i: int) -> F64:
    """One corpus window's §5.1 feature (binomial null, 30 eggs)."""
    ss = np.random.SeedSequence([SEED_CORPUS, i])
    sums = BinomialNullGenerator().generate(
        WINDOW_SECONDS, N_EGGS, seed=int(ss.generate_state(1, dtype=np.uint64)[0])
    )
    z = network_average(z_score(sums), np.ones(sums.shape, dtype=bool))
    return subpath_expected_signature(z, tau=TAU, depth=DEPTH)


def _corpus_chunk(job: tuple[int, int]) -> tuple[int, F64]:
    start, n = job
    return start, np.vstack([corpus_window(start + j) for j in range(n)])


_STATES: list[VarianceNormState] = []
_PHI_STATE: list[VarianceNormState] = []


def phi_literal(features: F64, c: float) -> F64:
    """Weight each level-n block by cⁿ, before normalisation (the no-op check)."""
    out = np.array(features, dtype=np.float64, copy=True)
    lo = 0
    for n, hi in enumerate(LEVEL_DIMS, start=1):
        out[..., lo:hi] *= c**n
        lo = hi
    return out


def variant_scores(feature: F64, k: int) -> F64:
    """Every variant's kNN-Mean score for one query feature."""
    d = [score_query(state, feature[:dim]) for state, dim in zip(_STATES, LEVEL_DIMS, strict=True)]
    out = [_knn_mean(di, k) for di in d]
    for c in SOFT_C:
        beta = soft_coefficients(c)
        out.append(_knn_mean(sum(b * di for b, di in zip(beta, d, strict=True)), k))
    return np.asarray(out)


def _query_chunk(job: tuple[int, int, int, bool]) -> tuple[int, int, F64, F64]:
    ci, start, n, phi = job
    scores = np.empty((n, len(variant_names())))
    phi_scores = np.full(n, np.nan)
    for j in range(n):
        f = subpath_expected_signature(network_window(ci, start + j), tau=TAU, depth=DEPTH)
        scores[j] = variant_scores(f, K_NEIGHBORS)
        if phi:
            phi_scores[j] = _knn_mean(
                score_query(_PHI_STATE[0], phi_literal(f, PHI_LITERAL_C)), K_NEIGHBORS
            )
    return ci, start, scores, phi_scores


def cmd_score(args: argparse.Namespace) -> int:
    """Fit the five truncated states and the literal-φ state; score every query."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("fork")
    t0 = time.time()
    n_corpus = int(args.n_corpus)
    jobs = [(s, min(500, n_corpus - s)) for s in range(0, n_corpus, 500)]
    with ctx.Pool(args.workers) as pool:
        parts = dict(pool.map(_corpus_chunk, jobs))
    corpus = np.vstack([parts[s] for s in sorted(parts)])
    del parts
    t_feat = time.time() - t0
    print(f"corpus {corpus.shape} in {t_feat:.0f}s", flush=True)
    meta: dict[str, Any] = {"n_corpus": n_corpus, "seconds_corpus_features": round(t_feat, 1)}
    ranks = {}
    for level, dim in enumerate(LEVEL_DIMS, start=1):
        t1 = time.time()
        state = fit_variance_norm(corpus[:, :dim])
        _STATES.append(state)
        ranks[f"V{level}"] = state.numerical_rank
        print(
            f"  level <= {level}: dim {dim}, rank {state.numerical_rank} [{time.time() - t1:.0f}s]",
            flush=True,
        )
    meta["numerical_rank"] = ranks
    phi_corpus = phi_literal(corpus, PHI_LITERAL_C)
    del corpus
    _PHI_STATE.append(fit_variance_norm(phi_corpus))
    meta["numerical_rank"]["phi_literal"] = _PHI_STATE[0].numerical_rank
    del phi_corpus
    # Guard: V5 through this path is the production scorer, to the last bit.
    scorer = KNNAnomalyScorer(_STATES[-1], k=K_NEIGHBORS)
    for w in range(3):
        f = subpath_expected_signature(network_window(0, w), tau=TAU, depth=DEPTH)
        mine, prod = variant_scores(f, K_NEIGHBORS)[4], scorer.score(f)
        if mine != prod:
            raise SystemExit(f"FATAL: V5 {mine!r} != production {prod!r}")
    cells = cells_a()
    n_null, n_cell = int(args.n_null), int(args.n_cell)
    qjobs = []
    for ci, cell in enumerate(cells):
        n = n_null if cell.label == "null" else n_cell
        phi_n = min(PHI_CHECK.get(cell.label, 0), n)
        for s in range(0, n, CHUNK):
            qjobs.append((ci, s, min(CHUNK, n - s), s < phi_n))
    scores = {
        c.label: np.empty((n_null if c.label == "null" else n_cell, len(variant_names())))
        for c in cells
    }
    phi = {c.label: np.full(scores[c.label].shape[0], np.nan) for c in cells}
    t0 = time.time()
    with ctx.Pool(args.workers) as pool:
        for k, (ci, s, sc, ph) in enumerate(pool.imap_unordered(_query_chunk, qjobs), start=1):
            label = cells[ci].label
            scores[label][s : s + len(sc)] = sc
            phi[label][s : s + len(sc)] = ph
            if k % 100 == 0 or k == len(qjobs):
                print(f"  {k}/{len(qjobs)} chunks [{time.time() - t0:.0f}s]", flush=True)
    meta["seconds_queries"] = round(time.time() - t0, 1)
    meta["variants"] = variant_names()
    np.savez_compressed(
        out / "scores.npz",
        **{f"scores/{k}": v for k, v in scores.items()},
        **{f"phi/{k}": v for k, v in phi.items()},
    )
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    print(f"wrote {out / 'scores.npz'}", flush=True)
    return 0


def _auc(ev: F64, null: F64) -> float:
    from scipy.stats import rankdata

    r = rankdata(np.concatenate([ev, null]))
    return float((r[: ev.size].sum() - ev.size * (ev.size + 1) / 2) / (ev.size * null.size))


def cmd_analyse(args: argparse.Namespace) -> int:
    """AUC, d′, efficiency and implied rank-sum power per variant and cell; the φ no-op check."""
    from scipy.special import ndtr, ndtri
    from scipy.stats import spearmanr

    out = Path(args.out)
    data = np.load(out / "scores.npz")
    names = variant_names()
    null = data["scores/null"]
    rng = np.random.default_rng(np.random.SeedSequence([SEED_CORPUS, 99]))
    m_events = 443
    res: dict[str, Any] = {"variants": names, "cells": {}}
    for cell in cells_a()[1:]:
        ev = data[f"scores/{cell.label}"]
        row: dict[str, Any] = {}
        for v, name in enumerate(names):
            auc = _auc(ev[:, v], null[:, v])
            boot = [
                _auc(rng.choice(ev[:, v], ev.shape[0]), rng.choice(null[:, v], null.shape[0]))
                for _ in range(int(args.boot))
            ]
            d = math.sqrt(2.0) * float(ndtri(auc))
            z = (auc - 0.5) * math.sqrt(12.0 * m_events)
            row[name] = {
                "auc": auc,
                "auc_ci95": [float(np.quantile(boot, 0.025)), float(np.quantile(boot, 0.975))],
                "d": d,
                "efficiency": d / (Z0 * cell.multiple) if cell.multiple else None,
                "ranksum_power_analytic": float(ndtr(z - ndtri(0.99))),
            }
        res["cells"][cell.label] = row
    phi_rows = {}
    for label in ("null", "corr_x1", "push_x1"):
        ph = data[f"phi/{label}"]
        keep = np.isfinite(ph)
        v5 = data[f"scores/{label}"][keep, 4]
        rel = np.abs(ph[keep] - v5) / np.abs(v5)
        phi_rows[label] = {
            "n": int(keep.sum()),
            "max_rel_diff": float(rel.max()),
            "spearman": float(spearmanr(ph[keep], v5).statistic),
        }
    res["phi_literal_check"] = phi_rows
    (out / "analysis.json").write_text(json.dumps(res, indent=1))
    print("per-window d' (efficiency vs the 0.334·m optimum) by variant")
    print(f"{'cell':<14}" + "".join(f"{n:>9}" for n in names))
    for label, row in res["cells"].items():
        print(f"{label:<14}" + "".join(f"{row[n]['d']:+9.3f}" for n in names))
    print("literal-phi check:", json.dumps(phi_rows))
    return 0


def main() -> int:
    """Dispatch."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("score")
    sc.add_argument("--out", required=True)
    sc.add_argument("--workers", type=int, default=12)
    sc.add_argument("--n-corpus", type=int, default=N_CORPUS, help="smoke runs only")
    sc.add_argument("--n-null", type=int, default=N_NULL_QUERIES, help="smoke runs only")
    sc.add_argument("--n-cell", type=int, default=N_CELL_QUERIES, help="smoke runs only")
    an = sub.add_parser("analyse")
    an.add_argument("--out", required=True)
    an.add_argument("--boot", type=int, default=200)
    args = parser.parse_args()
    return {"score": cmd_score, "analyse": cmd_analyse}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
